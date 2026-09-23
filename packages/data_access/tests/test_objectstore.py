import asyncio
import hashlib
import io
from unittest.mock import MagicMock

from stocksense_data_access.objectstore import ObjectStoreClient


def _client_with_mock() -> tuple[ObjectStoreClient, MagicMock]:
    client = ObjectStoreClient(
        endpoint_url="http://localhost:9000", access_key="k", secret_key="s", bucket="test-bucket"
    )
    mock = MagicMock()
    client._client = mock  # noqa: SLF001 - swapping the underlying boto3 client is the test seam
    return client, mock


def test_put_bytes_keys_by_content_hash_and_writes_to_bucket() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        data = b"hello world"
        expected_ref = hashlib.sha256(data).hexdigest()

        ref = await client.put_bytes(data)

        assert ref == expected_ref
        mock.put_object.assert_called_once_with(Bucket="test-bucket", Key=expected_ref, Body=data)

    asyncio.run(run())


def test_put_bytes_is_idempotent_for_identical_content() -> None:
    async def run() -> None:
        client, _mock = _client_with_mock()
        ref1 = await client.put_bytes(b"same content")
        ref2 = await client.put_bytes(b"same content")
        assert ref1 == ref2

    asyncio.run(run())


def test_get_bytes_reads_from_bucket_by_ref() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        mock.get_object.return_value = {"Body": io.BytesIO(b"payload")}

        result = await client.get_bytes("some-ref")

        assert result == b"payload"
        mock.get_object.assert_called_once_with(Bucket="test-bucket", Key="some-ref")

    asyncio.run(run())


def test_ensure_bucket_creates_when_missing() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        mock.list_buckets.return_value = {"Buckets": [{"Name": "other-bucket"}]}

        await client.ensure_bucket()

        mock.create_bucket.assert_called_once_with(Bucket="test-bucket")

    asyncio.run(run())


def test_ensure_bucket_skips_creation_when_present() -> None:
    async def run() -> None:
        client, mock = _client_with_mock()
        mock.list_buckets.return_value = {"Buckets": [{"Name": "test-bucket"}]}

        await client.ensure_bucket()

        mock.create_bucket.assert_not_called()

    asyncio.run(run())
