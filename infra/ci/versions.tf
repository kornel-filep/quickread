terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.74" }
  }
  # Partial config: -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate (see ../README.md).
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "quickread" }
  }
}

variable "domain" {
  description = "Same as infra/ var.domain: the hosted zone whose records the deploy may change (specs/009-custom-domain)."
  type        = string
  default     = "kfilep.me"
}

variable "region" {
  type    = string
  default = "eu-central-1"
}

data "aws_caller_identity" "me" {}
