from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.shortcuts import render, redirect
from django.contrib import messages


def register(request):
    """Register a new user account using Django's built-in authentication."""

    if request.user.is_authenticated:
        return redirect("habits:dashboard")

    if request.method == "POST":
        form = UserCreationForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                "Account created successfully. Welcome!",
            )
            return redirect("habits:dashboard")
    else:
        form = UserCreationForm()

    return render(request, "registration/register.html", {"form": form})
