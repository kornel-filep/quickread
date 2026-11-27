output "runtime_arn" {
  value = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_arn
}

output "guardrail_id" {
  value = aws_bedrock_guardrail.agents.guardrail_id
}

output "guardrail_version" {
  value = aws_bedrock_guardrail.agents.version
}
