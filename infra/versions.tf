terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.74" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
    awscc  = { source = "hashicorp/awscc", version = "~> 1.111" } # Application Signals SLOs only (specs/007-live-quality-evals)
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

# CloudFront certificates (specs/009-custom-domain)
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags {
    tags = { Project = "quickread" }
  }
}

provider "awscc" {
  region = var.region
}

data "aws_caller_identity" "me" {}
