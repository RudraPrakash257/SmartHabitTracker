
import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction

from .models import Habit, HabitLog, NumericHabit


REQUIRED_COLUMNS = {
    "habit_title",
    "date",
    "is_completed",
    "value",
    "notes",
}

MAX_IMPORT_ROWS = 5000
MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB


class CSVImportError(Exception):
    """Raised when the uploaded CSV cannot be processed."""


def parse_bool(value):
    """Convert accepted text values to a Python boolean."""

    normalized = value.strip().lower()

    if normalized == "true":
        return True
    if normalized == "false":
        return False

    raise ValueError("is_completed must be true or false.")


def parse_date(value):
    """Parse a strict YYYY-MM-DD date."""

    try:
        parsed = date.fromisoformat(value.strip())
    except (ValueError, TypeError):
        raise ValueError("Date must use YYYY-MM-DD format.")

    if parsed.isoformat() != value.strip():
        raise ValueError("Date must use YYYY-MM-DD format.")

    return parsed


def parse_numeric_value(value):
    """Parse a finite, non-negative numeric value."""

    if not value.strip():
        raise ValueError("A numeric habit requires a value.")

    try:
        number = Decimal(value.strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Value must be a valid number.")

    if not number.is_finite():
        raise ValueError("Value must be finite.")

    if number < 0:
        raise ValueError("Value cannot be negative.")

    if number > Decimal("99999999.99"):
        raise ValueError("Value exceeds the allowed limit.")

    if number.as_tuple().exponent < -2:
        raise ValueError("Value supports at most two decimal places.")

    return number


def import_habit_csv(uploaded_file, user):
    """
    Import habit logs for one user.

    Valid rows are saved independently. Invalid rows are
    reported with their CSV row numbers.
    """

    if uploaded_file.size > MAX_CSV_BYTES:
        raise CSVImportError("CSV file must not exceed 2 MB.")

    # Decode UTF-8, accepting an optional BOM.
    try:
        text = uploaded_file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CSVImportError("File must use UTF-8 encoding.")

    stream = io.StringIO(text, newline="")
    reader = csv.DictReader(stream)

    if not reader.fieldnames:
        raise CSVImportError("CSV file is empty or has no header.")

    headers = [name.strip() for name in reader.fieldnames]

    if len(headers) != len(set(headers)):
        raise CSVImportError("CSV contains duplicate column names.")

    missing = REQUIRED_COLUMNS - set(headers)
    unexpected = set(headers) - REQUIRED_COLUMNS

    if missing:
        raise CSVImportError(
            f"Missing columns: {', '.join(sorted(missing))}"
        )

    if unexpected:
        raise CSVImportError(
            f"Unexpected columns: {', '.join(sorted(unexpected))}"
        )

    # Normalize header whitespace.
    reader.fieldnames = headers

    imported = 0
    errors = []
    seen_rows = set()
    processed_rows = 0

    for row in reader:
        row_number = reader.line_num

        # Ignore completely blank rows.
        if not row or all(
            not str(value or "").strip()
            for value in row.values()
        ):
            continue

        processed_rows += 1

        if processed_rows > MAX_IMPORT_ROWS:
            raise CSVImportError(
                f"Import exceeds the {MAX_IMPORT_ROWS}-row limit."
            )

        # DictReader uses a None key for extra CSV fields.
        if None in row or any(value is None for value in row.values()):
            errors.append(
                f"Row {row_number}: inconsistent number of columns."
            )
            continue

        try:
            with transaction.atomic():
                title = row["habit_title"].strip()

                if not title:
                    raise ValueError("Habit title is required.")

                habit = Habit.objects.get(
                    user=user,
                    title=title,
                    is_active=True,
                )

                log_date = parse_date(row["date"])
                uploaded_status = parse_bool(row["is_completed"])
                notes = row["notes"].strip()

                # Prevent duplicate habit/date rows within this file.
                row_key = (habit.pk, log_date)

                if row_key in seen_rows:
                    raise ValueError(
                        "Duplicate habit and date in this CSV."
                    )

                numeric_habit = getattr(
                    habit, "numerichabit", None
                )

                if numeric_habit is not None:
                    value = parse_numeric_value(row["value"])
                    completed = value >= numeric_habit.target

                    if uploaded_status != completed:
                        raise ValueError(
                            "is_completed does not match the numeric target."
                        )
                else:
                    if row["value"].strip():
                        raise ValueError(
                            "Yes/no habits must not contain a numeric value."
                        )

                    value = None
                    completed = uploaded_status

                HabitLog.objects.update_or_create(
                    habit=habit,
                    date=log_date,
                    defaults={
                        "is_completed": completed,
                        "value": value,
                        "notes": notes,
                    },
                )

                seen_rows.add(row_key)
                imported += 1

        except Habit.DoesNotExist:
            errors.append(
                f"Row {row_number}: habit not found for this user."
            )
        except Habit.MultipleObjectsReturned:
            errors.append(
                f"Row {row_number}: habit title is ambiguous."
            )
        except ValueError as exc:
            errors.append(f"Row {row_number}: {exc}")
        except Exception:
            # Log the real exception on the server in production.
            # Do not expose database internals to the user.
            errors.append(
                f"Row {row_number}: unexpected processing error."
            )

    return {
        "imported": imported,
        "errors": errors,
        "processed": processed_rows,
    }
