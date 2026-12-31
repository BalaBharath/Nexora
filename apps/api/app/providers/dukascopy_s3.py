"""Dukascopy historical daily-tick S3 transport (Requester Pays)."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from .historical import HistoricalTickProvider

BUCKET_DEFAULT = "cfg-public-proper-wallaby"
REGION_DEFAULT = "eu-west-1"


class DukascopyS3Provider:
    provider_id = "dukascopy_s3"

    def __init__(self, bucket: str | None = None, region: str | None = None):
        self.bucket = bucket or os.getenv("DUKASCOPY_S3_BUCKET", BUCKET_DEFAULT)
        self.region = region or os.getenv("DUKASCOPY_S3_REGION", REGION_DEFAULT)
        self._client = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import boto3
            from botocore.config import Config
        except ImportError as exc:
            raise RuntimeError("Dukascopy S3 support requires boto3. Install requirements.txt.") from exc
        profile = os.getenv("AWS_PROFILE", "").strip()
        session = boto3.Session(profile_name=profile) if profile else boto3.Session()
        self._client = session.client(
            "s3", region_name=self.region,
            config=Config(retries={"max_attempts": 5, "mode": "adaptive"}, connect_timeout=10,
                          read_timeout=120, max_pool_connections=2),
        )
        return self._client

    @staticmethod
    def object_key(symbol: str, day) -> str:
        return f"{symbol}/{day.year:04d}/{day.month - 1:02d}/{day.day:02d}_ticks.bi5"

    def list_instruments(self) -> list[str]:
        client = self._get_client()
        paginator = client.get_paginator("list_objects_v2")
        names: set[str] = set()
        for page in paginator.paginate(Bucket=self.bucket, Delimiter="/", RequestPayer="requester"):
            for prefix in page.get("CommonPrefixes", []):
                value = prefix.get("Prefix", "").strip("/").upper()
                if value:
                    names.add(value)
        return sorted(names)

    def download_daily_file(
        self, symbol: str, day, destination: Path, force_download: bool = False
    ) -> dict[str, Any] | None:
        """Download a daily BI5 object atomically; verify the advertised byte length."""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        key = self.object_key(symbol, day)
        if destination.is_file() and destination.stat().st_size > 0 and not force_download:
            digest = hashlib.sha256()
            with destination.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            return {"key": key, "raw_path": str(destination), "sha256": digest.hexdigest(),
                    "size_bytes": destination.stat().st_size, "etag": None, "cache_hit": True}

        client = self._get_client()
        try:
            response = client.get_object(Bucket=self.bucket, Key=key, RequestPayer="requester")
        except Exception as exc:
            response_meta = getattr(exc, "response", {}) or {}
            code = str(response_meta.get("Error", {}).get("Code", ""))
            status = response_meta.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
                return None
            if exc.__class__.__name__ in {"NoCredentialsError", "PartialCredentialsError"}:
                raise RuntimeError("AWS credentials were not found. Configure an AWS CLI profile or standard AWS environment variables.") from exc
            raise RuntimeError(f"Dukascopy S3 download failed for {key}: {exc}") from exc

        part_path = destination.with_suffix(destination.suffix + ".part")
        digest = hashlib.sha256()
        size = 0
        expected_size = response.get("ContentLength")
        body = response["Body"]
        try:
            with part_path.open("wb") as output:
                for chunk in body.iter_chunks(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    output.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                output.flush()
                os.fsync(output.fileno())
            if size == 0:
                raise RuntimeError(f"Dukascopy returned an empty object for {key}; raw file was not committed")
            if expected_size is not None and size != int(expected_size):
                raise RuntimeError(f"Incomplete S3 object for {key}: expected {expected_size} bytes, received {size}")
            os.replace(part_path, destination)
        except Exception:
            part_path.unlink(missing_ok=True)
            raise
        finally:
            try:
                body.close()
            except Exception:
                pass

        etag = str(response.get("ETag", "")).strip('"') or None
        return {"key": key, "raw_path": str(destination), "sha256": digest.hexdigest(),
                "size_bytes": size, "etag": etag, "cache_hit": False}
