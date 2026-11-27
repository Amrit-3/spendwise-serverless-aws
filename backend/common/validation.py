from datetime import datetime


def validate_expense_data(data, is_update=False):
    errors = []

    if "title" in data or not is_update:
        title = data.get("title")
        if not title or not isinstance(title, str) or not title.strip():
            errors.append("Title is required and must be a non-empty string.")
        elif len(title.strip()) > 150:
            errors.append("Title must not exceed 150 characters.")

    if "amount" in data or not is_update:
        amount = data.get("amount")
        if amount is None:
            errors.append("Amount is required.")
        else:
            try:
                val = float(amount)
                if val <= 0:
                    errors.append("Amount must be greater than 0.")
                elif val > 1_000_000_000:
                    errors.append("Amount must be less than 1,000,000,000.")
            except (ValueError, TypeError):
                errors.append("Amount must be a valid number.")

    if "category" in data or not is_update:
        category = data.get("category")
        if not category or not isinstance(category, str) or not category.strip():
            errors.append("Category is required.")
        elif len(category.strip()) > 100:
            errors.append("Category must not exceed 100 characters.")

    if "date" in data or not is_update:
        date_str = data.get("date")
        if not date_str or not isinstance(date_str, str):
            errors.append("Date is required in YYYY-MM-DD format.")
        else:
            try:
                datetime.strptime(date_str.strip(), "%Y-%m-%d")
            except ValueError:
                errors.append("Date must be a valid date in YYYY-MM-DD format.")

    if "notes" in data and data["notes"] is not None:
        notes = data["notes"]
        if not isinstance(notes, str):
            errors.append("Notes must be a string.")
        elif len(notes) > 1000:
            errors.append("Notes must not exceed 1000 characters.")

    return errors
