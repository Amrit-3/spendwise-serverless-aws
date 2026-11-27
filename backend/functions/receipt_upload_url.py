import json
import os
import uuid
import boto3
from botocore.config import Config

from common.db import get_table, get_user_id
from common.responses import response, error

ALLOWED_RECEIPT_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "application/pdf": "pdf",
}
MAX_RECEIPT_BYTES = 5 * 1024 * 1024  # 5 MB

_s3 = None


def _get_s3():
    global _s3
    if _s3 is None:
        region = os.environ.get("AWS_REGION", "ap-south-1")
        _s3 = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=f"https://s3.{region}.amazonaws.com",
            config=Config(signature_version="s3v4"),
        )
    return _s3


def lambda_handler(event, context):
    bucket = os.environ.get("RECEIPT_BUCKET")
    if not bucket:
        return error(503, "Receipt storage is not configured.")

    expense_id = (event.get("pathParameters") or {}).get("id")
    if not expense_id:
        return error(400, "Expense ID is required.")

    try:
        data = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        data = None

    if not data or not isinstance(data, dict):
        return error(400, "Invalid or missing JSON payload.")

    content_type = (data.get("content_type") or "").strip().lower()
    ext = ALLOWED_RECEIPT_TYPES.get(content_type)
    if not ext:
        return error(400, "Only JPG, PNG or PDF receipts are allowed.")

    try:
        size = int(data.get("file_size"))
    except (TypeError, ValueError):
        return error(400, "Valid file_size is required.")

    if size <= 0 or size > MAX_RECEIPT_BYTES:
        return error(400, "Receipt must be between 1 byte and 5 MB.")

    user_id = get_user_id(event)
    existing = get_table().get_item(
        Key={"userId": user_id, "expenseId": expense_id}
    ).get("Item")
    if not existing:
        return error(404, f"Expense with ID {expense_id} was not found.")

    key = f"receipts/{user_id}/{expense_id}/{uuid.uuid4().hex}.{ext}"
    presigned = _get_s3().generate_presigned_post(
        Bucket=bucket,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},
            ["content-length-range", 1, MAX_RECEIPT_BYTES],
        ],
        ExpiresIn=300,
    )

    return response(200, {
        "status": "success",
        "upload_url": presigned["url"],
        "fields": presigned["fields"],
        "key": key,
    })
