from common.db import get_table, get_user_id, to_api
from common.responses import response, error


def lambda_handler(event, context):
    expense_id = (event.get("pathParameters") or {}).get("id")
    if not expense_id:
        return error(400, "Expense ID is required.")

    resp = get_table().get_item(
        Key={"userId": get_user_id(event), "expenseId": expense_id}
    )
    item = resp.get("Item")
    if not item:
        return error(404, f"Expense with ID {expense_id} was not found.")

    return response(200, {
        "status": "success",
        "expense": to_api(item),
    })
