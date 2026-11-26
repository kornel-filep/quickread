# Data model

No storage change. The API exposes the existing items (see 001 `data-model.md`): `DIGEST/<day>` items and the
topic catalogue and history from `quickread/topics.py`. DynamoDB numbers (`Decimal`) are sent as JSON numbers.
Chat history lives only in the browser tab; the agent session id stays derived from the session cookie.
