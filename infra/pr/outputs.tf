# scripts/pr_stack.sh writes these to build/pr-stack.json for evals/live.py --stack (data-model.md "Stack outputs").

output "runtime_arn" {
  value = module.agents.runtime_arn
}

output "table_name" {
  value = aws_dynamodb_table.main.name
}

output "memory_bucket" {
  value = aws_s3vectors_vector_bucket.memory.vector_bucket_name
}

output "guardrail_id" {
  value = module.agents.guardrail_id
}

output "guardrail_version" {
  value = module.agents.guardrail_version
}

output "articles_url" {
  value = trimsuffix(aws_lambda_function_url.articles.function_url, "/")
}
