output "role_arn" {
  description = "Set as the GitHub repository variable AWS_ROLE_ARN."
  value       = aws_iam_role.deploy.arn
}

output "evals_role_arn" {
  description = "Set as the GitHub repository variable AWS_EVALS_ROLE_ARN (pull-request eval gate, specs/013-eval-gate-redteam)."
  value       = aws_iam_role.evals.arn
}
