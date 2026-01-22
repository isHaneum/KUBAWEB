"""Simple S3-compatible storage helper with local fallback.

Uses environment variables:
- AWS_ACCESS_KEY_ID
- AWS_SECRET_ACCESS_KEY
- S3_BUCKET
- S3_REGION (optional)
- S3_ENDPOINT_URL (optional, e.g. DigitalOcean Spaces)

If configuration is missing the helper falls back to writing files into the local
`uploads/` directory and returns the local relative path (same format existing code used).
"""
import os
import logging
from typing import Optional

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
except Exception:
    boto3 = None

LOG = logging.getLogger(__name__)

AWS_KEY = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET = os.environ.get("AWS_SECRET_ACCESS_KEY")
BUCKET = os.environ.get("S3_BUCKET")
REGION = os.environ.get("S3_REGION")
ENDPOINT = os.environ.get("S3_ENDPOINT_URL")


def _s3_client():
    if not boto3 or not AWS_KEY or not AWS_SECRET or not BUCKET:
        return None
    kwargs = {
        "aws_access_key_id": AWS_KEY,
        "aws_secret_access_key": AWS_SECRET,
    }
    if REGION:
        kwargs["region_name"] = REGION
    if ENDPOINT:
        return boto3.client("s3", endpoint_url=ENDPOINT, **kwargs)
    return boto3.client("s3", **kwargs)


def _ensure_local_dir():
    up = os.path.join(os.path.dirname(__file__), "uploads")
    os.makedirs(up, exist_ok=True)
    return up


def upload_bytes(data: bytes, key: str) -> str:
    """Upload bytes to S3-compatible storage.

    Returns a URL (for remote storage) or a local relative path like `uploads/<key>`.
    """
    client = _s3_client()
    if client is None:
        # local fallback
        local_dir = _ensure_local_dir()
        local_path = os.path.join(local_dir, key)
        try:
            with open(local_path, "wb") as f:
                f.write(data)
            return f"uploads/{key}"
        except Exception:
            LOG.exception("failed to write local upload")
            raise

    # Try upload to S3
    try:
        client.put_object(Bucket=BUCKET, Key=key, Body=data, ACL='public-read')
        if ENDPOINT:
            return f"{ENDPOINT.rstrip('/')}/{BUCKET}/{key}"
        # standard AWS S3 URL
        if REGION:
            return f"https://{BUCKET}.s3.{REGION}.amazonaws.com/{key}"
        return f"https://{BUCKET}.s3.amazonaws.com/{key}"
    except Exception:
        LOG.exception("S3 upload failed, falling back to local storage")
        # fallback to local
        local_dir = _ensure_local_dir()
        local_path = os.path.join(local_dir, key)
        with open(local_path, "wb") as f:
            f.write(data)
        return f"uploads/{key}"
