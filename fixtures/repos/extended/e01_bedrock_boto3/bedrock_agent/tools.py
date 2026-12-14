"""Tool exposed to the model: upload a report to S3."""

import os

import boto3

TOOL_SPEC = {
    "toolSpec": {
        "name": "upload_report",
        "description": "Upload a text report to the reports bucket.",
        "inputSchema": {
            "json": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "body": {"type": "string"}},
                "required": ["key", "body"],
            }
        },
    }
}


def upload_report(key: str, body: str) -> dict:
    """Put a report object into S3 and return its location."""
    bucket = os.environ.get("REPORT_BUCKET", "example-reports")
    s3 = boto3.client("s3")
    s3.put_object(Bucket=bucket, Key=key, Body=body.encode("utf-8"), ContentType="text/plain")
    return {"uri": f"s3://{bucket}/{key}"}


TOOL_FUNCS = {"upload_report": upload_report}
