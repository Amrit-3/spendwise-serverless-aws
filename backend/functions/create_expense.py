import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from common.db import get_table, get_user_id, to_api
from common.responses import response, error
from common.validation import validate_expense_data


def lambda_handler(event, context):
    try:
        data = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        data = None

    if not data or not isinstance(data, dict):
        return error(400, "Invalid or missing JSON payload in request body.")

    errors = validate_expense_data(data)
    if errors:
        return error(400, "Validation failed.", errors)

    item = {
        "userId": get_user_id(event),
        "expenseId": str(uuid.uuid4()),
        "title": data["title"].strip(),
        "amount": Decimal(str(round(float(data["amount"]), 2))),
        "category": data["category"].strip(),
        "date": data["date"].strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if data.get("notes"):
        item["notes"] = data["notes"].strip()

    get_table().put_item(Item=item)

    return response(201, {
        "status": "success",
        "message": "Expense created successfully.",
        "expense": to_api(item),
    })
