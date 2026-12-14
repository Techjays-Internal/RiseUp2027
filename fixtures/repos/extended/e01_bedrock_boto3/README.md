# bedrock-reporter

A small agent on AWS Bedrock through plain `boto3`. `BedrockChat.ask` calls
`boto3.client("bedrock-runtime").converse(...)`; when the model asks for the
`upload_report` tool, `BedrockChat.run` executes it, which writes the report to S3
with `boto3.client("s3").put_object`.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
