from __future__ import annotations

import os
from pathlib import Path

def upload_file(local_path: str, object_key: str) -> None:
    """Upload to an S3-compatible bucket (Wasabi supported via endpoint URL)."""
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError("Install optional dependency: pip install -e '.[s3]'") from exc

    endpoint = os.environ.get("S3_ENDPOINT_URL")
    bucket = os.environ.get("S3_BUCKET")
    if not endpoint or not bucket:
        raise RuntimeError("S3_ENDPOINT_URL and S3_BUCKET must be configured")
    client = boto3.client("s3", endpoint_url=endpoint,
                          region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
    path = Path(local_path)
    client.upload_file(str(path), bucket, object_key)
