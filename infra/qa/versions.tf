terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.74" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
  }
  # Partial config: -backend-config=../backend.hcl -backend-config=key=quickread-qa/terraform.tfstate (../README.md).
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "quickread", App = "quickread-qa" }
  }
}

# CloudFront certificates
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags {
    tags = { Project = "quickread", App = "quickread-qa" }
  }
}

data "aws_caller_identity" "me" {}
