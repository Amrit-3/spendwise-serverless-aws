import json
from decimal import Decimal


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def response(status_code, body):
    # CORS headers are configured on API Gateway in Phase 4, not here.
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, cls=_DecimalEncoder),
    }


def error(status_code, message, errors=None):
    body = {"status": "error", "message": message}
    if errors:
        body["errors"] = errors
    return response(status_code, body)
