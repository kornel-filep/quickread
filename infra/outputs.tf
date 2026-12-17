output "web_url" {
  value = local.web_url
}

output "demo_url" {
  value = "https://${local.demo_host}/"
}

output "migration" {
  description = "Resource identifiers for the one-time migration. No secret values."
  value = {
    TABLE_NAME       = aws_dynamodb_table.main.name
    USER_POOL        = aws_cognito_user_pool.readers.id
    CLIENT_ID        = aws_cognito_user_pool_client.web.id
    WEB_SECRET_ID    = aws_secretsmanager_secret.web.id
    CANARY_SECRET_ID = aws_secretsmanager_secret.canary.id
    AUDIO_BUCKET     = aws_s3_bucket.audio.id
    MEMORY_BUCKET    = aws_s3vectors_vector_bucket.memory.vector_bucket_name
    AWS_REGION       = var.region
    BEDROCK_REGION   = var.bedrock_region
  }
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
