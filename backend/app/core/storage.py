"""Uploaded files: a local folder, or any S3-compatible bucket when S3_BUCKET is set.

A bucket (or a shared volume) is what lets several API copies see the same files.
"""

import contextlib
import os
import tempfile
from functools import lru_cache

from .config import settings


@lru_cache
def _s3():
    import boto3

    # Credentials come from the standard AWS variables or the machine's role.
    return boto3.client("s3", endpoint_url=settings.S3_ENDPOINT_URL or None, region_name=settings.S3_REGION or None)


def _local(key: str) -> str:
    # Files stored before keys were introduced kept the folder in their path.
    return key if os.path.isabs(key) or key.startswith(settings.STORAGE_DIR + os.sep) else os.path.join(
        settings.STORAGE_DIR, key)


def put(key: str, content: bytes) -> None:
    if settings.S3_BUCKET:
        _s3().put_object(Bucket=settings.S3_BUCKET, Key=key, Body=content, ServerSideEncryption="AES256")
        return
    path = _local(key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(content)


def get(key: str) -> bytes | None:
    if settings.S3_BUCKET:
        from botocore.exceptions import ClientError

        try:
            return _s3().get_object(Bucket=settings.S3_BUCKET, Key=key)["Body"].read()
        except ClientError as error:
            if error.response["Error"]["Code"] == "NoSuchKey":
                return None
            raise
    try:
        with open(_local(key), "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def delete(key: str) -> None:
    if settings.S3_BUCKET:
        _s3().delete_object(Bucket=settings.S3_BUCKET, Key=key)
        return
    with contextlib.suppress(FileNotFoundError):
        os.remove(_local(key))


@contextlib.contextmanager
def local_copy(key: str):
    """A file path for libraries that need one."""
    if not settings.S3_BUCKET:
        yield _local(key)
        return
    content = get(key)
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(key)[1]) as handle:
        handle.write(content or b"")
        handle.flush()
        yield handle.name
