"""
Email reminder service for incomplete daily habits.

Uses django.core.mail.send_mail for sending reminders.
Handles errors gracefully and logs failures.
"""

import logging
from datetime import date

from django.conf import settings
from django.core.mail import send_mail

from .models import Habit, HabitLog, NumericHabit

logger = logging.getLogger(__name__)


def get_incomplete_habits(user, check_date=None):
    """
    Return active habits not yet completed for the given date.

    For numeric habits, a log must exist with value >= target
    to count as completed.
    """

    if check_date is None:
        check_date = date.today()

    active_habits = (
        Habit.objects
        .filter(user=user, is_active=True)
        .select_related("numerichabit")
    )

    incomplete = []

    for habit in active_habits:
        log = HabitLog.objects.filter(
            habit=habit,
            date=check_date,
            is_completed=True,
        ).first()

        if log is None:
            incomplete.append(habit)

    return incomplete


def send_habit_reminder(user, incomplete_habits, check_date=None):
    """
    Send an email reminder listing the user's incomplete habits.

    Returns True if the email was sent, False otherwise.
    Skips users without an email address.
    """

    if check_date is None:
        check_date = date.today()

    if not user.email:
        logger.info(
            "Skipping reminder for user '%s': no email address.",
            user.username,
        )
        return False

    if not incomplete_habits:
        logger.info(
            "No incomplete habits for user '%s' on %s.",
            user.username,
            check_date,
        )
        return False

    # Build the email body.
    habit_list = "\n".join(
        f"  - {habit.title}" for habit in incomplete_habits
    )

    subject = f"Habit Reminder: {len(incomplete_habits)} habit(s) pending for {check_date}"

    message = (
        f"Hi {user.username},\n\n"
        f"You have {len(incomplete_habits)} habit(s) still incomplete "
        f"for {check_date}:\n\n"
        f"{habit_list}\n\n"
        f"Keep your streak going!\n\n"
        f"— Smart Habit Tracker"
    )

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        logger.info(
            "Reminder sent to '%s' (%s) for %d habit(s).",
            user.username,
            user.email,
            len(incomplete_habits),
        )
        return True

    except Exception:
        logger.exception(
            "Failed to send reminder to '%s' (%s).",
            user.username,
            user.email,
        )
        return False
