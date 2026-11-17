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

    # --- keyed objects, for tenant-prefixed data (exports, recorded LLM calls) ------------------

    async def put_object(self, key: str, data: bytes, *, content_type: str | None = None) -> None:
        extra = {"ContentType": content_type} if content_type else {}
        await asyncio.to_thread(
            self._client.put_object, Bucket=self._bucket, Key=key, Body=data, **extra
        )

    async def get_object(self, key: str) -> bytes:
        return await self.get_bytes(key)

    async def list_keys(self, prefix: str) -> list[str]:
        def _list() -> list[str]:
            keys: list[str] = []
            token: str | None = None
            while True:
                kwargs: dict[str, str] = {"Bucket": self._bucket, "Prefix": prefix}
                if token:
                    kwargs["ContinuationToken"] = token
                page = self._client.list_objects_v2(**kwargs)
                keys += [obj["Key"] for obj in page.get("Contents", [])]
                if not page.get("IsTruncated"):
                    return keys
                token = page["NextContinuationToken"]

        return await asyncio.to_thread(_list)

    async def delete_prefix(self, prefix: str) -> int:
        """Delete every object under `prefix`; returns how many. The prefix must end with a slash,
        so deleting `tenants/ab` can never take out `tenants/abc/...`."""
        if not prefix.endswith("/") or len(prefix) < 3:
            raise ValueError("a prefix to delete must end with '/' and be specific")
        keys = await self.list_keys(prefix)
        for key in keys:
            await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)
        return len(keys)

    async def presign_get(self, key: str, ttl_seconds: int = 900) -> str:
        url: str = await asyncio.to_thread(
            self._client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=ttl_seconds,
        )
        return url

    async def ping(self) -> None:
        await asyncio.to_thread(self._client.list_buckets)
