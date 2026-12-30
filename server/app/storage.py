"""Lưu trữ file upload: object storage S3-compatible (Backblaze B2) hoặc đĩa local.

Vì sao: đĩa của Render là tạm — redeploy/restart là mất file, trong khi bản
ghi ở Neon vẫn còn (sự cố 30/12/2026: cả kho tài liệu 404 FILE_NOT_FOUND).
Khi có đủ env S3_* thì file ghi/đọc ở bucket private; thiếu env (dev local,
test) thì fallback đĩa UPLOAD_FOLDER như cũ. Đọc luôn thử bucket trước rồi
mới tới đĩa để file cũ còn sót trên đĩa vẫn mở được trong giai đoạn chuyển.

Env:
  S3_ENDPOINT_URL       vd https://s3.us-east-005.backblazeb2.com
  S3_BUCKET             tên bucket (private)
  S3_ACCESS_KEY_ID      application keyID (B2) / access key (S3)
  S3_SECRET_ACCESS_KEY  applicationKey (B2) / secret key (S3)
  S3_REGION             vd us-east-005 (suy từ endpoint nếu bỏ trống)
"""

from __future__ import annotations

import mimetypes
import os

from flask import current_app

_client = None


def _config():
    cfg = current_app.config
    return {
        "endpoint": cfg.get("S3_ENDPOINT_URL") or "",
        "bucket": cfg.get("S3_BUCKET") or "",
        "key_id": cfg.get("S3_ACCESS_KEY_ID") or "",
        "secret": cfg.get("S3_SECRET_ACCESS_KEY") or "",
        "region": cfg.get("S3_REGION") or "",
    }


def s3_enabled() -> bool:
    c = _config()
    return bool(c["endpoint"] and c["bucket"] and c["key_id"] and c["secret"])


def _s3_client():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config as BotoConfig

        c = _config()
        region = c["region"]
        if not region:
            # s3.<region>.backblazeb2.com -> <region>
            host = c["endpoint"].split("//", 1)[-1].split("/", 1)[0]
            parts = host.split(".")
            region = parts[1] if len(parts) > 2 and parts[0] == "s3" else "us-east-1"
        _client = boto3.client(
            "s3",
            endpoint_url=c["endpoint"],
            aws_access_key_id=c["key_id"],
            aws_secret_access_key=c["secret"],
            region_name=region,
            config=BotoConfig(
                signature_version="s3v4",
                connect_timeout=10,
                read_timeout=30,
                retries={"max_attempts": 2},
            ),
        )
    return _client


def _normalize_key(key: str) -> str:
    key = (key or "").replace("\\", "/").lstrip("/")
    parts = [p for p in key.split("/") if p not in ("", ".", "..")]
    return "/".join(parts)


def _local_path(key: str) -> str:
    root = current_app.config.get("UPLOAD_FOLDER") or os.path.join(
        current_app.instance_path, "uploads"
    )
    return os.path.join(root, *_normalize_key(key).split("/"))


def save_bytes(key: str, data: bytes) -> str:
    """Ghi file theo key tương đối (vd documents/<uuid>.txt). Trả key đã chuẩn hoá."""
    key = _normalize_key(key)
    if s3_enabled():
        content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
        _s3_client().put_object(
            Bucket=_config()["bucket"], Key=key, Body=data, ContentType=content_type
        )
        return key
    path = _local_path(key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return key


def read_bytes(key: str) -> bytes | None:
    """Đọc file; None nếu không tồn tại ở cả bucket lẫn đĩa local."""
    key = _normalize_key(key)
    if s3_enabled():
        try:
            obj = _s3_client().get_object(Bucket=_config()["bucket"], Key=key)
            return obj["Body"].read()
        except Exception as exc:  # noqa: BLE001 - thử đĩa local trước khi kết luận mất
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if code not in ("NoSuchKey", "404", "NotFound"):
                current_app.logger.warning("Đọc object storage lỗi (%s): %s", key, exc)
    path = _local_path(key)
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def exists(key: str) -> bool:
    key = _normalize_key(key)
    if s3_enabled():
        try:
            _s3_client().head_object(Bucket=_config()["bucket"], Key=key)
            return True
        except Exception:  # noqa: BLE001
            pass
    return os.path.isfile(_local_path(key))


def delete_file(key: str) -> None:
    """Xoá best-effort ở cả bucket lẫn đĩa; không ném lỗi."""
    if not key:
        return
    key = _normalize_key(key)
    if s3_enabled():
        try:
            _s3_client().delete_object(Bucket=_config()["bucket"], Key=key)
        except Exception as exc:  # noqa: BLE001
            current_app.logger.warning("Xoá object storage lỗi (%s): %s", key, exc)
    try:
        os.remove(_local_path(key))
    except OSError:
        pass
