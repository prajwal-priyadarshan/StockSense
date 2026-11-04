"""Object store client over an S3-compatible endpoint (MinIO in dev) — PHASE-01 §6.7.4.

Objects are addressed by content hash (sha256 of their bytes); that hash IS the `raw_ref` used
elsewhere in the system (e.g. `news.raw`/`filings.raw` payloads, TRD §6.2) — puts are naturally
idempotent, and two callers storing identical content always get the same ref.

boto3 has no native asyncio API; its blocking calls are pushed to a thread via `asyncio.to_thread`
so this client's public interface stays async like the rest of `data_access`.
"""

from __future__ import annotations

import asyncio
import hashlib

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError

# head_bucket reports a missing bucket as 404 (or NoSuchBucket on some servers).
_MISSING_BUCKET_CODES = frozenset({"404", "NoSuchBucket", "NotFound"})
# A concurrent creator, or an S3-compatible server that reports ownership on create.
_ALREADY_OWNED_CODES = frozenset({"BucketAlreadyOwnedByYou", "BucketAlreadyExists"})


class ObjectStoreClient:
    def __init__(
        self,
        endpoint_url: str,
        access_key: str | None,
        secret_key: str | None,
        bucket: str,
    ) -> None:
        self._bucket = bucket
        self._client: BaseClient = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4"),
        )

    async def ensure_bucket(self) -> None:
        await asyncio.to_thread(self._ensure_bucket_sync)

    def _ensure_bucket_sync(self) -> None:
        # Probe the bucket directly rather than listing all buckets: S3-compatible servers
        # differ in what ListBuckets returns (SeaweedFS lists nothing for an owned bucket),
        # so listing would try to create a bucket that already exists.
        try:
            self._client.head_bucket(Bucket=self._bucket)
            return
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code", "")) not in _MISSING_BUCKET_CODES:
                raise
        try:
            self._client.create_bucket(Bucket=self._bucket)
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code", "")) not in _ALREADY_OWNED_CODES:
                raise

    async def put_bytes(self, data: bytes) -> str:
        """Store `data`, keyed by its sha256 content hash; returns that hash as the `raw_ref`."""
        raw_ref = hashlib.sha256(data).hexdigest()
        await asyncio.to_thread(
            self._client.put_object, Bucket=self._bucket, Key=raw_ref, Body=data
        )
        return raw_ref

    async def get_bytes(self, raw_ref: str) -> bytes:
        response = await asyncio.to_thread(
            self._client.get_object, Bucket=self._bucket, Key=raw_ref
        )
        body: bytes = await asyncio.to_thread(response["Body"].read)
        return body

    async def ping(self) -> None:
        await asyncio.to_thread(self._client.list_buckets)
