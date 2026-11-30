import os
import uuid

from botocore.exceptions import ClientError


class MemoryStorage:
    def __init__(self):
        self.objects = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.objects[key] = (content, content_type)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def get(self, key: str) -> tuple[bytes, str]:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def signed_url(self, key: str, expires_seconds: int = 300) -> str:
        if key not in self.objects:
            raise KeyError("Object does not exist")
        return f"/recordings/object/{uuid.uuid4().hex}?key={key}&expires={expires_seconds}"


memory_storage = MemoryStorage()


class S3RecordingStorage:
    def __init__(self):
        import boto3

        self.bucket = os.environ["RECORDING_BUCKET"]
        region = os.environ.get("AWS_REGION", "")
        self.client = boto3.client(
            "s3",
            region_name=region or None,
            endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
        )

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as error:
            if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                return False
            raise

    def get(self, key: str) -> tuple[bytes, str]:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read(), response.get("ContentType", "application/octet-stream")

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def signed_url(self, key: str, expires_seconds: int = 300) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_seconds,
        )


if os.environ.get("RECORDING_STORAGE", "memory").strip().lower() == "s3":
    memory_storage = S3RecordingStorage()
