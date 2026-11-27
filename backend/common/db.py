import os
import boto3

_table = None


def get_table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def get_user_id(event):
    """Extract authenticated Cognito user ID ('sub' claim) from API Gateway JWT."""
    claims = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
    )
    sub = claims.get("sub")
    if not sub:
        raise PermissionError("Missing authenticated user claim.")
    return sub


def to_api(item):
    """Convert a DynamoDB item to the shape your frontend expects."""
    out = dict(item)
    out["id"] = out.pop("expenseId")
    out.pop("userId", None)
    return out
