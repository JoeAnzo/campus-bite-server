import uuid

import boto3
from botocore.config import Config
from django.conf import settings


def get_neon_s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.NEON_STORAGE_ENDPOINT,
        aws_access_key_id=settings.NEON_STORAGE_ACCESS_KEY_ID,
        aws_secret_access_key=settings.NEON_STORAGE_SECRET_ACCESS_KEY,
        region_name=settings.NEON_STORAGE_REGION,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style":"path"},
        ),
    )

def upload_image_to_neon(file_obj, folder="images"):
    """Uploads an image file directly from Django to a public_read Neon bucket."""
    required_settings = (
        settings.NEON_STORAGE_ENDPOINT,
        settings.NEON_STORAGE_ACCESS_KEY_ID,
        settings.NEON_STORAGE_SECRET_ACCESS_KEY,
        settings.NEON_STORAGE_REGION,
        settings.NEON_STORAGE_BUCKET,
    )
    if not all(required_settings):
        raise RuntimeError("Neon object storage is not fully configured.")

    s3 = get_neon_s3_client()
    ext = file_obj.name.rsplit(".", 1)[-1].lower()
    object_key = f"{folder}/{uuid.uuid4().hex}.{ext}"

    s3.put_object(
        Bucket=settings.NEON_STORAGE_BUCKET,
        Key=object_key,
        Body=file_obj.read(),
        ContentType=file_obj.content_type,
    )

    endpoint = settings.NEON_STORAGE_ENDPOINT.rstrip("/")
    return f"{endpoint}/{settings.NEON_STORAGE_BUCKET}/{object_key}"

def upload_avatar_to_neon(file_obj, user_id):
    return upload_image_to_neon(file_obj, folder=f"avatars/{user_id}")