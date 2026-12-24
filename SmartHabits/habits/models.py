
from django.conf import settings
from django.db import models


class Habit(models.Model):
    """Base model containing fields common to every habit."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="habits",
    )
    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class YesNoHabit(Habit):
    """Habit completed with a simple yes/no answer."""

    pass


class NumericHabit(Habit):
    """Habit measured using a numeric target."""

    target = models.PositiveIntegerField()
    unit = models.CharField(max_length=30, default="units")


class HabitLog(models.Model):
    """Records a user's progress for a habit on a specific date."""

    habit = models.ForeignKey(
        Habit,
        on_delete=models.CASCADE,
        related_name="logs",
    )
    date = models.DateField()
    is_completed = models.BooleanField(default=False)
    value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["habit", "date"],
                name="unique_habit_log_per_day",
            )
        ]
        indexes = [
            models.Index(fields=["habit", "date"]),
        ]

    def __str__(self):
        return f"{self.habit.title} - {self.date}"
