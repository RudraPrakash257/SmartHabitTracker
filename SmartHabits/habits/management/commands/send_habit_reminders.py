"""
Management command: send_habit_reminders

Sends email reminders to all users who have incomplete
habits for today. Designed to be scheduled with cron or
Windows Task Scheduler.

Usage:
    python manage.py send_habit_reminders
    python manage.py send_habit_reminders --date 2026-10-24

Scheduling (cron, daily at 8 PM):
    0 20 * * * cd /path/to/project && python manage.py send_habit_reminders

Scheduling (Windows Task Scheduler):
    Program: python
    Arguments: manage.py send_habit_reminders
    Start in: C:\\path\\to\\SmartHabits
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from habits.email_service import get_incomplete_habits, send_habit_reminder

User = get_user_model()


class Command(BaseCommand):
    help = "Send email reminders for incomplete daily habits."

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            type=str,
            default=None,
            help="Check date in YYYY-MM-DD format. Defaults to today.",
        )

    def handle(self, *args, **options):
        if options["date"]:
            try:
                check_date = date.fromisoformat(options["date"])
            except ValueError:
                self.stderr.write(
                    self.style.ERROR("Invalid date format. Use YYYY-MM-DD.")
                )
                return
        else:
            check_date = date.today()

        self.stdout.write(
            f"Checking incomplete habits for {check_date}..."
        )

        users = User.objects.filter(is_active=True)
        sent_count = 0
        skip_count = 0
        fail_count = 0

        for user in users:
            incomplete = get_incomplete_habits(user, check_date)

            if not incomplete:
                self.stdout.write(
                    f"  {user.username}: all habits complete."
                )
                continue

            success = send_habit_reminder(user, incomplete, check_date)

            if success:
                sent_count += 1
                self.stdout.write(
                    self.style.SUCCESS(
                        f"  {user.username}: reminder sent "
                        f"({len(incomplete)} habit(s))."
                    )
                )
            elif not user.email:
                skip_count += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"  {user.username}: skipped (no email)."
                    )
                )
            else:
                fail_count += 1
                self.stdout.write(
                    self.style.ERROR(
                        f"  {user.username}: send failed."
                    )
                )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Sent: {sent_count}, "
                f"Skipped: {skip_count}, "
                f"Failed: {fail_count}."
            )
        )
