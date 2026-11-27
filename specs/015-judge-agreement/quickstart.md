# Quickstart: Judge agreement

- Tests: `uv run pytest tests/test_agreement.py tests/test_judge.py`.
- By hand after deploy: `aws lambda invoke --function-name quickread-judge --payload '{}' --cli-binary-format raw-in-base64-out out.json`,
  then run the saved query `judge-agreement` in the Athena workgroup `quickread`.
