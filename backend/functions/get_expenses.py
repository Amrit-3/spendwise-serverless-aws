from boto3.dynamodb.conditions import Key

from common.db import get_table, get_user_id, to_api
from common.responses import response

SORT_KEYS = {
    "date": lambda e: e.get("date", ""),
    "amount": lambda e: float(e.get("amount", 0)),
    "title": lambda e: e.get("title", "").lower(),
    "category": lambda e: e.get("category", "").lower(),
    "id": lambda e: e.get("id", ""),
}


def _query_all(user_id):
    table = get_table()
    kwargs = {"KeyConditionExpression": Key("userId").eq(user_id)}
    items = []
    while True:
        resp = table.query(**kwargs)
        items.extend(resp["Items"])
        if "LastEvaluatedKey" not in resp:
            return items
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def lambda_handler(event, context):
    params = event.get("queryStringParameters") or {}
    search = (params.get("search") or "").strip().lower()
    category = (params.get("category") or "").strip()
    start_date = (params.get("start_date") or "").strip()
    end_date = (params.get("end_date") or "").strip()
    sort_by = (params.get("sort_by") or "date").strip().lower()
    reverse = (params.get("order") or "desc").strip().lower() != "asc"

    expenses = [to_api(i) for i in _query_all(get_user_id(event))]

    if search:
        expenses = [
            e for e in expenses
            if search in e.get("title", "").lower()
            or search in (e.get("notes") or "").lower()
        ]
    if category and category.lower() != "all":
        expenses = [e for e in expenses if e.get("category") == category]
    if start_date:
        expenses = [e for e in expenses if e.get("date", "") >= start_date]
    if end_date:
        expenses = [e for e in expenses if e.get("date", "") <= end_date]

    expenses.sort(key=SORT_KEYS.get(sort_by, SORT_KEYS["date"]), reverse=reverse)

    total = sum(float(e["amount"]) for e in expenses)
    return response(200, {
        "status": "success",
        "count": len(expenses),
        "total_amount": round(total, 2),
        "expenses": expenses,
    })
