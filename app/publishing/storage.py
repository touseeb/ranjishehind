"""Persistent PDF object storage for serverless and local environments.

Supports:
  - Vercel Blob (`VERCEL_BLOB_READ_WRITE_TOKEN`)
  - S3-compatible object storage via AWS Signature V4 (`S3_BUCKET` + credentials;
    compatible with AWS S3, Cloudflare R2, Backblaze B2, MinIO)
  - Local filesystem (`editions_pdf/`) for development & tests only
"""
from __future__ import annotations
import asyncio
import contextvars
import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse
import httpx
from loguru import logger
from app.core.config import settings

EDITIONS_DIR = Path(__file__).resolve().parent.parent.parent / "editions_pdf"
VERCEL_BLOB_API_URL = "https://vercel.com/api/blob/"

# Vercel sends a short-lived OIDC token with every function request (x-vercel-oidc-token); set by middleware in app.main.
vercel_oidc_token: contextvars.ContextVar[str | None] = contextvars.ContextVar("vercel_oidc_token", default=None)


class StorageConfigurationError(RuntimeError):
    """Raised when persistent storage is required (e.g. on Vercel) but unconfigured."""


class StorageUploadError(RuntimeError):
    """Raised when uploading a rendered PDF fails after retries."""


@dataclass
class StoredPDF:
    url: str
    key: str
    provider: str
    size_bytes: int
    checksum: str


def resolve_storage_backend() -> str:
    """Select the active storage backend from settings and environment."""
    requested = (settings.STORAGE_BACKEND or "auto").strip().lower()
    if requested != "auto":
        return requested

    if settings.VERCEL_BLOB_READ_WRITE_TOKEN or settings.BLOB_STORE_ID:
        return "vercel_blob"
    if settings.S3_BUCKET and settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY:
        return "s3"
    if os.environ.get("VERCEL"):
        raise StorageConfigurationError(
            "Persistent PDF storage is not configured for Vercel. "
            "Connect a Vercel Blob store (BLOB_STORE_ID) or set S3_BUCKET/S3_ACCESS_KEY_ID/S3_SECRET_ACCESS_KEY."
        )
    return "local"


def _sign_s3_put_headers(
    endpoint_url: str,
    bucket: str,
    key: str,
    payload: bytes,
    access_key: str,
    secret_key: str,
    region: str,
    content_type: str = "application/pdf",
) -> tuple[str, dict[str, str]]:
    """Build AWS Signature Version 4 headers and target URL for an S3 PUT Object request."""
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")

    encoded_key = "/".join(quote(part, safe="") for part in key.lstrip("/").split("/"))
    if endpoint_url:
        base = endpoint_url.rstrip("/")
        target_url = f"{base}/{bucket}/{encoded_key}"
        parsed = urlparse(target_url)
        host = parsed.netloc
        canonical_uri = parsed.path
    else:
        host = f"{bucket}.s3.{region}.amazonaws.com"
        canonical_uri = f"/{encoded_key}"
        target_url = f"https://{host}{canonical_uri}"

    payload_hash = hashlib.sha256(payload).hexdigest()
    canonical_headers = (
        f"content-type:{content_type}\n"
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = "content-type;host;x-amz-content-sha256;x-amz-date"
    canonical_request = "\n".join([
        "PUT",
        canonical_uri,
        "",
        canonical_headers,
        signed_headers,
        payload_hash,
    ])

    credential_scope = f"{date_stamp}/{region}/s3/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256",
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
    ])

    def _hmac(k: bytes, msg: str) -> bytes:
        return hmac.new(k, msg.encode("utf-8"), hashlib.sha256).digest()

    signing_key = _hmac(
        _hmac(
            _hmac(
                _hmac(("AWS4" + secret_key).encode("utf-8"), date_stamp),
                region,
            ),
            "s3",
        ),
        "aws4_request",
    )
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    authorization = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    headers = {
        "Host": host,
        "Content-Type": content_type,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": authorization,
    }
    return target_url, headers


def _vercel_blob_auth_headers() -> dict[str, str]:
    """Same order as the official @vercel/blob SDK (API v13): read-write token, else OIDC token + store ID."""
    if settings.VERCEL_BLOB_READ_WRITE_TOKEN:
        return {"authorization": f"Bearer {settings.VERCEL_BLOB_READ_WRITE_TOKEN}"}
    oidc_token = vercel_oidc_token.get() or os.environ.get("VERCEL_OIDC_TOKEN")
    if settings.BLOB_STORE_ID and oidc_token:
        return {
            "authorization": f"Bearer {oidc_token}",
            "x-vercel-blob-store-id": settings.BLOB_STORE_ID.removeprefix("store_"),
        }
    raise StorageConfigurationError(
        "Vercel Blob needs BLOB_READ_WRITE_TOKEN, or BLOB_STORE_ID plus the Vercel OIDC token of the current request."
    )


async def _upload_vercel_blob(pdf_bytes: bytes, key: str, checksum: str) -> StoredPDF:
    headers = {
        **_vercel_blob_auth_headers(),
        "x-api-version": "13",
        "x-vercel-blob-access": "public",
        "x-content-type": "application/pdf",
        "x-add-random-suffix": "0",
        "x-allow-overwrite": "1",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.put(
            VERCEL_BLOB_API_URL, params={"pathname": key.lstrip("/")}, content=pdf_bytes, headers=headers
        )
        if resp.status_code >= 400:
            raise StorageUploadError(f"Vercel Blob upload failed (HTTP {resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        public_url = data.get("url")
        if not public_url:
            raise StorageUploadError("Vercel Blob response missing 'url'.")
        return StoredPDF(
            url=public_url,
            key=data.get("pathname", key),
            provider="vercel_blob",
            size_bytes=len(pdf_bytes),
            checksum=checksum,
        )


async def _upload_s3(pdf_bytes: bytes, key: str, checksum: str) -> StoredPDF:
    if not (settings.S3_BUCKET and settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY):
        raise StorageConfigurationError("S3_BUCKET, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY are required for S3 storage.")

    target_url, headers = _sign_s3_put_headers(
        endpoint_url=settings.S3_ENDPOINT_URL or "",
        bucket=settings.S3_BUCKET,
        key=key,
        payload=pdf_bytes,
        access_key=settings.S3_ACCESS_KEY_ID,
        secret_key=settings.S3_SECRET_ACCESS_KEY,
        region=settings.S3_REGION or "auto",
    )
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.put(target_url, content=pdf_bytes, headers=headers)
        if resp.status_code >= 400:
            raise StorageUploadError(f"S3 upload failed (HTTP {resp.status_code}): {resp.text[:300]}")

    if settings.S3_PUBLIC_BASE_URL:
        public_url = f"{settings.S3_PUBLIC_BASE_URL.rstrip('/')}/{key.lstrip('/')}"
    else:
        public_url = target_url

    return StoredPDF(
        url=public_url,
        key=key,
        provider="s3",
        size_bytes=len(pdf_bytes),
        checksum=checksum,
    )


def _save_local(pdf_bytes: bytes, filename: str, checksum: str) -> StoredPDF:
    EDITIONS_DIR.mkdir(parents=True, exist_ok=True)
    target = EDITIONS_DIR / filename
    target.write_bytes(pdf_bytes)
    return StoredPDF(
        url=f"/editions_pdf/{filename}",
        key=filename,
        provider="local",
        size_bytes=len(pdf_bytes),
        checksum=checksum,
    )


async def upload_pdf(
    pdf_bytes: bytes,
    filename: str,
    checksum: str,
    max_attempts: int = 3,
) -> StoredPDF:
    """Persist rendered PDF bytes to the configured storage backend with retry handling."""
    backend = resolve_storage_backend()
    key = f"editions/{filename}"

    if backend == "local":
        if os.environ.get("VERCEL"):
            raise StorageConfigurationError("Local filesystem PDF storage cannot be used on Vercel.")
        stored = _save_local(pdf_bytes, filename, checksum)
        logger.info(f"Stored PDF locally: {stored.url} ({stored.size_bytes} bytes)")
        return stored

    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            if backend == "vercel_blob":
                stored = await _upload_vercel_blob(pdf_bytes, key, checksum)
            elif backend == "s3":
                stored = await _upload_s3(pdf_bytes, key, checksum)
            else:
                raise StorageConfigurationError(f"Unsupported STORAGE_BACKEND: {backend}")

            logger.info(
                f"Uploaded PDF to {stored.provider}: {stored.url} "
                f"({stored.size_bytes} bytes, attempt {attempt}/{max_attempts})"
            )
            return stored
        except StorageConfigurationError:
            raise
        except Exception as exc:
            last_exc = exc
            logger.warning(f"PDF upload attempt {attempt}/{max_attempts} failed ({backend}): {exc}")
            if attempt < max_attempts:
                await asyncio.sleep(0.5 * attempt)

    raise StorageUploadError(f"PDF upload failed after {max_attempts} attempts: {last_exc}") from last_exc
