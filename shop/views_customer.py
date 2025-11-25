# backend/shop/views_customer.py
from rest_framework.generics import RetrieveAPIView, ListAPIView
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Q 

from .models import Order, Product, ContactMessage  # Order ya lo tenías, agrego Product
from .serializers import OrderAdminSerializer, ContactMessageCustomerSerializer  # reutilizamos el serializer de órdenes


class MyOrderViewSet(viewsets.ReadOnlyModelViewSet):
    """
    API para que el cliente autenticado vea SOLO sus propias órdenes.

    - GET /api/my/orders/          -> lista de órdenes del usuario
    - GET /api/my/orders/{id}/     -> detalle de una orden propia
    - POST /api/my/orders/{id}/pay-mock/ -> pago ficticio que marca pagada y descuenta stock
    """
    permission_classes = [IsAuthenticated]
    serializer_class = OrderAdminSerializer

    def get_queryset(self):
        user = self.request.user
        # Sólo órdenes asociadas al usuario logueado
        return (
            Order.objects
            .filter(user=user)
            .order_by("-created_at")
        )

    def get_object(self):
        # Asegura que nadie pueda ver una orden de otro usuario
        obj = super().get_object()
        if obj.user_id != self.request.user.id:
            raise PermissionDenied("No puedes ver esta orden.")
        return obj

    # ====== NUEVO: pago de prueba del cliente ======
    @action(detail=True, methods=["post"], url_path="pay-mock")
    def pay_mock(self, request, pk=None):
        """
        Marca la orden del cliente como pagada (pago ficticio) y descuenta stock.
        URL: POST /api/my/orders/<id>/pay-mock/
        """
        order = self.get_object()  # respeta el filtro por usuario

        if order.status == "paid":
            return Response({"detail": "La orden ya está pagada."}, status=400)

        if order.status == "cancelled":
            return Response({"detail": "La orden está cancelada."}, status=400)

        # 1) Revisar stock de todos los ítems
        for item in order.items.select_related("product"):
            product = item.product
            if product.stock < item.qty:
                return Response(
                    {
                        "detail": (
                            f"Stock insuficiente para '{product.name}'. "
                            f"Disponible: {product.stock}, requerido: {item.qty}"
                        )
                    },
                    status=400,
                )

        # 2) Descontar stock
        for item in order.items.select_related("product"):
            product = item.product
            product.stock -= item.qty
            product.save(update_fields=["stock"])

        # 3) Marcar como pagada
        order.status = "paid"
        order.save(update_fields=["status"])

        # devolvemos la orden ya serializada
        data = OrderAdminSerializer(order, context={"request": request}).data
        return Response(data, status=200)

class MyContactMessagesView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ContactMessageCustomerSerializer

    def get_queryset(self):
        user = self.request.user

        if not user.is_authenticated:
            return ContactMessage.objects.none()

        # 1) Mensajes ligados al usuario (campo user)
        # 2) Mensajes antiguos sin user pero con el mismo email
        return ContactMessage.objects.filter(
            Q(user=user) | Q(user__isnull=True, email__iexact=user.email)
        ).order_by("-created_at")