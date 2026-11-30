output "url" {
  value = "https://${local.host}/"
}

output "secret_id" {
  description = "aws secretsmanager get-secret-value --secret-id <this> --query SecretString: the dashboard password"
  value       = aws_secretsmanager_secret.qa.id
}

output "project" {
  value = aws_codebuild_project.evals.name
}

output "agentcore_evaluator_id" {
  description = "AGENTCORE_EVALUATOR_ID for a local evals/live.py --agentcore run (specs/023-agentcore-evaluations)"
  value       = aws_bedrockagentcore_evaluator.quickread_faithfulness.evaluator_id
}

output "agentcore_evaluator_arn" {
  value = aws_bedrockagentcore_evaluator.quickread_faithfulness.evaluator_arn
}
