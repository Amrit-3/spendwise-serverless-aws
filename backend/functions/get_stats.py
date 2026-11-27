from collections import defaultdict
from datetime import datetime
from boto3.dynamodb.conditions import Key

from common.db import get_table, get_user_id, to_api
from common.responses import response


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
    expenses = [to_api(i) for i in _query_all(get_user_id(event))]
    transaction_count = len(expenses)

    if transaction_count == 0:
        return response(200, {
            "status": "success",
            "stats": {
                "total_spending": 0.0,
                "transaction_count": 0,
                "average_expense": 0.0,
                "highest_expense": None,
                "category_spending": [],
                "monthly_spending": [],
                "recent_expenses": [],
            },
        })

    total_spending = round(sum(float(e.get("amount", 0)) for e in expenses), 2)
    average_expense = round(total_spending / transaction_count, 2)
    highest_expense = max(expenses, key=lambda e: float(e.get("amount", 0)))

    cat_totals = defaultdict(float)
    cat_counts = defaultdict(int)
    month_totals = defaultdict(float)
    month_counts = defaultdict(int)

    for e in expenses:
        amt = float(e.get("amount", 0))
        cat = e.get("category", "Other")
        cat_totals[cat] += amt
        cat_counts[cat] += 1

        month_key = (e.get("date") or "")[:7]
        if month_key:
            month_totals[month_key] += amt
            month_counts[month_key] += 1

    category_spending = []
    for cat, tot in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True):
        pct = round((tot / total_spending) * 100, 1) if total_spending > 0 else 0.0
        category_spending.append({
            "category": cat,
            "total": round(tot, 2),
            "count": cat_counts[cat],
            "percentage": pct,
        })

    monthly_spending = []
    for m_str in sorted(month_totals.keys()):
        try:
            m_label = datetime.strptime(m_str, "%Y-%m").strftime("%b %Y")
        except ValueError:
            m_label = m_str
        monthly_spending.append({
            "month": m_str,
            "label": m_label,
            "total": round(month_totals[m_str], 2),
            "count": month_counts[m_str],
        })

    recent_expenses = sorted(
        expenses, key=lambda e: e.get("date", ""), reverse=True
    )[:5]

    return response(200, {
        "status": "success",
        "stats": {
            "total_spending": total_spending,
            "transaction_count": transaction_count,
            "average_expense": average_expense,
            "highest_expense": highest_expense,
            "category_spending": category_spending,
            "monthly_spending": monthly_spending,
            "recent_expenses": recent_expenses,
        },
    })
