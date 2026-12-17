variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "email" {
  description = "Owner address for migration, operational alerts and budgets."
  type        = string
}

variable "domain" {
  description = "Route 53 domain with a hosted zone in this account: web view at quickread.<domain>, digest from quickread@<domain> (specs/009-custom-domain)."
  type        = string
  default     = "kfilep.me"
}

variable "feeds" {
  description = "Existing RSS or Atom URLs to keep alongside the shared English and Hungarian sources."
  type        = list(string)
  validation {
    condition     = length(var.feeds) > 0 && alltrue([for f in var.feeds : startswith(f, "https://") || startswith(f, "http://")])
    error_message = "feeds must be a non-empty list of http(s) URLs."
  }
}

variable "timezone" {
  type    = string
  default = "Europe/Budapest"
}

variable "schedule" {
  description = "EventBridge Scheduler cron for the daily run, in var.timezone."
  type        = string
  default     = "cron(0 7 * * ? *)"
}

variable "judge_schedule" {
  description = "EventBridge Scheduler cron for the live quality judge, in var.timezone; after the daily run finishes."
  type        = string
  default     = "cron(0 9 * * ? *)"
}

variable "model_id" {
  type    = string
  default = "eu.amazon.nova-2-lite-v1:0"
}

variable "git_sha" {
  description = "Commit being deployed; tags quality ledger records. The deploy job sets TF_VAR_git_sha."
  type        = string
  default     = ""
}

variable "bedrock_region" {
  description = "Region of the Bedrock endpoint the agents call."
  type        = string
  default     = "eu-central-1"
}

variable "monthly_budget_usd" {
  type    = number
  default = 50
}

variable "code_zip" {
  description = "The Lambdas' zip, built by scripts/build.sh."
  type        = string
  default     = "../build/quickread.zip"
}

variable "agent_zip" {
  description = "The AgentCore Runtime's zip (with ADOT), built by scripts/build.sh."
  type        = string
  default     = "../build/agent.zip"
}

variable "canary_zip" {
  description = "The Synthetics canary's zip (python/canary.py), built by scripts/build.sh."
  type        = string
  default     = "../build/canary.zip"
}

variable "adot_layer_arn" {
  description = "AWS Distro for OpenTelemetry Python Lambda layer (Application Signals). Latest: aws lambda list-layer-versions --layer-name AWSOpenTelemetryDistroPython --region eu-central-1"
  type        = string
  default     = "arn:aws:lambda:eu-central-1:615299751070:layer:AWSOpenTelemetryDistroPython:30"
}

variable "learning_model_id" {
  description = "Model for subject and depth classification. Set an empty string to use only deterministic signals."
  type        = string
  default     = "gpt-6-luna"
}
