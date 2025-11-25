# core/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from accounts.views import Csrf, Ping
from shop.views_public import checkout  # checkout público

urlpatterns = [
    path("admin/", admin.site.urls),

    # ---- Utilidades generales ----
    path("api/ping/",  Ping.as_view(),  name="api-ping"),
    path("api/csrf/",  Csrf.as_view(),  name="api-csrf"),

    # ---- BLOQUE AUTH (login, register, me, change-password, reset, etc.) ----
    # /api/auth/login/, /api/auth/register/, /api/auth/password-reset/, etc.
    path("api/auth/", include("accounts.urls")),

    # ---- Rutas públicas y admin de shop ----
    path("api/", include("shop.urls")),        # productos, carrito, checkout, etc.
    path("api/", include("shop.urls_admin")),  # panel admin de shop
    path("api/shop/", include("shop.urls")),
    path('api/admin/shop/', include('shop.urls_admin')),
    path("api/", include("shop.urls")),
    path("api/", include("shop.urls")),





    # (Opcional; si ya tienes checkout en shop.urls, esta línea es redundante,
    # pero no rompe nada porque apunta a la misma vista)
    path("api/checkout/", checkout, name="checkout"),

    # ---- Rutas admin de accounts (gestión de usuarios) ----
    path("api/", include("accounts.urls_admin")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
