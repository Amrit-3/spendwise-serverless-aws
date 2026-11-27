import json
from decimal import Decimal

from common.db import get_table, get_user_id, to_api
from common.responses import response, error
from common.validation import validate_expense_data


def lambda_handler(event, context):
    expense_id = (event.get("pathParameters") or {}).get("id")
    if not expense_id:
        return error(400, "Expense ID is required.")

    try:
        data = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        data = None

    if not data or not isinstance(data, dict):
        return error(400, "Invalid or missing JSON payload in request body.")

    table = get_table()
    key = {"userId": get_user_id(event), "expenseId": expense_id}
    existing = table.get_item(Key=key).get("Item")
    if not existing:
        return error(404, f"Expense with ID {expense_id} was not found.")

    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "PUT"
    ).upper()
    errors = validate_expense_data(data, is_update=(method == "PATCH"))
    if errors:
        return error(400, "Validation failed.", errors)

    set_parts = [
        "#title = :title",
        "#amount = :amount",
        "#category = :category",
        "#date = :date",
    ]
    names = {
        "#title": "title",
        "#amount": "amount",
        "#category": "category",
        "#date": "date",
    }
    values = {
        ":title": data.get("title", existing["title"]).strip(),
        ":amount": Decimal(str(round(float(data.get("amount", existing["amount"])), 2))),
        ":category": data.get("category", existing["category"]).strip(),
        ":date": data.get("date", existing["date"]).strip(),
    }

    update_expr = ""
    if "notes" in data:
        notes_val = (data["notes"] or "").strip()
        names["#notes"] = "notes"
        if notes_val:
            set_parts.append("#notes = :notes")
            values[":notes"] = notes_val
        else:
            update_expr = f"SET {', '.join(set_parts)} REMOVE #notes"

    if not update_expr:
        update_expr = f"SET {', '.join(set_parts)}"

    res = table.update_item(
        Key=key,
        UpdateExpression=update_expr,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
        ReturnValues="ALL_NEW",
    )

    return response(200, {
        "status": "success",
        "message": "Expense updated successfully.",
        "expense": to_api(res["Attributes"]),
    })
