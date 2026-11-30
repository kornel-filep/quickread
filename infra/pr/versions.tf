terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.74" }
  }
  # Partial config: scripts/pr_stack.sh passes ../backend.hcl and key=quickread/pr/<N>.tfstate (one state per PR).
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags {
    # the sweeper and the PR identity find and scope pull-request resources by these (specs/017-pr-agent-stacks)
    tags = { Project = "quickread-pr", PullRequest = tostring(var.pr) }
  }
}

variable "pr" {
  description = "Pull request number; 0 is a manual stack from Kornel's machine."
  type        = number
  validation {
    condition     = var.pr >= 0 && floor(var.pr) == var.pr && var.pr < 1000000
    error_message = "pr must be a whole number from 0 to 999999."
  }
}

variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "bedrock_region" {
  type    = string
  default = "eu-central-1"
}

variable "model_id" {
  description = "Same default as infra/: the model the production agents use."
  type        = string
  default     = "eu.amazon.nova-2-lite-v1:0"
}

variable "agent_zip" {
  description = "The runtime's zip, built by scripts/build.sh (same artifact as production)."
  type        = string
  default     = "../../build/agent.zip"
}

variable "articles_zip" {
  description = "The article server's zip (evals/articles.py + golden files), built by scripts/pr_stack.sh."
  type        = string
  default     = "../../build/articles.zip"
}

data "aws_caller_identity" "me" {}
