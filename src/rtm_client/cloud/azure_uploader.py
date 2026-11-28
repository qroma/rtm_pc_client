"""Asynchronous upload of a serialized session to Azure Blob Storage."""

from __future__ import annotations

import json

from rtm_client.core.models import SessionData


async def upload_session(
    session: SessionData,
    connection_string: str,
    container_name: str,
    blob_name: str,
) -> None:
    """Upload session JSON; Azure SDK errors are allowed to reach the caller."""
    from azure.storage.blob.aio import BlobServiceClient

    payload = json.dumps(
        session.to_dict(), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    async with BlobServiceClient.from_connection_string(connection_string) as service:
        container = service.get_container_client(container_name)
        await container.upload_blob(blob_name, payload, overwrite=True)
