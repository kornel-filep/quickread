terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.74" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
  }
  # Partial config: pass -backend-config=backend.hcl (see README.md). State stays out of git.
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "quickread" }
  }
}

data "aws_caller_identity" "me" {}
