variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "domain" {
  description = "Same Route 53 domain as infra/: the dashboard is at quickread-qa.<domain>."
  type        = string
  default     = "kfilep.me"
}

variable "git_sha" {
  description = "Commit being deployed: the source runs test, and their tag in the quality ledger. The deploy job sets TF_VAR_git_sha."
  type        = string
  default     = ""
}

variable "qa_models" {
  description = "Models a run may test (MODEL_ID); the first is the form's default. claude-* ids use the Anthropic API (specs/013-claude-provider)."
  type        = list(string)
  default     = ["eu.amazon.nova-2-lite-v1:0", "eu.amazon.nova-pro-v1:0", "eu.amazon.nova-micro-v1:0", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "gpt-6-luna"]
}

variable "qa_judges" {
  description = "Models a run may use as judge (JUDGE_MODEL_ID); the first is the form's default (the production judge)."
  type        = list(string)
  default     = ["eu.amazon.nova-pro-v1:0", "eu.amazon.nova-2-lite-v1:0", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "gpt-6-luna"]
}

variable "bedrock_region" {
  type    = string
  default = "eu-central-1"
}

variable "code_zip" {
  description = "The QA Lambda's zip, built by scripts/build.sh."
  type        = string
  default     = "../../build/qa.zip"
}

variable "src_zip" {
  description = "git archive of the deployed commit (scripts/build.sh): what a run checks out and tests."
  type        = string
  default     = "../../build/qa-src.zip"
}
