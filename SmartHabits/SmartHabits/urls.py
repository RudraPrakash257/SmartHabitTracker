
from django.contrib import admin
from django.urls import include, path
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect

urlpatterns = [
    # Root URL redirects to the dashboard.
    path("", lambda request: redirect("habits:dashboard")),

    path("admin/", admin.site.urls),

    path(
        "accounts/login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html"
        ),
        name="login",
    ),
    path(
        "accounts/logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path(
        "accounts/register/",
        include(("accounts.urls", "accounts")),
    ),

    path("habits/", include("habits.urls")),
]
