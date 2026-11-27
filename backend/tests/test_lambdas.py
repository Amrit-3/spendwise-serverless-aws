import json
import os
import sys
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import common.db as db_mod
from functions import (
    create_expense,
    delete_expense,
    get_expense,
    get_expenses,
    get_stats,
    receipt,
    receipt_upload_url,
    update_expense,
)


class FakeTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item):
        self.items[(Item["userId"], Item["expenseId"])] = dict(Item)

    def get_item(self, Key):
        item = self.items.get((Key["userId"], Key["expenseId"]))
        return {"Item": dict(item)} if item else {}

    def query(self, KeyConditionExpression, **kwargs):
        user_id = KeyConditionExpression._values[1]
        matched = [dict(v) for (u, _), v in self.items.items() if u == user_id]
        return {"Items": matched}

    def update_item(
        self,
        Key,
        UpdateExpression,
        ExpressionAttributeNames=None,
        ExpressionAttributeValues=None,
        ReturnValues=None,
    ):
        item = self.items.get((Key["userId"], Key["expenseId"]), {})
        names = ExpressionAttributeNames or {}
        values = ExpressionAttributeValues or {}
        if UpdateExpression.startswith("SET "):
            set_part = UpdateExpression[4:]
            remove_part = ""
            if " REMOVE " in set_part:
                set_part, remove_part = set_part.split(" REMOVE ", 1)
            for assign in set_part.split(","):
                lhs, rhs = [s.strip() for s in assign.split("=", 1)]
                item[names.get(lhs, lhs)] = values[rhs]
            for rem in [s.strip() for s in remove_part.split(",") if s.strip()]:
                item.pop(names.get(rem, rem), None)
        elif UpdateExpression.startswith("REMOVE "):
            for rem in [s.strip() for s in UpdateExpression[7:].split(",") if s.strip()]:
                item.pop(names.get(rem, rem), None)
        self.items[(Key["userId"], Key["expenseId"])] = item
        return {"Attributes": dict(item)}

    def delete_item(self, Key, ReturnValues=None):
        item = self.items.pop((Key["userId"], Key["expenseId"]), None)
        return {"Attributes": dict(item)} if item else {}


def make_event(user_id="user-1", body=None, path_params=None, query_params=None, method="GET"):
    event = {
        "requestContext": {
            "authorizer": {"jwt": {"claims": {"sub": user_id}}},
            "http": {"method": method},
        }
    }
    if body is not None:
        event["body"] = json.dumps(body) if isinstance(body, dict) else body
    if path_params is not None:
        event["pathParameters"] = path_params
    if query_params is not None:
        event["queryStringParameters"] = query_params
    return event


@pytest.fixture
def fake_table(monkeypatch):
    table = FakeTable()
    monkeypatch.setattr(db_mod, "_table", table)
    return table


def test_missing_sub_rejected():
    with pytest.raises(PermissionError):
        db_mod.get_user_id({})


def test_create_validation_errors(fake_table):
    res = create_expense.lambda_handler(
        make_event(body={"title": "", "amount": -5, "category": "", "date": "bad"}, method="POST"),
        None,
    )
    assert res["statusCode"] == 400
    body = json.loads(res["body"])
    assert body["status"] == "error"
    assert len(body["errors"]) == 4


def test_crud_and_user_isolation(fake_table):
    # User 1 creates an expense
    res = create_expense.lambda_handler(
        make_event(
            user_id="user-1",
            body={
                "title": "Coffee",
                "amount": 4.5,
                "category": "Food & Dining",
                "date": "2026-11-26",
                "notes": "Morning latte",
            },
            method="POST",
        ),
        None,
    )
    assert res["statusCode"] == 201
    exp_id = json.loads(res["body"])["expense"]["id"]

    # User 1 can fetch it; User 2 cannot
    assert get_expense.lambda_handler(
        make_event(user_id="user-1", path_params={"id": exp_id}), None
    )["statusCode"] == 200
    assert get_expense.lambda_handler(
        make_event(user_id="user-2", path_params={"id": exp_id}), None
    )["statusCode"] == 404

    # User 1 updates it
    upd = update_expense.lambda_handler(
        make_event(
            user_id="user-1",
            path_params={"id": exp_id},
            body={
                "title": "Lunch",
                "amount": 15.0,
                "category": "Food & Dining",
                "date": "2026-11-26",
                "notes": "",
            },
            method="PUT",
        ),
        None,
    )
    assert upd["statusCode"] == 200
    assert json.loads(upd["body"])["expense"]["title"] == "Lunch"

    # User 1 deletes it
    dele = delete_expense.lambda_handler(
        make_event(user_id="user-1", path_params={"id": exp_id}, method="DELETE"), None
    )
    assert dele["statusCode"] == 200
    assert get_expense.lambda_handler(
        make_event(user_id="user-1", path_params={"id": exp_id}), None
    )["statusCode"] == 404


def test_search_filter_sort_and_stats(fake_table):
    samples = [
        {"title": "Uber", "amount": 20, "category": "Transportation", "date": "2026-10-10"},
        {"title": "Groceries", "amount": 80, "category": "Food & Dining", "date": "2026-11-05"},
    ]
    for s in samples:
        create_expense.lambda_handler(make_event(body=s, method="POST"), None)

    filtered = get_expenses.lambda_handler(
        make_event(query_params={"search": "grocer", "category": "Food & Dining"}), None
    )
    data = json.loads(filtered["body"])
    assert data["count"] == 1
    assert data["total_amount"] == 80.0

    stats_res = get_stats.lambda_handler(make_event(), None)
    stats = json.loads(stats_res["body"])["stats"]
    assert stats["total_spending"] == 100.0
    assert stats["transaction_count"] == 2
    assert stats["average_expense"] == 50.0
    assert len(stats["category_spending"]) == 2
    assert len(stats["monthly_spending"]) == 2


def test_receipt_validation_and_lifecycle(fake_table, monkeypatch):
    monkeypatch.setenv("RECEIPT_BUCKET", "spendwise-receipts-12345")
    fake_s3 = MagicMock()
    fake_s3.generate_presigned_post.return_value = {
        "url": "https://s3.ap-south-1.amazonaws.com/spendwise-receipts-12345",
        "fields": {"key": "k"},
    }
    fake_s3.generate_presigned_url.return_value = "https://signed-download-url"
    monkeypatch.setattr(receipt_upload_url, "_s3", fake_s3)
    monkeypatch.setattr(receipt, "_s3", fake_s3)

    res = create_expense.lambda_handler(
        make_event(
            body={"title": "Train", "amount": 12, "category": "Travel", "date": "2026-11-27"},
            method="POST",
        ),
        None,
    )
    exp_id = json.loads(res["body"])["expense"]["id"]

    # Reject bad type and >5 MB
    assert receipt_upload_url.lambda_handler(
        make_event(path_params={"id": exp_id}, body={"content_type": "text/plain", "file_size": 100}),
        None,
    )["statusCode"] == 400
    assert receipt_upload_url.lambda_handler(
        make_event(
            path_params={"id": exp_id},
            body={"content_type": "application/pdf", "file_size": 6 * 1024 * 1024},
        ),
        None,
    )["statusCode"] == 400

    # Valid upload URL
    up = receipt_upload_url.lambda_handler(
        make_event(
            path_params={"id": exp_id},
            body={"content_type": "image/png", "file_size": 2048},
            method="POST",
        ),
        None,
    )
    assert up["statusCode"] == 200
    key = json.loads(up["body"])["key"]

    # Reject tampered key belonging to another user
    assert receipt.lambda_handler(
        make_event(
            path_params={"id": exp_id},
            body={"receipt_key": "receipts/other-user/x/y.png"},
            method="PUT",
        ),
        None,
    )["statusCode"] == 400

    # Save, download, and delete receipt
    assert receipt.lambda_handler(
        make_event(path_params={"id": exp_id}, body={"receipt_key": key}, method="PUT"), None
    )["statusCode"] == 200
    assert receipt.lambda_handler(
        make_event(path_params={"id": exp_id}, method="GET"), None
    )["statusCode"] == 200
    assert receipt.lambda_handler(
        make_event(path_params={"id": exp_id}, method="DELETE"), None
    )["statusCode"] == 200
    fake_s3.delete_object.assert_called_once()
    