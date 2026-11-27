import os
import boto3

from common.db import get_table, get_user_id
from common.responses import response, error

_s3 = None


def _get_s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def lambda_handler(event, context):
    expense_id = (event.get("pathParameters") or {}).get("id")
    if not expense_id:
        return error(400, "Expense ID is required.")

    res = get_table().delete_item(
        Key={"userId": get_user_id(event), "expenseId": expense_id},
        ReturnValues="ALL_OLD",
    )
    deleted = res.get("Attributes")
    if not deleted:
        return error(404, f"Expense with ID {expense_id} was not found.")

    receipt_bucket = os.environ.get("RECEIPT_BUCKET")
    receipt_key = deleted.get("receipt_key")
    if receipt_bucket and receipt_key:
        try:
            _get_s3().delete_object(Bucket=receipt_bucket, Key=receipt_key)
        except Exception as exc:
            print(f"[S3] could not delete receipt {receipt_key}: {exc}")

    return response(200, {
        "status": "success",
        "message": "Expense deleted successfully.",
        "id": expense_id,
    })
