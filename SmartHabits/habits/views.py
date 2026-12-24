"""
Views for the habits application.

Handles the dashboard, habit creation, daily logging,
CSV import/export, and analytics display.
"""

import csv
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import StreamingHttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .models import Habit, HabitLog, NumericHabit
from .forms import (
    HabitCSVUploadForm,
    YesNoHabitForm,
    NumericHabitForm,
    HabitLogForm,
)
from .csv_service import CSVImportError, import_habit_csv
from .utils import (
    calculate_current_streak,
    record_habit_log,
    get_week_range,
    get_month_range,
    get_completion_rate,
)


# ─── Dashboard ──────────────────────────────────────────────

@login_required
def dashboard(request):
    """Display the current user's active habits, streaks, and stats."""

    today = timezone.localdate()

    habits = (
        Habit.objects
        .filter(user=request.user, is_active=True)
        .select_related("numerichabit", "yesnohabit")
        .order_by("title")
    )

    habit_data = []

    for habit in habits:
        today_log = HabitLog.objects.filter(
            habit=habit,
            date=today,
        ).first()

        streak = calculate_current_streak(habit, as_of=today)

        habit_data.append({
            "habit": habit,
            "today_log": today_log,
            "streak": streak,
            "is_numeric": hasattr(habit, "numerichabit"),
        })

    total = len(habit_data)
    completed = sum(
        1 for item in habit_data
        if item["today_log"] and item["today_log"].is_completed
    )

    completion_rate = round(
        completed / total * 100
    ) if total else 0

    # Weekly completion data for the chart (Mon–Sun).
    week_start, week_end = get_week_range(today)
    weekly_data = []

    for i in range(7):
        day = week_start + timedelta(days=i)
        day_total = total
        day_completed = HabitLog.objects.filter(
            habit__user=request.user,
            habit__is_active=True,
            date=day,
            is_completed=True,
        ).count()
        weekly_data.append({
            "day": day.strftime("%a"),
            "date": day.isoformat(),
            "completed": day_completed,
            "total": day_total,
            "rate": round(day_completed / day_total * 100) if day_total else 0,
        })

    # Recent activity: last 5 logs.
    recent_logs = (
        HabitLog.objects
        .filter(habit__user=request.user)
        .select_related("habit")
        .order_by("-date", "-id")[:5]
    )

    return render(
        request,
        "habits/dashboard.html",
        {
            "habit_data": habit_data,
            "total": total,
            "completed": completed,
            "completion_rate": completion_rate,
            "today": today,
            "weekly_data": weekly_data,
            "recent_logs": recent_logs,
        },
    )


# ─── Habit Creation ─────────────────────────────────────────

@login_required
def create_habit(request):
    """Create a yes/no or numeric habit."""

    habit_type = request.GET.get(
        "type",
        request.POST.get("habit_type", "yesno"),
    )

    if habit_type not in ("yesno", "numeric"):
        habit_type = "yesno"

    form_class = (
        NumericHabitForm
        if habit_type == "numeric"
        else YesNoHabitForm
    )

    if request.method == "POST":
        form = form_class(
            request.POST,
            user=request.user,
        )

        if form.is_valid():
            form.save()
            messages.success(request, "Habit created successfully.")
            return redirect("habits:dashboard")
    else:
        form = form_class(user=request.user)

    return render(
        request,
        "habits/create_habit.html",
        {
            "form": form,
            "habit_type": habit_type,
        },
    )


# ─── Habit Logging ──────────────────────────────────────────

@login_required
def log_habit(request, habit_id):
    """Record daily progress for a specific habit."""

    habit = get_object_or_404(
        Habit,
        pk=habit_id,
        user=request.user,
        is_active=True,
    )

    # Check whether the NumericHabit child exists.
    numeric_habit = getattr(habit, "numerichabit", None)
    is_numeric = numeric_habit is not None

    if request.method == "POST":
        form = HabitLogForm(request.POST)

        if form.is_valid():
            data = form.cleaned_data

            try:
                record_habit_log(
                    habit=habit,
                    log_date=data["date"],
                    completed=data["is_completed"],
                    value=data["value"] if is_numeric else None,
                    notes=data["notes"],
                )
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, "Habit log saved.")
                return redirect("habits:dashboard")
    else:
        form = HabitLogForm(
            initial={"date": timezone.localdate()}
        )

    return render(
        request,
        "habits/log_habit.html",
        {
            "form": form,
            "habit": habit,
            "is_numeric": is_numeric,
        },
    )


# ─── CSV Import ─────────────────────────────────────────────

@login_required
def import_habit_logs(request):
    """Upload and import historical habit logs."""

    if request.method == "POST":
        form = HabitCSVUploadForm(
            request.POST,
            request.FILES,
        )

        if form.is_valid():
            try:
                report = import_habit_csv(
                    form.cleaned_data["csv_file"],
                    request.user,
                )

                messages.success(
                    request,
                    f"Imported {report['imported']} log(s). "
                    f"Processed {report['processed']} row(s).",
                )

                # Display only a limited number of errors on the page.
                for error in report["errors"][:20]:
                    messages.warning(request, error)

                if len(report["errors"]) > 20:
                    messages.warning(
                        request,
                        f"{len(report['errors']) - 20} "
                        "additional errors were omitted from the page.",
                    )

            except CSVImportError as exc:
                messages.error(request, str(exc))

    else:
        form = HabitCSVUploadForm()

    return render(
        request,
        "habits/import_csv.html",
        {"form": form},
    )


# ─── CSV Export ──────────────────────────────────────────────

class Echo:
    """Provide a write() method for streaming CSV output."""

    def write(self, value):
        return value


@login_required
def export_habit_logs(request):
    """Stream the logged-in user's habit logs as CSV."""

    rows = (
        HabitLog.objects
        .filter(habit__user=request.user)
        .select_related("habit")
        .order_by("date", "habit__title")
        .values_list(
            "habit__title",
            "date",
            "is_completed",
            "value",
            "notes",
        )
        .iterator(chunk_size=1000)
    )

    pseudo_buffer = Echo()
    writer = csv.writer(pseudo_buffer)

    def generate_rows():
        # UTF-8 BOM improves compatibility with spreadsheet software.
        yield "\ufeff"
        yield writer.writerow([
            "habit_title",
            "date",
            "is_completed",
            "value",
            "notes",
        ])

        for title, log_date, completed, value, notes in rows:
            yield writer.writerow([
                title,
                log_date.isoformat(),
                str(completed).lower(),
                "" if value is None else value,
                notes,
            ])

    response = StreamingHttpResponse(
        generate_rows(),
        content_type="text/csv; charset=utf-8",
    )

    response["Content-Disposition"] = (
        'attachment; filename="habit_logs.csv"'
    )

    return response


@login_required
def download_sample_csv(request):
    """Download a sample CSV template with example data."""

    pseudo_buffer = Echo()
    writer = csv.writer(pseudo_buffer)

    def generate():
        yield "\ufeff"
        yield writer.writerow([
            "habit_title", "date", "is_completed", "value", "notes",
        ])
        yield writer.writerow([
            "Morning Exercise", "2026-10-20", "true", "", "Went for a run",
        ])
        yield writer.writerow([
            "Read 30 Pages", "2026-10-20", "true", "35", "Finished chapter 4",
        ])
        yield writer.writerow([
            "Morning Exercise", "2026-10-21", "false", "", "",
        ])

    response = StreamingHttpResponse(
        generate(),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = (
        'attachment; filename="sample_habit_logs.csv"'
    )
    return response


# ─── Analytics Export ────────────────────────────────────────

@login_required
def export_habit_analytics(request):
    """Download completion statistics for a date range."""

    try:
        start_date = date.fromisoformat(
            request.GET.get("start", "")
        )
        end_date = date.fromisoformat(
            request.GET.get("end", "")
        )

        if (
            start_date.isoformat() != request.GET.get("start")
            or end_date.isoformat() != request.GET.get("end")
        ):
            raise ValueError

        if end_date < start_date:
            raise ValueError

        if (end_date - start_date).days > 366:
            raise ValueError

    except (ValueError, TypeError):
        return render(
            request,
            "habits/analytics_error.html",
            {
                "error": (
                    "Provide valid YYYY-MM-DD dates. "
                    "The end date must not precede the start "
                    "date, and the range cannot exceed 367 days."
                )
            },
            status=400,
        )

    habits = Habit.objects.filter(
        user=request.user,
        is_active=True,
    ).order_by("title")

    pseudo_buffer = Echo()
    writer = csv.writer(pseudo_buffer)

    def generate_rows():
        yield "\ufeff"
        yield writer.writerow([
            "habit_title",
            "start_date",
            "end_date",
            "completed_days",
            "total_days",
            "completion_rate_percent",
        ])

        total_days = (end_date - start_date).days + 1

        for habit in habits.iterator():
            completed_days = HabitLog.objects.filter(
                habit=habit,
                date__range=(start_date, end_date),
                is_completed=True,
            ).count()

            rate = round(
                completed_days / total_days * 100, 2
            )

            yield writer.writerow([
                habit.title,
                start_date.isoformat(),
                end_date.isoformat(),
                completed_days,
                total_days,
                rate,
            ])

    response = StreamingHttpResponse(
        generate_rows(),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = (
        'attachment; filename="habit_analytics.csv"'
    )

    return response


# ─── Analytics Page ──────────────────────────────────────────

@login_required
def analytics(request):
    """Display analytics with charts and statistics."""

    today = timezone.localdate()

    habits = (
        Habit.objects
        .filter(user=request.user, is_active=True)
        .select_related("numerichabit", "yesnohabit")
        .order_by("title")
    )

    # Per-habit analytics.
    habit_analytics = []
    for habit in habits:
        streak = calculate_current_streak(habit, as_of=today)

        # Weekly completion rate.
        week_start, week_end = get_week_range(today)
        week_completed = HabitLog.objects.filter(
            habit=habit,
            date__range=(week_start, week_end),
            is_completed=True,
        ).count()
        week_total = (week_end - week_start).days + 1
        week_rate = round(week_completed / week_total * 100) if week_total else 0

        # Monthly completion rate.
        month_start, month_end = get_month_range(today.year, today.month)
        month_completed = HabitLog.objects.filter(
            habit=habit,
            date__range=(month_start, month_end),
            is_completed=True,
        ).count()
        month_total = (month_end - month_start).days + 1
        month_rate = round(month_completed / month_total * 100) if month_total else 0

        # Longest streak (brute-force from all completed dates).
        all_dates = sorted(
            HabitLog.objects.filter(
                habit=habit, is_completed=True,
            ).values_list("date", flat=True)
        )
        longest = 0
        current = 0
        prev = None
        for d in all_dates:
            if prev and (d - prev).days == 1:
                current += 1
            else:
                current = 1
            longest = max(longest, current)
            prev = d

        habit_analytics.append({
            "habit": habit,
            "streak": streak,
            "longest_streak": longest,
            "week_rate": week_rate,
            "month_rate": month_rate,
            "is_numeric": hasattr(habit, "numerichabit"),
        })

    # Daily completion trend (last 30 days).
    total_habits = habits.count()
    trend_data = []
    for i in range(29, -1, -1):
        day = today - timedelta(days=i)
        day_completed = HabitLog.objects.filter(
            habit__user=request.user,
            habit__is_active=True,
            date=day,
            is_completed=True,
        ).count()
        trend_data.append({
            "date": day.strftime("%b %d"),
            "rate": round(day_completed / total_habits * 100) if total_habits else 0,
        })

    # Overall stats.
    overall_week_start, overall_week_end = get_week_range(today)
    overall_month_start, overall_month_end = get_month_range(today.year, today.month)

    week_logs = HabitLog.objects.filter(
        habit__user=request.user,
        habit__is_active=True,
        date__range=(overall_week_start, overall_week_end),
        is_completed=True,
    ).count()

    week_possible = total_habits * 7
    overall_week_rate = round(week_logs / week_possible * 100) if week_possible else 0

    month_days = (overall_month_end - overall_month_start).days + 1
    month_logs = HabitLog.objects.filter(
        habit__user=request.user,
        habit__is_active=True,
        date__range=(overall_month_start, overall_month_end),
        is_completed=True,
    ).count()

    month_possible = total_habits * month_days
    overall_month_rate = round(month_logs / month_possible * 100) if month_possible else 0

    return render(
        request,
        "habits/analytics.html",
        {
            "habit_analytics": habit_analytics,
            "trend_data": trend_data,
            "overall_week_rate": overall_week_rate,
            "overall_month_rate": overall_month_rate,
            "today": today,
            "total_habits": total_habits,
        },
    )
