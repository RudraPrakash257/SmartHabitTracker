from django.utils import timezone
from calendar import monthrange
from datetime import timedelta,date
from .models import HabitLog


# ----------------------------------------
# 1. DATE UTILITIES
# ----------------------------------------

def get_week_range(reference_date=None):
    """Return Monday and Sunday for the reference date."""

    if reference_date is None:
        reference_date = timezone.localdate()

    start_date = reference_date - timedelta(
        days=reference_date.weekday()
    )
    end_date = start_date + timedelta(days=6)

    return start_date, end_date


def get_month_range(year, month):
    """Return the first and last date of a month."""

    start_date = date(year, month, 1)
    last_day = monthrange(year, month)[1]
    end_date = date(year, month, last_day)

    return start_date, end_date


# ----------------------------------------
# 2. RECURSIVE STREAK ALGORITHM
# ----------------------------------------

def recursive_streak(completed_dates, current_date):
    """
    Count consecutive completed dates backwards.

    completed_dates: set of completed date objects
    current_date: date from which counting begins
    """

    # Base case: this date was not completed.
    if current_date not in completed_dates:
        return 0

    # Recursive case: count this date plus earlier days.
    previous_date = current_date - timedelta(days=1)

    return 1 + recursive_streak(
        completed_dates,
        previous_date,
    )


def calculate_current_streak(habit, as_of=None):
    """
    Calculate the current streak for a habit.

    If today's habit is not completed yet, check from
    yesterday so the streak is not prematurely reset.
    """

    if as_of is None:
        as_of = timezone.localdate()

    completed_dates = set(
        HabitLog.objects.filter(
            habit=habit,
            is_completed=True,
            date__lte=as_of,
        ).values_list("date", flat=True)
    )

    # If today's completion is absent, start yesterday.
    start_date = as_of

    if start_date not in completed_dates:
        start_date -= timedelta(days=1)

    return recursive_streak(completed_dates, start_date)


# ----------------------------------------
# 3. COMPLETION ANALYTICS
# ----------------------------------------

def get_completion_rate(habit, start_date, end_date):
    """Return the percentage of days completed in a range."""

    total_days = (end_date - start_date).days + 1

    if total_days <= 0:
        raise ValueError("End date must not precede start date.")

    completed_days = HabitLog.objects.filter(
        habit=habit,
        date__range=(start_date, end_date),
        is_completed=True,
    ).count()

    return round(completed_days / total_days * 100, 2)


from decimal import Decimal, InvalidOperation
from django.db import transaction
from .models import NumericHabit


@transaction.atomic
def record_habit_log(
    habit,
    log_date,
    completed=None,
    value=None,
    notes="",
):
    """Create or update a daily log for a habit."""

    # Detect a numeric habit, including when accessed
    # through its parent Habit instance.
    if isinstance(habit, NumericHabit):
        numeric_habit = habit
    else:
        numeric_habit = getattr(habit, "numerichabit", None)

    if numeric_habit is not None:
        if value is None or value == "":
            raise ValueError(
                "A numeric value is required for this habit."
            )

        try:
            numeric_value = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError("Enter a valid numeric value.")

        if not numeric_value.is_finite():
            raise ValueError("The value must be finite.")

        if numeric_value < 0:
            raise ValueError("The value cannot be negative.")

        if numeric_value > Decimal("99999999.99"):
            raise ValueError("The value exceeds the allowed limit.")

        is_completed = numeric_value >= numeric_habit.target

    else:
        if completed is None:
            raise ValueError(
                "A completion status is required for a yes/no habit."
            )

        is_completed = completed
        numeric_value = None

    log, created = HabitLog.objects.update_or_create(
        habit=habit,
        date=log_date,
        defaults={
            "is_completed": is_completed,
            "value": numeric_value,
            "notes": notes,
        },
    )

    return log
