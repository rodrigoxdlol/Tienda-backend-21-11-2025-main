from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import viewsets, permissions, status
from rest_framework.response import Response

from .serializers import AdminUserSerializer

User = get_user_model()


class IsStaffUser(permissions.BasePermission):
    """
    Permite acceso solo a usuarios autenticados que sean staff.
    """

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_staff)


class AdminUserViewSet(viewsets.ModelViewSet):
    """
    CRUD de usuarios para el panel admin SPA.
    URL base: /api/admin/users/
    """

    queryset = User.objects.all().order_by("-last_login", "-date_joined")
    serializer_class = AdminUserSerializer
    permission_classes = [IsStaffUser]

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.request

        # Búsqueda por usuario/email
        search = request.query_params.get("search") or ""
        if search:
            qs = qs.filter(
                Q(username__icontains=search) |
                Q(email__icontains=search)
            )

        # Filtros rápidos
        truthy = {"1", "true", "True", "yes", "on"}

        only_staff = request.query_params.get("only_staff")
        if only_staff in truthy:
            qs = qs.filter(is_staff=True)

        only_active = request.query_params.get("only_active")
        if only_active in truthy:
            qs = qs.filter(is_active=True)

        return qs

    def destroy(self, request, *args, **kwargs):
        """
        Bloquea eliminar al último superusuario del sistema.
        """
        obj = self.get_object()
        if obj.is_superuser and User.objects.filter(is_superuser=True).count() == 1:
            return Response(
                {"detail": "No puedes eliminar el último superusuario del sistema."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)
