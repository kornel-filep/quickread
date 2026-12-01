output "web_url" {
  value = local.web_url
}

output "demo_url" {
  value = "https://${local.demo_host}/"
}

output "web_secret_id" {
  description = "aws secretsmanager get-secret-value --secret-id <this> --query SecretString"
  value       = aws_secretsmanager_secret.web.id
}

output "daily_function" {
  value = aws_lambda_function.fn["daily"].function_name
}

output "agent_runtime_arn" {
  value = module.agents.runtime_arn
}

output "guardrail_id" {
  description = "GUARDRAIL_ID for make eval-live (specs/007-bedrock-guardrails/quickstart.md)"
  value       = module.agents.guardrail_id
}

output "resource_group_url" {
  value = "https://${var.region}.console.aws.amazon.com/resource-groups/group/${aws_resourcegroups_group.quickread.name}?region=${var.region}"
}
