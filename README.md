# Smart Habit Tracker

A Django web app for building daily habits: log progress, keep streaks and see how consistent you are.

## Features

- **Two kinds of habits:** yes/no ("Meditate") and numeric with a target ("Drink 8 glasses")
- **Streaks** that stay alive until the day is over
- **Dashboard** with today's progress, a weekly chart and recent activity
- **Analytics** by week and month
- **CSV import and export**, with strict checks on each file (up to 5,000 rows and 2 MB)
- **Email reminders** for habits not finished today
- **Accounts:** each person sees only their own habits

## Run it

You need Python 3.12 or newer.

```bash
git clone https://github.com/RudraPrakash257/SmartHabitTracker.git
cd SmartHabitTracker
pip install -r requirements.txt
cd SmartHabits
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000 and register an account.

## Tests

```bash
python manage.py test
```

## Email reminders

```bash
python manage.py send_habit_reminders
```

By default the emails are printed in the terminal. To send real ones, set `DJANGO_EMAIL_BACKEND`, `DJANGO_EMAIL_HOST` and the other `DJANGO_EMAIL_*` variables in `settings.py`. Run the command daily with cron or Windows Task Scheduler.

## How it is built

| Part | Where |
|---|---|
| Habits and daily logs | `habits/models.py` |
| Streaks and completion rates | `habits/utils.py` |
| CSV import | `habits/csv_service.py` |
| Reminders | `habits/email_service.py` |
| Sign-up | `accounts/` |

The database allows only one log per habit per day, so repeated clicks or imports cannot count a day twice.

## Known limits

This is set up for local use. Before putting it online, set `DJANGO_SECRET_KEY`, turn off `DEBUG`, set `ALLOWED_HOSTS` and move from SQLite to a server database.
