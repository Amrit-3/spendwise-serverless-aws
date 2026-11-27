import os
import boto3

_table = None


def get_table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def get_user_id(event):
    """Phase 7 supplies the Cognito 'sub' claim. Until then, use a fixed user."""
    claims = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
    )
    return claims.get("sub", "demo-user")


def to_api(item):
    """Convert a DynamoDB item to the shape your frontend expects."""
    out = dict(item)
    out["id"] = out.pop("expenseId")
    out.pop("userId", None)
    return out
