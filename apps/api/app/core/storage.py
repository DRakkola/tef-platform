"""S3 / MinIO storage abstraction and service implementation."""

import io
import json
import re
import uuid
from abc import ABC, abstractmethod
from typing import BinaryIO
from urllib.parse import quote, urlsplit

import boto3
import httpx
import structlog
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings
from app.core.exceptions import AppException

logger = structlog.get_logger("tef-api.storage")

from app.core.media_validation import (
    ALLOWED_MIME_TYPES,
    MAX_FILE_SIZE_BYTES,
    MAX_PRESIGNED_URL_EXPIRY_SECONDS,
    validate_magic_bytes,
)


class StorageService(ABC):
    """Abstract interface for object storage operations."""

    @abstractmethod
    def upload_file(
        self,
        file_obj: BinaryIO,
        content_type: str,
        folder: str = "general",
        file_extension: str = "",
        filename: str | None = None,
    ) -> str:
        """Uploads a file with a server-generated key. Returns the object key."""

    @abstractmethod
    def download_file(self, object_key: str) -> bytes:
        """Downloads the binary content of an object."""

    @abstractmethod
    def generate_presigned_url(
        self,
        object_key: str,
        expiration_seconds: int = 3600,
    ) -> str:
        """Generates a temporary presigned URL for secure, authorized access."""

    @abstractmethod
    def delete_file(self, object_key: str) -> bool:
        """Deletes an object by key."""

    @abstractmethod
    def check_health(self) -> bool:
        """Verifies storage service reachability and bucket presence."""

    def ensure_bucket_exists(self) -> None:
        """Ensures storage bucket or container exists."""


class S3StorageService(StorageService):
    """S3-compatible storage implementation (MinIO in local/dev)."""

    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket_name: str,
        use_ssl: bool = False,
        region: str = "us-east-1",
        signing_endpoint_url: str | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        protocol = "https" if use_ssl else "http"
        endpoint = (
            f"{protocol}://{endpoint_url}" if not endpoint_url.startswith("http") else endpoint_url
        )
        self.endpoint = endpoint

        client_options = {
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
            "config": Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            "region_name": region,
        }
        self.s3_client = boto3.client("s3", endpoint_url=endpoint, **client_options)
        self.signing_client = (
            boto3.client("s3", endpoint_url=signing_endpoint_url, **client_options)
            if signing_endpoint_url
            else self.s3_client
        )

    @property
    def _is_supabase(self) -> bool:
        if settings.STORAGE_PROVIDER != "auto":
            return settings.STORAGE_PROVIDER == "supabase"
        # Compatibility for existing hosted projects. MinIO remains the dev default.
        host = urlsplit(self.endpoint).hostname or ""
        return bool(
            settings.SUPABASE_URL
            and settings.SUPABASE_SERVICE_ROLE_KEY
            and host.endswith(".supabase.co")
        )

    @staticmethod
    def _validate_object_key(object_key: str) -> None:
        """Reject path traversal and absolute paths."""
        if not object_key or ".." in object_key or object_key.startswith("/") or "\\" in object_key:
            raise AppException(
                message="Invalid object key path traversal detected",
                code="INVALID_OBJECT_KEY",
                status_code=400,
            )

    def upload_file(
        self,
        file_obj: BinaryIO,
        content_type: str,
        folder: str = "general",
        file_extension: str = "",
        filename: str | None = None,
    ) -> str:
        # 1. MIME type validation
        normalized_content_type = content_type.lower().split(";")[0].strip()
        if normalized_content_type not in ALLOWED_MIME_TYPES:
            raise AppException(
                message=f"File type '{content_type}' is not permitted",
                code="INVALID_FILE_TYPE",
                status_code=415,
            )

        # 2. File size validation
        file_obj.seek(0, io.SEEK_END)
        file_size = file_obj.tell()
        file_obj.seek(0)
        if file_size > MAX_FILE_SIZE_BYTES:
            raise AppException(
                message=f"File size exceeds maximum permitted limit of {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB",
                code="FILE_TOO_LARGE",
                status_code=413,
            )

        # 3. Magic byte signature verification
        validate_magic_bytes(file_obj, normalized_content_type)

        # 4. Path traversal defense on folder and extension
        if ".." in folder or folder.startswith("/") or "\\" in folder:
            raise AppException(
                message="Folder path contains illegal path traversal characters",
                code="INVALID_FOLDER_PATH",
                status_code=400,
            )
        clean_folder = re.sub(r"[^a-zA-Z0-9_\-/]", "", folder).strip("/") or "general"
        clean_ext = re.sub(r"[^a-zA-Z0-9]", "", file_extension.lstrip("."))
        ext_suffix = f".{clean_ext}" if clean_ext else ""

        if filename:
            clean_filename = re.sub(r"[^a-zA-Z0-9_\-]", "", filename)
            object_key = f"{clean_folder}/{clean_filename}{ext_suffix}"
        else:
            object_key = f"{clean_folder}/{uuid.uuid4()}{ext_suffix}"

        try:
            if self._is_supabase:
                self._rest(
                    "POST",
                    f"object/{self.bucket_name}/{object_key}",
                    file_obj.read(),
                    normalized_content_type,
                )
            else:
                self.s3_client.upload_fileobj(
                    file_obj,
                    self.bucket_name,
                    object_key,
                    ExtraArgs={"ContentType": normalized_content_type},
                )
            return object_key
        except Exception as exc:
            logger.error("file_upload_failed", error_type=type(exc).__name__)
            raise AppException(
                message="Failed to upload file to storage", code="UPLOAD_FAILED", status_code=500
            ) from exc

    def _rest(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        content_type: str = "application/json",
    ) -> bytes:
        """Use one credential and transport for Supabase private storage."""
        key = settings.SUPABASE_SERVICE_ROLE_KEY
        base = settings.SUPABASE_URL.rstrip("/")
        private = settings.STORAGE_PROVIDER == "supabase" and base == "http://tef-gateway:8000"
        if not key or not (private or base.startswith("https://")):
            raise ValueError("Invalid managed storage configuration")
        url = f"{base}/storage/v1/{quote(path, safe='/')}"
        headers = {"apikey": key, "Content-Type": content_type}
        if not key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {key}"
        response = httpx.request(
            method, url, content=body, headers=headers, timeout=10, follow_redirects=False
        )
        response.raise_for_status()
        return response.content

    def download_file(self, object_key: str) -> bytes:
        self._validate_object_key(object_key)
        try:
            if self._is_supabase:
                return self._rest("GET", f"object/authenticated/{self.bucket_name}/{object_key}")
            buffer = io.BytesIO()
            self.s3_client.download_fileobj(self.bucket_name, object_key, buffer)
            return buffer.getvalue()
        except Exception as exc:
            logger.debug("file_download_failed", error_type=type(exc).__name__)
            raise AppException(
                message="File not found or inaccessible",
                code="FILE_NOT_FOUND",
                status_code=404,
            ) from exc

    def generate_presigned_url(self, object_key: str, expiration_seconds: int = 3600) -> str:
        self._validate_object_key(object_key)
        capped_expiry = min(max(60, expiration_seconds), MAX_PRESIGNED_URL_EXPIRY_SECONDS)
        try:
            if self._is_supabase:
                path = f"object/sign/{self.bucket_name}/{object_key}"
                response = self._rest(
                    "POST", path, json.dumps({"expiresIn": capped_expiry}).encode()
                )
                signed_path = json.loads(response).get("signedURL")
                if not isinstance(signed_path, str) or not signed_path.startswith("/object/sign/"):
                    raise ValueError("Invalid storage signing response")
                origin = (settings.SUPABASE_PUBLIC_URL or settings.SUPABASE_URL).rstrip("/")
                return f"{origin}/storage/v1{signed_path}"
            return self.signing_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": object_key},
                ExpiresIn=capped_expiry,
            )
        except Exception as exc:
            logger.error("presigned_url_generation_failed", error_type=type(exc).__name__)
            raise AppException(
                message="Failed to generate presigned URL",
                code="STORAGE_SIGN_FAILED",
                status_code=500,
            ) from exc

    def delete_file(self, object_key: str) -> bool:
        self._validate_object_key(object_key)
        try:
            if self._is_supabase:
                self._rest(
                    "DELETE",
                    f"object/{self.bucket_name}",
                    json.dumps({"prefixes": [object_key]}).encode(),
                )
            else:
                self.s3_client.delete_object(Bucket=self.bucket_name, Key=object_key)
            return True
        except (OSError, BotoCoreError, ClientError, ValueError, httpx.HTTPError) as exc:
            logger.error("file_deletion_failed", error_type=type(exc).__name__)
            return False

    def check_health(self) -> bool:
        try:
            if self._is_supabase:
                bucket = json.loads(self._rest("GET", f"bucket/{self.bucket_name}"))
                return bucket.get("public") is False and bucket.get("id") == self.bucket_name
            self.s3_client.head_bucket(Bucket=self.bucket_name)
            return True
        except (OSError, BotoCoreError, ClientError, ValueError, httpx.HTTPError) as exc:
            logger.warning("storage_health_check_failed", error_type=type(exc).__name__)
            return False

    def ensure_bucket_exists(self) -> None:
        """Managed buckets are provisioned externally and checked by readiness."""
        if self._is_supabase:
            return
        try:
            self.s3_client.head_bucket(Bucket=self.bucket_name)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in {"404", "NoSuchBucket", "NotFound"}:
                logger.warning("storage_bucket_check_failed", error_type=type(exc).__name__)
                return
            try:
                self.s3_client.create_bucket(Bucket=self.bucket_name)
            except (OSError, BotoCoreError, ClientError) as error:
                logger.warning("storage_bucket_creation_failed", error_type=type(error).__name__)
        except (OSError, BotoCoreError, ValueError) as exc:
            logger.warning("storage_bucket_check_failed", error_type=type(exc).__name__)


# Global default storage service instance
storage_service: StorageService = S3StorageService(
    endpoint_url=settings.STORAGE_ENDPOINT,
    access_key=settings.STORAGE_ACCESS_KEY,
    secret_key=settings.STORAGE_SECRET_KEY,
    bucket_name=settings.STORAGE_BUCKET_NAME,
    use_ssl=settings.STORAGE_USE_SSL,
    region=settings.STORAGE_REGION,
    # The development Compose profile exposes its internal MinIO service on the host.
    signing_endpoint_url=(
        "http://localhost:9000"
        if settings.ENVIRONMENT == "development"
        and settings.STORAGE_ENDPOINT.rstrip("/") in {"minio:9000", "http://minio:9000"}
        else None
    ),
)


def get_storage() -> StorageService:
    """Dependency provider for storage service."""
    return storage_service


def check_storage_health() -> bool:
    return storage_service.check_health()
