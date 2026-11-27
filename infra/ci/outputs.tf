output "role_arn" {
  description = "Set as the GitHub repository variable AWS_ROLE_ARN."
  value       = aws_iam_role.deploy.arn
}

output "evals_role_arn" {
  description = "Set as the GitHub repository variable AWS_EVALS_ROLE_ARN (pull-request agent stacks and eval gate, specs/014 and specs/017)."
  value       = aws_iam_role.evals.arn
}
