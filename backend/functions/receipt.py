import json
import os
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from common.db import get_table, get_user_id
from common.responses import response, error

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

    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "GET"
    ).upper()

    user_id = get_user_id(event)
    table = get_table()
    key = {"userId": user_id, "expenseId": expense_id}
    existing = table.get_item(Key=key).get("Item")
    if not existing:
        return error(404, f"Expense with ID {expense_id} was not found.")

    if method == "GET":
        receipt_key = existing.get("receipt_key")
        if not receipt_key:
            return error(404, "No receipt for this expense.")

        url = _get_s3().generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": receipt_key},
            ExpiresIn=300,
        )
        return response(200, {"status": "success", "url": url})

    if method == "PUT":
        try:
            data = json.loads(event.get("body") or "{}")
        except json.JSONDecodeError:
            data = None

        new_key = (data or {}).get("receipt_key") if isinstance(data, dict) else None
        expected_prefix = f"receipts/{user_id}/{expense_id}/"
        if not new_key or not isinstance(new_key, str) or not new_key.startswith(expected_prefix):
            return error(400, "Invalid receipt_key.")

        try:
            _get_s3().head_object(Bucket=bucket, Key=new_key)
        except ClientError:
            return error(400, "Uploaded receipt not found in storage.")

        old_key = existing.get("receipt_key")
        table.update_item(
            Key=key,
            UpdateExpression="SET receipt_key = :k",
            ExpressionAttributeValues={":k": new_key},
        )

        if old_key and old_key != new_key:
            try:
                _get_s3().delete_object(Bucket=bucket, Key=old_key)
            except Exception as exc:
                print(f"[S3] could not delete old receipt {old_key}: {exc}")

        return response(200, {
            "status": "success",
            "message": "Receipt saved.",
            "receipt_key": new_key,
        })

    if method == "DELETE":
        old_key = existing.get("receipt_key")
        if not old_key:
            return error(404, "No receipt for this expense.")

        _get_s3().delete_object(Bucket=bucket, Key=old_key)
        table.update_item(
            Key=key,
            UpdateExpression="REMOVE receipt_key",
        )
        return response(200, {"status": "success", "message": "Receipt deleted."})

    return error(405, f"Method {method} not allowed.")
