"""
Comprehensive test suite for the habits application.

Covers authentication, habit creation, logging, streaks,
CSV import/export, analytics, and email reminders.
"""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from .models import Habit, YesNoHabit, NumericHabit, HabitLog
from .utils import (
    calculate_current_streak,
    record_habit_log,
    get_week_range,
    get_month_range,
    get_completion_rate,
    count_streak,
)
from .email_service import get_incomplete_habits, send_habit_reminder
from .csv_service import import_habit_csv, CSVImportError


class AuthenticationTests(TestCase):
    """Test user authentication and authorization."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )

    def test_login_page_renders(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_login_success(self):
        response = self.client.post(reverse("login"), {
            "username": "testuser",
            "password": "testpass123",
        })
        self.assertEqual(response.status_code, 302)

    def test_login_failure(self):
        response = self.client.post(reverse("login"), {
            "username": "testuser",
            "password": "wrongpass",
        })
        self.assertEqual(response.status_code, 200)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("habits:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_registration(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "newuser",
            "password1": "StrongPass!123",
            "password2": "StrongPass!123",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newuser").exists())


class HabitCreationTests(TestCase):
    """Test habit creation for both types."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.client.login(username="testuser", password="testpass123")

    def test_create_yesno_habit(self):
        response = self.client.post(
            reverse("habits:create_habit") + "?type=yesno",
            {
                "title": "Morning Exercise",
                "description": "30 min workout",
                "is_active": True,
                "habit_type": "yesno",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            YesNoHabit.objects.filter(
                user=self.user, title="Morning Exercise"
            ).exists()
        )

    def test_create_numeric_habit(self):
        response = self.client.post(
            reverse("habits:create_habit") + "?type=numeric",
            {
                "title": "Read Pages",
                "description": "Read daily",
                "is_active": True,
                "target": 30,
                "unit": "pages",
                "habit_type": "numeric",
            },
        )
        self.assertEqual(response.status_code, 302)
        habit = NumericHabit.objects.get(
            user=self.user, title="Read Pages"
        )
        self.assertEqual(habit.target, 30)
        self.assertEqual(habit.unit, "pages")

    def test_create_habit_invalid(self):
        response = self.client.post(
            reverse("habits:create_habit") + "?type=yesno",
            {
                "title": "",  # Required field is empty.
                "habit_type": "yesno",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Habit.objects.filter(user=self.user).exists()
        )


class YesNoLoggingTests(TestCase):
    """Test logging for yes/no habits."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.client.login(username="testuser", password="testpass123")
        self.habit = YesNoHabit.objects.create(
            user=self.user, title="Meditate"
        )

    def test_log_yesno_completed(self):
        today = timezone.localdate()
        log = record_habit_log(
            habit=self.habit,
            log_date=today,
            completed=True,
            notes="Great session",
        )
        self.assertTrue(log.is_completed)
        self.assertIsNone(log.value)

    def test_log_yesno_not_completed(self):
        today = timezone.localdate()
        log = record_habit_log(
            habit=self.habit,
            log_date=today,
            completed=False,
        )
        self.assertFalse(log.is_completed)

    def test_log_yesno_missing_completion(self):
        """A yes/no habit requires a completion status."""
        with self.assertRaises(ValueError):
            record_habit_log(
                habit=self.habit,
                log_date=timezone.localdate(),
                completed=None,
            )


class NumericLoggingTests(TestCase):
    """Test logging for numeric habits."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.habit = NumericHabit.objects.create(
            user=self.user,
            title="Read Pages",
            target=30,
            unit="pages",
        )

    def test_numeric_target_met(self):
        log = record_habit_log(
            habit=self.habit,
            log_date=timezone.localdate(),
            value=35,
        )
        self.assertTrue(log.is_completed)

    def test_numeric_target_not_met(self):
        log = record_habit_log(
            habit=self.habit,
            log_date=timezone.localdate(),
            value=15,
        )
        self.assertFalse(log.is_completed)

    def test_numeric_exact_target(self):
        log = record_habit_log(
            habit=self.habit,
            log_date=timezone.localdate(),
            value=30,
        )
        self.assertTrue(log.is_completed)

    def test_numeric_missing_value(self):
        with self.assertRaises(ValueError):
            record_habit_log(
                habit=self.habit,
                log_date=timezone.localdate(),
                value=None,
            )

    def test_numeric_negative_value(self):
        with self.assertRaises(ValueError):
            record_habit_log(
                habit=self.habit,
                log_date=timezone.localdate(),
                value=-5,
            )

    def test_numeric_invalid_value(self):
        with self.assertRaises(ValueError):
            record_habit_log(
                habit=self.habit,
                log_date=timezone.localdate(),
                value="abc",
            )

    def test_numeric_excessive_value(self):
        with self.assertRaises(ValueError):
            record_habit_log(
                habit=self.habit,
                log_date=timezone.localdate(),
                value=Decimal("999999999"),
            )


class DuplicateLogTests(TestCase):
    """Test that duplicate daily logs are handled correctly."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.habit = YesNoHabit.objects.create(
            user=self.user, title="Test Habit"
        )

    def test_update_existing_log(self):
        """Logging the same habit and date twice should update, not duplicate."""
        today = timezone.localdate()
        record_habit_log(
            habit=self.habit, log_date=today, completed=False,
        )
        record_habit_log(
            habit=self.habit, log_date=today, completed=True,
        )
        count = HabitLog.objects.filter(
            habit=self.habit, date=today,
        ).count()
        self.assertEqual(count, 1)

        log = HabitLog.objects.get(habit=self.habit, date=today)
        self.assertTrue(log.is_completed)


class StreakCalculationTests(TestCase):
    """Test recursive streak calculations."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.habit = YesNoHabit.objects.create(
            user=self.user, title="Test Habit"
        )

    def test_streak_three_days(self):
        today = date(2026, 10, 24)
        for i in range(3):
            HabitLog.objects.create(
                habit=self.habit,
                date=today - timedelta(days=i),
                is_completed=True,
            )
        streak = calculate_current_streak(self.habit, as_of=today)
        self.assertEqual(streak, 3)

    def test_streak_with_gap(self):
        """A gap breaks the streak."""
        today = date(2026, 10, 24)
        HabitLog.objects.create(
            habit=self.habit, date=today, is_completed=True,
        )
        # Skip yesterday.
        HabitLog.objects.create(
            habit=self.habit,
            date=today - timedelta(days=2),
            is_completed=True,
        )
        streak = calculate_current_streak(self.habit, as_of=today)
        self.assertEqual(streak, 1)

    def test_streak_today_not_completed(self):
        """If today is not completed, streak starts from yesterday."""
        today = date(2026, 10, 24)
        HabitLog.objects.create(
            habit=self.habit,
            date=today - timedelta(days=1),
            is_completed=True,
        )
        HabitLog.objects.create(
            habit=self.habit,
            date=today - timedelta(days=2),
            is_completed=True,
        )
        streak = calculate_current_streak(self.habit, as_of=today)
        self.assertEqual(streak, 2)

    def test_streak_no_logs(self):
        streak = calculate_current_streak(
            self.habit, as_of=date(2026, 10, 24)
        )
        self.assertEqual(streak, 0)

    def test_streak_is_zero_without_dates(self):
        result = count_streak(set(), date(2026, 10, 24))
        self.assertEqual(result, 0)

    def test_streak_counts_consecutive_days(self):
        dates = {
            date(2026, 10, 22),
            date(2026, 10, 23),
            date(2026, 10, 24),
        }
        result = count_streak(dates, date(2026, 10, 24))
        self.assertEqual(result, 3)

    def test_streak_longer_than_the_recursion_limit(self):
        today = date(2026, 10, 24)
        dates = {today - timedelta(days=i) for i in range(1500)}
        self.assertEqual(count_streak(dates, today), 1500)


class DateUtilityTests(TestCase):
    """Test weekly and monthly date range utilities."""

    def test_week_range_monday(self):
        # 2026-10-19 is a Monday.
        start, end = get_week_range(date(2026, 10, 19))
        self.assertEqual(start.weekday(), 0)  # Monday
        self.assertEqual(end.weekday(), 6)    # Sunday
        self.assertEqual(start, date(2026, 10, 19))
        self.assertEqual(end, date(2026, 10, 25))

    def test_week_range_wednesday(self):
        start, end = get_week_range(date(2026, 10, 21))
        self.assertEqual(start, date(2026, 10, 19))
        self.assertEqual(end, date(2026, 10, 25))

    def test_month_range(self):
        start, end = get_month_range(2026, 2)
        self.assertEqual(start, date(2026, 2, 1))
        self.assertEqual(end, date(2026, 2, 28))

    def test_month_range_leap_year(self):
        start, end = get_month_range(2024, 2)
        self.assertEqual(end, date(2024, 2, 29))


class CompletionRateTests(TestCase):
    """Test completion rate calculations."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.habit = YesNoHabit.objects.create(
            user=self.user, title="Test Habit"
        )

    def test_completion_rate_full(self):
        start = date(2026, 10, 20)
        end = date(2026, 10, 22)
        for i in range(3):
            HabitLog.objects.create(
                habit=self.habit,
                date=start + timedelta(days=i),
                is_completed=True,
            )
        rate = get_completion_rate(self.habit, start, end)
        self.assertEqual(rate, 100.0)

    def test_completion_rate_partial(self):
        start = date(2026, 10, 20)
        end = date(2026, 10, 21)
        HabitLog.objects.create(
            habit=self.habit, date=start, is_completed=True,
        )
        rate = get_completion_rate(self.habit, start, end)
        self.assertEqual(rate, 50.0)

    def test_completion_rate_invalid_range(self):
        with self.assertRaises(ValueError):
            get_completion_rate(
                self.habit,
                date(2026, 10, 22),
                date(2026, 10, 20),
            )


class CSVImportTests(TestCase):
    """Test CSV import success and failure cases."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.yesno = YesNoHabit.objects.create(
            user=self.user, title="Exercise"
        )
        self.numeric = NumericHabit.objects.create(
            user=self.user, title="Read", target=30, unit="pages"
        )

    def _make_csv(self, content):
        """Create an in-memory CSV file."""
        data = content.encode("utf-8")
        f = BytesIO(data)
        f.name = "test.csv"
        f.size = len(data)
        return f

    def test_import_yesno_success(self):
        csv_file = self._make_csv(
            "habit_title,date,is_completed,value,notes\n"
            "Exercise,2026-10-20,true,,Great workout\n"
        )
        report = import_habit_csv(csv_file, self.user)
        self.assertEqual(report["imported"], 1)
        self.assertEqual(report["errors"], [])

    def test_import_numeric_success(self):
        csv_file = self._make_csv(
            "habit_title,date,is_completed,value,notes\n"
            "Read,2026-10-20,true,35,Finished chapter\n"
        )
        report = import_habit_csv(csv_file, self.user)
        self.assertEqual(report["imported"], 1)

    def test_import_missing_columns(self):
        csv_file = self._make_csv("habit_title,date\n")
        with self.assertRaises(CSVImportError):
            import_habit_csv(csv_file, self.user)

    def test_import_invalid_date(self):
        csv_file = self._make_csv(
            "habit_title,date,is_completed,value,notes\n"
            "Exercise,not-a-date,true,,\n"
        )
        report = import_habit_csv(csv_file, self.user)
        self.assertEqual(report["imported"], 0)
        self.assertEqual(len(report["errors"]), 1)

    def test_import_habit_not_found(self):
        csv_file = self._make_csv(
            "habit_title,date,is_completed,value,notes\n"
            "Nonexistent,2026-10-20,true,,\n"
        )
        report = import_habit_csv(csv_file, self.user)
        self.assertEqual(report["imported"], 0)
        self.assertTrue(len(report["errors"]) > 0)

    def test_import_numeric_mismatch(self):
        """Completion status must match the numeric target calculation."""
        csv_file = self._make_csv(
            "habit_title,date,is_completed,value,notes\n"
            "Read,2026-10-20,true,10,\n"
        )
        report = import_habit_csv(csv_file, self.user)
        self.assertEqual(report["imported"], 0)

    def test_import_yesno_with_value(self):
        """Yes/no habits must not have a numeric value."""
        csv_file = self._make_csv(
            "habit_title,date,is_completed,value,notes\n"
            "Exercise,2026-10-20,true,100,\n"
        )
        report = import_habit_csv(csv_file, self.user)
        self.assertEqual(report["imported"], 0)


class CSVExportTests(TestCase):
    """Test CSV export ownership isolation."""

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user1", password="pass123"
        )
        self.user2 = User.objects.create_user(
            username="user2", password="pass123"
        )
        self.habit1 = YesNoHabit.objects.create(
            user=self.user1, title="User1 Habit"
        )
        self.habit2 = YesNoHabit.objects.create(
            user=self.user2, title="User2 Habit"
        )
        HabitLog.objects.create(
            habit=self.habit1, date=date(2026, 10, 20),
            is_completed=True,
        )
        HabitLog.objects.create(
            habit=self.habit2, date=date(2026, 10, 20),
            is_completed=True,
        )

    def test_export_only_own_logs(self):
        client = Client()
        client.login(username="user1", password="pass123")
        response = client.get(reverse("habits:export_csv"))
        content = b"".join(response.streaming_content).decode("utf-8-sig")
        self.assertIn("User1 Habit", content)
        self.assertNotIn("User2 Habit", content)


class UserIsolationTests(TestCase):
    """Test that users cannot access other users' habits."""

    def setUp(self):
        self.user1 = User.objects.create_user(
            username="user1", password="pass123"
        )
        self.user2 = User.objects.create_user(
            username="user2", password="pass123"
        )
        self.habit = YesNoHabit.objects.create(
            user=self.user2, title="Private Habit"
        )
        self.client = Client()
        self.client.login(username="user1", password="pass123")

    def test_cannot_log_other_users_habit(self):
        response = self.client.get(
            reverse("habits:log_habit", args=[self.habit.id])
        )
        self.assertEqual(response.status_code, 404)


class DashboardTests(TestCase):
    """Test dashboard view responses."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.client.login(username="testuser", password="testpass123")

    def test_dashboard_renders(self):
        response = self.client.get(reverse("habits:dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_dashboard_with_habits(self):
        YesNoHabit.objects.create(
            user=self.user, title="Test Habit"
        )
        response = self.client.get(reverse("habits:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Habit")


class EmailReminderTests(TestCase):
    """Test email reminder eligibility and sending."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            password="testpass123",
            email="test@example.com",
        )
        self.habit = YesNoHabit.objects.create(
            user=self.user, title="Meditate"
        )

    def test_incomplete_habits_found(self):
        today = timezone.localdate()
        incomplete = get_incomplete_habits(self.user, today)
        self.assertEqual(len(incomplete), 1)
        self.assertEqual(incomplete[0].title, "Meditate")

    def test_complete_habits_excluded(self):
        today = timezone.localdate()
        HabitLog.objects.create(
            habit=self.habit, date=today, is_completed=True,
        )
        incomplete = get_incomplete_habits(self.user, today)
        self.assertEqual(len(incomplete), 0)

    def test_send_reminder_success(self):
        incomplete = [self.habit]
        result = send_habit_reminder(
            self.user, incomplete, timezone.localdate()
        )
        self.assertTrue(result)

    def test_send_reminder_no_email(self):
        self.user.email = ""
        self.user.save()
        result = send_habit_reminder(
            self.user, [self.habit], timezone.localdate()
        )
        self.assertFalse(result)

    def test_send_reminder_no_incomplete(self):
        result = send_habit_reminder(
            self.user, [], timezone.localdate()
        )
        self.assertFalse(result)


class AnalyticsExportTests(TestCase):
    """Test analytics export with date validation."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.client.login(username="testuser", password="testpass123")

    def test_valid_date_range(self):
        YesNoHabit.objects.create(
            user=self.user, title="Test", is_active=True,
        )
        response = self.client.get(
            reverse("habits:export_analytics"),
            {"start": "2026-10-01", "end": "2026-10-24"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"], "text/csv; charset=utf-8"
        )

    def test_invalid_date_range(self):
        response = self.client.get(
            reverse("habits:export_analytics"),
            {"start": "2026-10-24", "end": "2026-10-01"},
        )
        self.assertEqual(response.status_code, 400)

    def test_missing_dates(self):
        response = self.client.get(
            reverse("habits:export_analytics"),
        )
        self.assertEqual(response.status_code, 400)

    def test_excessive_range(self):
        response = self.client.get(
            reverse("habits:export_analytics"),
            {"start": "2020-01-01", "end": "2026-10-24"},
        )
        self.assertEqual(response.status_code, 400)
