output "web_url" {
  value = aws_lambda_function_url.web.function_url
}

output "web_secret_id" {
  description = "aws secretsmanager get-secret-value --secret-id <this> --query SecretString"
  value       = aws_secretsmanager_secret.web.id
}

output "daily_function" {
  value = aws_lambda_function.fn["daily"].function_name
}

output "agent_runtime_arn" {
  value = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_arn
}
