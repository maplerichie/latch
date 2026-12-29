import shutil
from functools import lru_cache
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings


class Storage:
    def put(self, source: Path, object_key: str, content_type: str) -> None:
        raise NotImplementedError

    def presign(self, object_key: str, filename: str) -> str:
        raise NotImplementedError

    def delete(self, object_key: str) -> None:
        raise NotImplementedError


class LocalStorage(Storage):
    def __init__(self) -> None:
        self.root = Path(get_settings().local_storage_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid object key")
        return path

    def put(self, source: Path, object_key: str, content_type: str) -> None:
        destination = self.path_for(object_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)

    def presign(self, object_key: str, filename: str) -> str:
        return f"/api/files/{object_key}"

    def delete(self, object_key: str) -> None:
        path = self.path_for(object_key)
        if path.is_file():
            path.unlink()


class S3Storage(Storage):
    def __init__(self) -> None:
        settings = get_settings()
        self.bucket = settings.s3_bucket
        client_options = {
            "region_name": settings.s3_region,
            "aws_access_key_id": settings.s3_access_key,
            "aws_secret_access_key": settings.s3_secret_key,
            "config": Config(signature_version="s3v4"),
        }
        self.client = boto3.client("s3", endpoint_url=settings.s3_endpoint_url, **client_options)
        self.public_client = boto3.client("s3", endpoint_url=settings.s3_public_endpoint_url, **client_options)
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            if code not in {"404", "NoSuchBucket", "NotFound"}:
                raise
            try:
                self.client.create_bucket(Bucket=self.bucket)
            except ClientError as create_error:
                if str(create_error.response.get("Error", {}).get("Code", "")) not in {"BucketAlreadyExists", "BucketAlreadyOwnedByYou"}:
                    raise

    def put(self, source: Path, object_key: str, content_type: str) -> None:
        self.client.upload_file(
            str(source),
            self.bucket,
            object_key,
            ExtraArgs={"ContentType": content_type},
        )

    def presign(self, object_key: str, filename: str) -> str:
        return self.public_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": object_key,
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
            },
            ExpiresIn=900,
        )

    def delete(self, object_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=object_key)


@lru_cache
def get_storage() -> Storage:
    return S3Storage() if get_settings().storage_backend == "s3" else LocalStorage()
