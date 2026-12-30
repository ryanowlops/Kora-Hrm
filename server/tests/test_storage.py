"""Lưu trữ file upload: đĩa local khi thiếu env S3, bucket khi có env.

Bối cảnh: đĩa Render là tạm, redeploy mất file trong khi bản ghi Neon còn
(sự cố 30/12/2026). File phải ở object storage (Backblaze B2) khi đã cấu
hình S3_*; dev/test thiếu env thì fallback đĩa như cũ.
"""

import io

from app import storage


class _FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.objects[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            err = Exception("NoSuchKey")
            err.response = {"Error": {"Code": "NoSuchKey"}}
            raise err
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise Exception("404")
        return {}

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def _enable_s3(app, monkeypatch):
    fake = _FakeS3()
    app.config.update(
        S3_ENDPOINT_URL="https://s3.us-east-005.backblazeb2.com",
        S3_BUCKET="kora-hrm",
        S3_ACCESS_KEY_ID="key-id",
        S3_SECRET_ACCESS_KEY="secret",
        S3_REGION="us-east-005",
    )
    monkeypatch.setattr(storage, "_client", fake)
    return fake


def test_local_fallback_roundtrip(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    key = storage.save_bytes("documents/a.txt", "xin chào".encode())
    assert key == "documents/a.txt"
    assert storage.exists(key)
    assert storage.read_bytes(key).decode() == "xin chào"
    storage.delete_file(key)
    assert storage.read_bytes(key) is None


def test_s3_roundtrip(app, tmp_path, monkeypatch):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    fake = _enable_s3(app, monkeypatch)
    key = storage.save_bytes("cv/b.pdf", b"%PDF-fake")
    assert fake.objects[("kora-hrm", "cv/b.pdf")] == b"%PDF-fake"
    assert storage.exists(key)
    assert storage.read_bytes(key) == b"%PDF-fake"
    storage.delete_file(key)
    assert storage.read_bytes(key) is None


def test_read_falls_back_to_local_when_bucket_misses(app, tmp_path, monkeypatch):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    _enable_s3(app, monkeypatch)
    legacy = tmp_path / "documents" / "old.txt"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"legacy")
    assert storage.read_bytes("documents/old.txt") == b"legacy"


def test_key_traversal_is_stripped(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    key = storage.save_bytes("../documents/../../etc/passwd.txt", b"x")
    assert key == "documents/etc/passwd.txt"
    assert (tmp_path / "documents" / "etc" / "passwd.txt").exists()
