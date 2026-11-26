variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "email" {
  description = "Owner's address: SES sender and recipient, budget alerts."
  type        = string
}

variable "feeds" {
  description = "English RSS/Atom feed URLs."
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

variable "model_id" {
  type    = string
  default = "eu.amazon.nova-2-lite-v1:0"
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
  description = "Built by scripts/build.sh."
  type        = string
  default     = "../build/quickread.zip"
}
