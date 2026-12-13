#!/usr/bin/env python3
"""tfledger: an append only record of what each Terraform run actually fetched and executed.

Stdlib only. Secret values are never stored: credentials are classified, not copied.
"""
import argparse
import getpass
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.6.0"
GENESIS = "0" * 64
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
INSTALLED = re.compile(r"Installed\s+(\S+)\s+v(\S+)\s+\((.*?)\)")
USING = re.compile(r"Using (?:previously-installed )?(\S+) v(\S+)")
LOCK_BLOCK = re.compile(r'provider\s+"([^"]+)"\s*\{(.*?)^\}', re.S | re.M)
BACKEND_KEYS = {"bucket", "key", "region", "workspace_key_prefix", "dynamodb_table",
                "use_lockfile", "encrypt", "hostname", "organization", "workspaces", "path"}


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sh(cmd, cwd=None, timeout=20, env=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)


def digest(rec):
    body = {k: v for k, v in rec.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def ledger_path(a):
    return Path(a.ledger or os.environ.get("TFLEDGER_FILE") or Path.home() / ".tfledger" / "ledger.jsonl")


def existing_ledger(a):
    path = ledger_path(a)
    if not path.is_file():
        sys.exit("error: no ledger file at %s" % path)
    return path


def load(path):
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def append(path, rec):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(path, "a+", encoding="utf-8") as f:
        try:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        except ImportError:
            pass
        f.seek(0)
        prev = GENESIS
        for line in f:
            if line.strip():
                prev = json.loads(line)["hash"]
        rec["prev"] = prev
        rec["hash"] = digest(rec)
        f.write(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return rec


def redact(args):
    out, skip = [], False
    for a in args:
        if skip:
            out.append("[redacted]")
            skip = False
            continue
        m = re.match(r"^(-(?:var|backend-config))=", a)
        if m:
            out.append(m.group(1) + "=[redacted]")
        elif a in ("-var", "-backend-config"):
            out.append(a)
            skip = True
        else:
            out.append(a)
    return out


def parse_lock(workdir):
    p = Path(workdir) / ".terraform.lock.hcl"
    if not p.is_file():
        return None
    out = []
    for src, body in LOCK_BLOCK.findall(p.read_text(errors="replace")):
        ver = re.search(r'^\s*version\s*=\s*"([^"]+)"', body, re.M)
        con = re.search(r'^\s*constraints\s*=\s*"([^"]+)"', body, re.M)
        out.append({"source": src, "version": ver.group(1) if ver else None,
                    "constraints": con.group(1) if con else None,
                    "hashes": re.findall(r'"((?:h1|zh):[^"]+)"', body)})
    return {"sha256": sha256_file(p), "providers": out}


def provider_binaries(workdir):
    root = Path(workdir) / ".terraform" / "providers"
    found = {}
    if not root.is_dir():
        return found
    for dp, _, files in os.walk(root, followlinks=True):
        for fn in files:
            full = Path(dp, fn)
            rel = full.relative_to(root).parts
            if len(rel) == 6:  # host / namespace / type / version / os_arch / file
                found["/".join(rel[:3]) + "@" + rel[3]] = {"sha256": sha256_file(full), "platform": rel[4]}
    return found


def tf_info(tf, workdir):
    path = shutil.which(tf)
    info = {"path": path, "sha256": sha256_file(path) if path else None}
    if not path:
        info["version"] = None
        return info
    env = dict(os.environ, CHECKPOINT_DISABLE="1")
    rc, out = sh([tf, "version", "-json"], cwd=workdir, env=env)
    try:
        j = json.loads(out)
        info.update(version=j.get("terraform_version"), platform=j.get("platform"))
    except ValueError:
        info["version"] = out.splitlines()[0] if out else None
    return info


def backend_info(workdir):
    root = Path(workdir) / ".terraform"
    try:
        b = json.loads((root / "terraform.tfstate").read_text()).get("backend") or {}
    except (OSError, ValueError):
        return {"type": "local", "config": {}} if root.is_dir() else None
    cfg = b.get("config") or {}
    return {"type": b.get("type"), "config": {k: v for k, v in cfg.items() if k in BACKEND_KEYS and v is not None}}


def credentials():
    e = os.environ
    kind = "default_chain_or_none"
    if e.get("AWS_WEB_IDENTITY_TOKEN_FILE"):
        kind = "oidc_web_identity"
    elif e.get("AWS_ACCESS_KEY_ID"):
        kind = {"AKIA": "static_iam_user_key", "ASIA": "temporary_session_key"}.get(e["AWS_ACCESS_KEY_ID"][:4], "env_key_other")
    elif e.get("AWS_PROFILE"):
        kind = "named_profile"
    home = Path.home()
    out = {
        "aws_credential_kind": kind,
        "hc_env_var_names": sorted(k for k in e if k.startswith(("TF_TOKEN_", "TF_CLOUD_", "TFE_"))),
        "hcp_login_file_present": (home / ".terraform.d" / "credentials.tfrc.json").exists(),
        "cli_config_override": bool(e.get("TF_CLI_CONFIG_FILE")) or (home / ".terraformrc").exists(),
        "plugin_cache_dir_set": bool(e.get("TF_PLUGIN_CACHE_DIR")),
    }
    if e.get("AWS_PROFILE"):
        out["aws_profile"] = e["AWS_PROFILE"]
    return out


def sts():
    rc, out = sh(["aws", "sts", "get-caller-identity", "--output", "json"], timeout=15)
    try:
        j = json.loads(out)
    except ValueError:
        return {"error": out[:200]}
    arn = j.get("Arn", "")
    if arn.endswith(":root"):
        kind = "root"
    elif ":assumed-role/AWSReservedSSO_" in arn:
        kind = "sso_role"
    elif ":assumed-role/" in arn:
        kind = "assumed_role"
    elif ":user/" in arn:
        kind = "iam_user"
    else:
        kind = "other"
    return {"account": j.get("Account"), "arn": arn, "arn_kind": kind}


def context(workdir):
    e = os.environ
    if e.get("GITHUB_ACTIONS") == "true":
        system = "github_actions"
        keys = {"repository": "GITHUB_REPOSITORY", "run_id": "GITHUB_RUN_ID", "attempt": "GITHUB_RUN_ATTEMPT",
                "workflow": "GITHUB_WORKFLOW", "sha": "GITHUB_SHA", "ref": "GITHUB_REF", "actor": "GITHUB_ACTOR",
                "runner_environment": "RUNNER_ENVIRONMENT", "runner_name": "RUNNER_NAME"}
    elif e.get("GITLAB_CI"):
        system = "gitlab_ci"
        keys = {"repository": "CI_PROJECT_PATH", "pipeline_id": "CI_PIPELINE_ID", "job_id": "CI_JOB_ID",
                "sha": "CI_COMMIT_SHA", "ref": "CI_COMMIT_REF_NAME", "image": "CI_JOB_IMAGE",
                "runner_id": "CI_RUNNER_ID", "runner_description": "CI_RUNNER_DESCRIPTION", "actor": "GITLAB_USER_LOGIN"}
    else:
        system, keys = "workstation", {}
    ctx = {"system": system}
    ctx.update({k: e[v] for k, v in keys.items() if e.get(v)})
    if system == "workstation":
        try:
            ctx["user"] = getpass.getuser()
        except Exception:
            ctx["user"] = None
        ctx["host"] = socket.gethostname()
        rc, sha = sh(["git", "rev-parse", "HEAD"], cwd=workdir)
        if rc == 0:
            ctx["sha"] = sha
            ctx["dirty"] = bool(sh(["git", "status", "--porcelain"], cwd=workdir)[1])
    ctx["os"] = platform.system() + " " + platform.machine()
    return ctx


def lock_git_state(workdir):
    if sh(["git", "rev-parse", "--git-dir"], cwd=workdir)[0] != 0:
        return "no_repo"
    if sh(["git", "cat-file", "-e", "HEAD:.terraform.lock.hcl"], cwd=workdir)[0] == 0:
        if not (Path(workdir) / ".terraform.lock.hcl").exists():
            return "deleted"
        a = sh(["git", "hash-object", ".terraform.lock.hcl"], cwd=workdir)[1]
        b = sh(["git", "rev-parse", "HEAD:.terraform.lock.hcl"], cwd=workdir)[1]
        return "committed" if a == b else "modified"
    if sh(["git", "ls-files", "--error-unmatch", ".terraform.lock.hcl"], cwd=workdir)[0] == 0:
        return "staged"
    return "untracked"


def parse_installed(text):
    text = ANSI.sub("", text)
    out = [{"source": m.group(1), "version": m.group(2), "signing": m.group(3)} for m in INSTALLED.finditer(text)]
    seen = {(o["source"], o["version"]) for o in out}
    for m in USING.finditer(text):
        if (m.group(1), m.group(2)) not in seen:
            out.append({"source": m.group(1), "version": m.group(2), "signing": "reused, not verified this run"})
    return out


def snapshot(cmd, rc, started, ended, workdir, tf, with_sts, init_text):
    lock = parse_lock(workdir)
    disk = provider_binaries(workdir)
    providers, seen = [], set()
    for lp in (lock or {}).get("providers", []):
        key = "%s@%s" % (lp["source"], lp["version"])
        d = disk.get(key, {})
        providers.append(dict(lp, binary_sha256=d.get("sha256"), platform=d.get("platform"), in_lock_file=True))
        seen.add(key)
    for key, d in disk.items():
        if key not in seen:
            src, ver = key.split("@")
            providers.append({"source": src, "version": ver, "constraints": None, "hashes": [],
                              "binary_sha256": d["sha256"], "platform": d["platform"], "in_lock_file": False})
    ident = credentials()
    if with_sts:
        ident["sts"] = sts()
    return {
        "id": str(uuid.uuid4()), "ledger_version": 1, "tool": "tfledger " + VERSION,
        "started": started, "ended": ended, "command": redact(cmd), "exit_code": rc,
        "terraform": tf_info(tf, workdir),
        "providers": providers,
        "installed_this_run": parse_installed(init_text),
        "lock_file": {"present": bool(lock), "sha256": lock["sha256"] if lock else None,
                      "git_state": lock_git_state(workdir)},
        "backend": backend_info(workdir),
        "identity": ident,
        "context": context(workdir),
    }


def execute(cmd, workdir):
    sub = next((x for x in cmd[1:] if not x.startswith("-")), None)
    try:
        if sub != "init":
            return subprocess.call(cmd, cwd=workdir), ""
        p = subprocess.Popen(cmd, cwd=workdir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        buf, fd = bytearray(), p.stdout.fileno()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
            if len(buf) < 4000000:
                buf += chunk
        return p.wait(), buf.decode("utf-8", "replace")
    except FileNotFoundError:
        print("tfledger: command not found: %s" % cmd[0], file=sys.stderr)
        return 127, ""
    except KeyboardInterrupt:
        return 130, ""


def workdir_of(cmd, default):
    for x in cmd[1:]:
        if x.startswith("-chdir="):
            return x.split("=", 1)[1]
    return default


def cmd_run(a):
    cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
    if not cmd:
        print("usage: tfledger run [--sts] -- terraform <args>", file=sys.stderr)
        return 2
    workdir = workdir_of(cmd, a.workdir)
    started = utc()
    rc, text = execute(cmd, workdir)
    rec = append(ledger_path(a), snapshot(cmd, rc, started, utc(), workdir, cmd[0], a.sts, text))
    print("tfledger: recorded %s" % rec["id"][:8], file=sys.stderr)
    return rc


def cmd_record(a):
    now = utc()
    rec = append(ledger_path(a), snapshot(["(snapshot)"], 0, now, now, a.workdir, a.tf, a.sts, ""))
    print("tfledger: recorded %s" % rec["id"][:8])
    return 0


def cmd_verify(a):
    prev, n = GENESIS, 0
    for n, r in enumerate(load(existing_ledger(a)), 1):
        if r.get("prev") != prev or r.get("hash") != digest(r):
            print("BROKEN at entry %d (%s)" % (n, r.get("id")))
            return 1
        prev = r["hash"]
    print("OK: %d entries, chain intact, head %s" % (n, prev))
    return 0


def short(p):
    return "%s@%s" % (p["source"].split("/")[-1], p["version"])


def cmd_query(a):
    rows = []
    for r in load(existing_ledger(a)):
        t = r["started"]
        if a.since and t[:len(a.since)] < a.since:
            continue
        if a.until and t[:len(a.until)] > a.until:
            continue
        provs = r["providers"]
        if a.component:
            provs = [p for p in provs if a.component in p["source"]
                     and (not a.version or (p["version"] or "").startswith(a.version))]
            if not provs:
                continue
        rows.append((r, provs))
    if a.json:
        print(json.dumps([r for r, _ in rows], indent=2))
        return 0
    head = ("started (UTC)", "system", "cmd", "terraform", "providers", "creds", "lock", "backend")
    table = []
    for r, provs in rows:
        sub = next((x for x in r["command"][1:] if not x.startswith("-")), r["command"][0])
        lk = r["lock_file"]
        lock = "none" if not lk["present"] else lk.get("git_state", "n/a")
        be = r["backend"] or {}
        table.append((r["started"], r["context"]["system"], sub, r["terraform"].get("version") or "?",
                      ",".join(short(p) for p in provs)[:48], r["identity"]["aws_credential_kind"], lock,
                      str(be.get("type")) + (":" + be["config"]["bucket"] if be.get("config", {}).get("bucket") else "") if be else "none"))
    widths = [max(len(str(x[i])) for x in [head] + table) for i in range(len(head))]
    for row in [head] + table:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())
    print("%d run(s)" % len(table))
    return 0


def cdx(r):
    tf = r["terraform"]
    comps = [{"bom-ref": "terraform", "type": "application", "name": "terraform", "version": tf.get("version") or "unknown",
              "properties": [{"name": "tfledger:path", "value": tf.get("path") or ""}]}]
    if tf.get("sha256"):
        comps[0]["hashes"] = [{"alg": "SHA-256", "content": tf["sha256"]}]
    signing = {i["source"]: i["signing"] for i in r["installed_this_run"]}
    for p in r["providers"]:
        parts = p["source"].split("/")
        host = parts[0] if len(parts) == 3 else "registry.terraform.io"
        ns, name = parts[-2], parts[-1]
        ver = p["version"] or "unknown"
        c = {"bom-ref": "%s@%s" % (p["source"], ver), "type": "library", "group": ns, "name": name, "version": ver,
             "purl": "pkg:generic/%s/%s@%s?repository_url=%s" % (ns, name, ver, host),
             "properties": [{"name": "tfledger:source", "value": p["source"]},
                            {"name": "tfledger:constraints", "value": p["constraints"] or ""},
                            {"name": "tfledger:in_lock_file", "value": str(p["in_lock_file"]).lower()},
                            {"name": "tfledger:lock_hashes", "value": ",".join(p["hashes"])}]}
        if p.get("binary_sha256"):
            c["hashes"] = [{"alg": "SHA-256", "content": p["binary_sha256"]}]
        if signing.get("%s/%s" % (ns, name)):
            c["properties"].append({"name": "tfledger:signing", "value": signing["%s/%s" % (ns, name)]})
        comps.append(c)
    ctx, be, lk = r["context"], r["backend"] or {}, r["lock_file"]
    props = {"run_id": r["id"], "command": " ".join(r["command"]), "exit_code": str(r["exit_code"]),
             "started": r["started"], "ended": r["ended"], "system": ctx["system"],
             "aws_credential_kind": r["identity"]["aws_credential_kind"],
             "backend_type": str(be.get("type")), "backend_bucket": str(be.get("config", {}).get("bucket")),
             "lock_file_present": str(lk["present"]).lower(), "lock_git_state": str(lk.get("git_state")),
             "ledger_hash": r["hash"]}
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": "urn:uuid:" + r["id"], "version": 1,
        "metadata": {"timestamp": r["ended"],
                     "tools": {"components": [{"type": "application", "name": "tfledger", "version": VERSION}]},
                     "component": {"bom-ref": "run", "type": "application",
                                   "name": ctx.get("repository") or "terraform-run", "version": ctx.get("sha") or "unknown"}},
        "components": comps,
        "dependencies": [{"ref": "run", "dependsOn": [c["bom-ref"] for c in comps]}],
        "properties": [{"name": "tfledger:" + k, "value": v} for k, v in props.items()],
    }


def cmd_export(a):
    runs = load(existing_ledger(a))
    pick = [r for r in runs if r["id"].startswith(a.id)] if a.id else runs[-1:]
    if len(pick) != 1:
        print("tfledger: need exactly one run, matched %d" % len(pick), file=sys.stderr)
        return 1
    print(json.dumps(cdx(pick[0]), indent=2))
    return 0


def select_runs(a):
    rows = []
    for r in load(existing_ledger(a)):
        t = r["started"]
        if a.since and t[:len(a.since)] < a.since:
            continue
        if a.until and t[:len(a.until)] > a.until:
            continue
        provs = r["providers"]
        if a.component:
            provs = [p for p in provs if a.component in p["source"]
                     and (not a.version or (p["version"] or "").startswith(a.version))]
            if not provs:
                continue
        rows.append((r, provs))
    return rows


def chain(path):
    prev, n = GENESIS, 0
    for n, r in enumerate(load(path), 1):
        if r.get("prev") != prev or r.get("hash") != digest(r):
            return False, n, prev
        prev = r["hash"]
    return True, n, prev


def cell(x):
    return str(x).replace("|", "/").replace("\n", " ")


def counts(c):
    return ", ".join("%s: %d" % kv for kv in c.most_common()) or "none"


def lock_label(r):
    lk = r["lock_file"]
    return "none" if not lk["present"] else lk.get("git_state", "n/a")


def cmd_report(a):
    path = existing_ledger(a)
    total = len(load(path))
    ok, n, head = chain(path)
    rows = select_runs(a)
    flt = ", ".join("%s=%s" % (k, v) for k, v in (("since", a.since), ("until", a.until),
                    ("component", a.component), ("version", a.version)) if v) or "none"
    versions, systems, locks, creds, odd = Counter(), Counter(), Counter(), Counter(), set()
    idkinds = Counter()
    failed = off_lock = 0
    for r, provs in rows:
        for p in provs:
            versions["/".join(p["source"].split("/")[-2:]) + " " + str(p["version"])] += 1
        systems[r["context"]["system"]] += 1
        locks[lock_label(r)] += 1
        creds[r["identity"]["aws_credential_kind"]] += 1
        k = (r["identity"].get("sts") or {}).get("arn_kind")
        if k:
            idkinds[k] += 1
        failed += 1 if r["exit_code"] != 0 else 0
        off_lock += 1 if any(not p["in_lock_file"] for p in r["providers"]) else 0
        for i in r["installed_this_run"]:
            if not i["signing"].startswith(("signed by HashiCorp", "reused")):
                odd.add("%s v%s (%s)" % (i["source"], i["version"], i["signing"]))
    out = ["# Terraform execution evidence report", "",
           "Generated %s by tfledger %s" % (utc(), VERSION), "",
           "- Filter: %s" % flt,
           "- Ledger: %d entries, chain %s, head `%s`" % (total, "intact" if ok else "BROKEN at entry %d" % n, head),
           "- Runs matched: %d" % len(rows), "",
           "## Summary", "",
           "- Matching components: %s" % counts(versions),
           "- Run systems: %s" % counts(systems),
           "- Lock file state at run time: %s" % counts(locks),
           "- AWS credential kinds: %s" % counts(creds),
           "- AWS identity types (runs with --sts only): %s" % counts(idkinds),
           "- Runs that did not exit 0: %d" % failed,
           "- Runs with a provider on disk that is not in the lock file: %d" % off_lock,
           "- Providers with signing other than HashiCorp: %s" % ("; ".join(sorted(odd)) or "none"), "",
           "## Runs", "",
           "| Started (UTC) | System | Command | Exit | Terraform | Matching providers | Credentials | Lock file | Backend | Run |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r, provs in rows:
        be = r["backend"] or {}
        bucket = be.get("config", {}).get("bucket")
        backend = (str(be.get("type")) + (":" + bucket if bucket else "")) if be else "none"
        out.append("| " + " | ".join(cell(x) for x in (
            r["started"], r["context"]["system"], " ".join(r["command"]), r["exit_code"],
            r["terraform"].get("version") or "?", ", ".join(short(p) for p in provs),
            r["identity"]["aws_credential_kind"], lock_label(r), backend, r["id"][:8])) + " |")
    out += ["", "## Evidence per run"]
    for r, provs in rows:
        tf, lk, ident = r["terraform"], r["lock_file"], r["identity"]
        signing = {i["source"]: i["signing"] for i in r["installed_this_run"]}
        idtype = (ident.get("sts") or {}).get("arn_kind")
        out += ["", "### %s at %s" % (r["id"][:8], r["started"]), "",
                "- Command: `%s`, exit %s" % (" ".join(r["command"]), r["exit_code"]),
                "- Terraform: %s, binary sha256 `%s`, path `%s`" % (tf.get("version"), tf.get("sha256"), tf.get("path")),
                "- Context: %s" % ", ".join("%s=%s" % kv for kv in r["context"].items()),
                "- Credentials: %s; HCP token variables: %s; HCP login file: %s%s" % (
                    ident["aws_credential_kind"], ", ".join(ident["hc_env_var_names"]) or "none",
                    "yes" if ident["hcp_login_file_present"] else "no",
                    "; identity type: %s" % idtype if idtype else ""),
                "- Lock file: %s, sha256 `%s`" % (lock_label(r), lk["sha256"]),
                "- Ledger entry hash: `%s`" % r["hash"], "",
                "| Provider | Version | Binary sha256 | In lock file | Signing |", "|---|---|---|---|---|"]
        for p in provs:
            key = "/".join(p["source"].split("/")[-2:])
            out.append("| %s | %s | `%s` | %s | %s |" % (
                cell(p["source"]), cell(p["version"]), p["binary_sha256"],
                "yes" if p["in_lock_file"] else "NO", cell(signing.get(key, "not captured"))))
    out += ["", "## Integrity and limits", "",
            "- The hash chain was %s over the whole ledger. Record the head hash somewhere outside the ledger file, because removing entries from the end of the file is not detectable without it." % ("verified" if ok else "NOT verified: it is broken"),
            "- Only runs made through tfledger are recorded. Runs outside it are invisible to this report.",
            "- Binary hashes are of the files on disk when the run was recorded. Signing lines are as printed by terraform init, and only runs of init capture them.",
            "- The ledger is evidence of what the tool observed, not proof that a binary was free of defects."]
    text = "\n".join(out) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print("tfledger: wrote %s (%d runs)" % (a.out, len(rows)), file=sys.stderr)
    else:
        sys.stdout.write(text)
    if a.cdx_dir:
        d = Path(a.cdx_dir)
        d.mkdir(parents=True, exist_ok=True)
        for r, _ in rows:
            (d / ("%s.cdx.json" % r["id"])).write_text(json.dumps(cdx(r), indent=2) + "\n", encoding="utf-8")
        print("tfledger: wrote %d CycloneDX files to %s" % (len(rows), d), file=sys.stderr)
    return 0 if ok else 1


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ledger", help="ledger file (default ~/.tfledger/ledger.jsonl or $TFLEDGER_FILE)")
    ap = argparse.ArgumentParser(prog="tfledger", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", parents=[common], help="run a command, then record it")
    p.add_argument("--sts", action="store_true", help="also record aws sts get-caller-identity")
    p.add_argument("--workdir", default=".")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("record", parents=[common], help="snapshot the current directory without running")
    p.add_argument("--sts", action="store_true")
    p.add_argument("--workdir", default=".")
    p.add_argument("--tf", default="terraform")
    p.set_defaults(fn=cmd_record)
    p = sub.add_parser("query", parents=[common], help="list runs")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--component", help="provider source substring, e.g. hashicorp/aws")
    p.add_argument("--version", help="provider version prefix, e.g. 6.75")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_query)
    p = sub.add_parser("verify", parents=[common], help="check the hash chain")
    p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("export", parents=[common], help="CycloneDX for one run (default: latest)")
    p.add_argument("--id", help="run id prefix")
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("report", parents=[common], help="Markdown evidence report for a window and component")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--component", help="provider source substring, e.g. hashicorp/aws")
    p.add_argument("--version", help="provider version prefix, e.g. 6.75")
    p.add_argument("--out", help="write the report to this file")
    p.add_argument("--cdx-dir", dest="cdx_dir", help="also write one CycloneDX file per matched run here")
    p.set_defaults(fn=cmd_report)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
