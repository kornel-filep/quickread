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
