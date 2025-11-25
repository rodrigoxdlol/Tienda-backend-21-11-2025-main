# accounts/urls.py
from django.urls import path
from .views import (
    Register,
    Login,
    Logout,
    Me,
    ChangePasswordView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
)

urlpatterns = [
    # Auth básica
    path("register/", Register.as_view(), name="api-register"),
    path("login/",    Login.as_view(),    name="api-login"),
    path("logout/",   Logout.as_view(),   name="api-logout"),
    path("me/",       Me.as_view(),       name="api-me"),

    # Cambiar contraseña (con sesión iniciada)
    path(
        "change-password/",
        ChangePasswordView.as_view(),
        name="api-change-password",
    ),

    # Recuperar contraseña por email
    path(
        "password-reset/",
        PasswordResetRequestView.as_view(),
        name="api-password-reset",
    ),
    path(
        "password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="api-password-reset-confirm",
    ),
]
