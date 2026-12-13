terraform {
  required_providers {
    null = { source = "hashicorp/null", version = "~> 3.2" }
    aws  = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}
resource "null_resource" "demo" {}
