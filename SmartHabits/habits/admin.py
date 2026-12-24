
from django.contrib import admin

from .models import Habit, YesNoHabit, NumericHabit, HabitLog


class HabitLogInline(admin.TabularInline):
    model = HabitLog
    extra = 0
    fields = ("date", "is_completed", "value", "notes")
    ordering = ("-date",)


class HabitAdminBase(admin.ModelAdmin):
    """Base admin configuration shared by habit types."""

    list_display = (
        "title",
        "user",
        "is_active",
        "created_at",
    )
    list_filter = ("is_active", "created_at")
    search_fields = ("title", "user__username")
    ordering = ("title",)
    date_hierarchy = "created_at"
    list_per_page = 25
    inlines = [HabitLogInline]


@admin.register(YesNoHabit)
class YesNoHabitAdmin(HabitAdminBase):
    pass


@admin.register(NumericHabit)
class NumericHabitAdmin(HabitAdminBase):
    list_display = (
        "title",
        "user",
        "target",
        "unit",
        "is_active",
        "created_at",
    )
    list_filter = ("is_active", "unit", "created_at")


@admin.register(HabitLog)
class HabitLogAdmin(admin.ModelAdmin):
    list_display = (
        "habit",
        "date",
        "is_completed",
        "value",
    )
    list_filter = ("is_completed", "date")
    search_fields = ("habit__title", "habit__user__username")
    date_hierarchy = "date"
    list_per_page = 50
    raw_id_fields = ("habit",)