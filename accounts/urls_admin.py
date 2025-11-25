# backend/accounts/urls_admin.py
from rest_framework.routers import DefaultRouter
from .api_admin import AdminUserViewSet

router = DefaultRouter()
router.register(r"admin/users", AdminUserViewSet, basename="admin-users")

urlpatterns = router.urls
