variable "runtime_name" {
  description = "AgentCore Runtime name: quickread_agents in production, quickread_pr_<N>_agents for a pull request."
  type        = string
}

variable "role_name" {
  description = "The runtime's IAM role: quickread-agent in production, quickread-pr-<N>-agent for a pull request."
  type        = string
}

variable "guardrail_name" {
  type = string
}

variable "permissions_boundary" {
  description = "Boundary policy ARN for the role (pull-request stacks, specs/017-pr-agent-stacks); null in production."
  type        = string
  default     = null
}

variable "model_id" {
  type = string
}

variable "bedrock_region" {
  type = string
}

variable "table" {
  description = "The catalogue table the topics agent reads and changes: { name, arn }."
  type        = object({ name = string, arn = string })
}

variable "memory" {
  description = "Story memory the topics agent searches (specs/007-semantic-memory): { bucket, index_arn }."
  type        = object({ bucket = string, index_arn = string })
}

variable "code" {
  description = "The runtime's zip (agent.zip): { bucket, bucket_arn, key, version_id }."
  type        = object({ bucket = string, bucket_arn = string, key = string, version_id = string })
}

variable "anthropic_secret_arn" {
  description = "Anthropic API key for claude- model ids (specs/013-claude-provider); null leaves the grant out."
  type        = string
  default     = null
}
