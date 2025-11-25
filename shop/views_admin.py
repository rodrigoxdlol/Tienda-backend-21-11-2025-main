from datetime import timedelta
import csv

from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Sum, F, Count
from django.shortcuts import get_object_or_404
from django.utils.timezone import now
from django.utils.dateparse import parse_date
from django.conf import settings

from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView
from rest_framework import viewsets, permissions, parsers
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.decorators import action
from rest_framework.viewsets import ModelViewSet

from .models import (
    Product,
    ProductImage,
    Order,
    OrderItem,
    HomeImage,
    GalleryImage,
    Category,
    ContactMessage,
    NewsImage,
    DailyVisit,
)
from .serializers import (
    ProductAdminSerializer,
    ProductImageSerializer,
    OrderAdminSerializer,
    HomeImageSerializer,
    GalleryImageSerializer,
    CategorySerializer,
    ContactMessageAdminSerializer,
    NewsImageSerializer,
)


# =========================================
#  PRODUCTOS (ADMIN)
# =========================================

class ProductAdminViewSet(viewsets.ModelViewSet):
    """
    CRUD de productos para panel admin.
    """
    permission_classes = [IsAdminUser]
    queryset = Product.objects.all().order_by("-created_at")
    serializer_class = ProductAdminSerializer
    # Los ModelViewSet ya pasan request en el context usando self.get_serializer()


class ProductMainImageUpload(APIView):
    """
    Subida de imagen principal de producto.
    POST /api/admin/products/<pk>/upload-main/
    """
    permission_classes = [IsAdminUser]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk: int):
        product = get_object_or_404(Product, pk=pk)
        file = request.FILES.get("image")
        if not file:
            return Response({"detail": "missing_file"}, status=400)
        product.image = file
        product.save(update_fields=["image"])
        return Response(
            ProductAdminSerializer(product, context={"request": request}).data,
            status=200,
        )


class ProductGalleryUpload(APIView):
    """
    Subida de imagen a la galería de un producto.
    POST /api/admin/products/<pk>/gallery/
    """
    permission_classes = [IsAdminUser]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk: int):
        product = get_object_or_404(Product, pk=pk)
        file = request.FILES.get("image")
        if not file:
            return Response({"detail": "missing_file"}, status=400)
        img = ProductImage.objects.create(product=product, image=file)
        return Response(
            ProductImageSerializer(img, context={"request": request}).data,
            status=201,
        )


class ProductGalleryDelete(APIView):
    """
    Elimina una imagen de la galería de productos.
    DELETE /api/admin/products/gallery/<img_id>/delete/
    """
    permission_classes = [IsAdminUser]

    def delete(self, request, img_id: int):
        img = get_object_or_404(ProductImage, pk=img_id)
        img.delete()
        return Response(status=204)


class AdminCategoryViewSet(viewsets.ModelViewSet):
    """
    CRUD de categorías (admin).
    """
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAdminUser]


class AdminProductViewSet(viewsets.ModelViewSet):
    """
    CRUD de productos (admin) – versión ViewSet.
    """
    queryset = Product.objects.all()
    serializer_class = ProductAdminSerializer
    permission_classes = [IsAdminUser]


# =========================================
#  ÓRDENES (ADMIN)
# =========================================

class OrderAdminViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Listado y detalle de órdenes para panel admin.
    GET /api/admin/orders/
    """
    permission_classes = [IsAdminUser]
    serializer_class = OrderAdminSerializer

    def get_queryset(self):
        qs = Order.objects.all().order_by("-created_at")
        params = self.request.query_params

        # filtrar por estado
        status_value = params.get("status")
        valid_status = [
            "pending",
            "paid",
            "in_production",
            "ready",
            "delivered",
            "cancelled",
        ]
        if status_value in valid_status:
            qs = qs.filter(status=status_value)

        # filtrar por email (contiene)
        email = params.get("email")
        if email:
            qs = qs.filter(email__icontains=email)

        # filtrar por usuario (si lo usas desde admin de usuarios)
        user_id = params.get("user_id")
        if user_id:
            qs = qs.filter(user_id=user_id)

        # rango de fechas (YYYY-MM-DD)
        date_from = params.get("date_from")
        date_to = params.get("date_to")

        if date_from:
            d = parse_date(date_from)
            if d:
                qs = qs.filter(created_at__date__gte=d)

        if date_to:
            d = parse_date(date_to)
            if d:
                qs = qs.filter(created_at__date__lte=d)

        return qs


class OrderStatusUpdate(APIView):
    """
    Actualiza el estado de una orden (admin).
    PATCH /api/admin/orders/<pk>/status/
    """
    permission_classes = [IsAdminUser]

    def patch(self, request, pk: int):
        order = get_object_or_404(Order, pk=pk)

        old_status = order.status
        new_status = request.data.get("status")

        allowed_status = [
            "pending",
            "paid",
            "in_production",
            "ready",
            "delivered",
            "cancelled",
        ]

        if new_status not in allowed_status:
            return Response({"detail": "invalid_status"}, status=400)

        # Si pasa de NO pagada a PAGADA, descontamos stock
        if old_status != "paid" and new_status == "paid":
            # Primero revisamos que haya stock suficiente para TODOS los ítems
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

            # Si todo ok, recién descontamos
            for item in order.items.select_related("product"):
                product = item.product
                product.stock -= item.qty
                product.save(update_fields=["stock"])

        # (Opcional) devolver stock si pagada -> cancelada:
        # if old_status == "paid" and new_status == "cancelled":
        #     for item in order.items.select_related("product"):
        #         product = item.product
        #         product.stock += item.qty
        #         product.save(update_fields=["stock"])

        order.status = new_status
        order.save(update_fields=["status"])

        return Response(
            OrderAdminSerializer(order, context={"request": request}).data
        )


# =========================================
#  HOME / GALLERY IMAGES (ADMIN)
# =========================================

class HomeImageViewSet(ModelViewSet):
    """
    CRUD de imágenes del home (banner) para panel admin.
    """
    permission_classes = [IsAdminUser]
    queryset = HomeImage.objects.all().order_by("order", "-created_at")
    serializer_class = HomeImageSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @action(detail=False, methods=["post"], parser_classes=[JSONParser])
    def reorder(self, request):
        """
        Reordenar imágenes:
        POST /api/admin/home-images/reorder/
        body: [{"id": 1, "order": 0}, ...]
        """
        for item in request.data:
            HomeImage.objects.filter(pk=item["id"]).update(
                order=int(item.get("order", 0))
            )
        ser = self.get_serializer(
            self.get_queryset(), many=True, context={"request": request}
        )
        return Response(ser.data)


class GalleryImageViewSet(ModelViewSet):
    """
    CRUD de imágenes de galería para panel admin.
    """
    permission_classes = [IsAdminUser]
    queryset = GalleryImage.objects.all().order_by("order", "-created_at")
    serializer_class = GalleryImageSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @action(detail=False, methods=["post"], parser_classes=[JSONParser])
    def reorder(self, request):
        """
        Reordenar imágenes de galería.
        """
        for item in request.data:
            GalleryImage.objects.filter(pk=item["id"]).update(
                order=int(item.get("order", 0))
            )
        ser = self.get_serializer(
            self.get_queryset(), many=True, context={"request": request}
        )
        return Response(ser.data)


class HomeImageReorder(APIView):
    """
    Reordenar imágenes de home (modo simple).
    """
    permission_classes = [IsAdminUser]
    parser_classes = [JSONParser]

    def post(self, request):
        for item in request.data:
            hi = get_object_or_404(HomeImage, pk=item.get("id"))
            hi.order = int(item.get("order", 0))
            hi.save(update_fields=["order"])
        return Response({"detail": "reordered"})


class GalleryImageReorder(APIView):
    """
    Reordenar imágenes de galería (modo simple).
    """
    permission_classes = [IsAdminUser]
    parser_classes = [JSONParser]

    def post(self, request):
        for item in request.data:
            gi = get_object_or_404(GalleryImage, pk=item.get("id"))
            gi.order = int(item.get("order", 0))
            gi.save(update_fields=["order"])
        return Response({"detail": "reordered"})


# =========================================
#  ESTADÍSTICAS (ADMIN)
# =========================================

class AdminStatsView(APIView):
    """
    Estadísticas simples para el panel admin.
    GET /api/admin/stats/?days=30
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        # rango de días (por defecto 30)
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            days = 30
        if days <= 0:
            days = 30

        since = now() - timedelta(days=days)

        # Órdenes consideradas "exitosas": todas menos pending / cancelled
        qs_orders = (
            Order.objects.filter(created_at__gte=since)
            .exclude(status__in=["pending", "cancelled"])
        )

        orders_count = qs_orders.count()
        revenue_total = qs_orders.aggregate(total=Sum("total"))["total"] or 0

        # Items asociados a esas órdenes
        items_qs = OrderItem.objects.filter(order__in=qs_orders)

        # Top productos (por unidades)
        top_products_qs = (
            items_qs.values("product_id", "product__name")
            .annotate(
                units=Sum("qty"),
                revenue=Sum(F("unit_price") * F("qty")),
            )
            .order_by("-units")[:10]
        )

        top_products = [
            {
                "product_id": row["product_id"],
                "name": row["product__name"],
                "units": row["units"] or 0,
                "revenue": row["revenue"] or 0,
            }
            for row in top_products_qs
        ]

        # Ventas por categoría
        by_category_qs = (
            items_qs.values("product__category_id", "product__category__name")
            .annotate(
                units=Sum("qty"),
                revenue=Sum(F("unit_price") * F("qty")),
            )
            .order_by("-revenue")
        )

        by_category = [
            {
                "category_id": row["product__category_id"],
                "name": row["product__category__name"] or "Sin categoría",
                "units": row["units"] or 0,
                "revenue": row["revenue"] or 0,
            }
            for row in by_category_qs
        ]

        data = {
            "days": days,
            "orders_count": orders_count,
            "revenue_total": revenue_total,
            "top_products": top_products,
            "by_category": by_category,
        }
        return Response(data)


class OrderStats(APIView):
    """
    Estadísticas para el dashboard admin:
    - totales
    - ventas últimos 30 días
    - ventas por estado
    - ventas por categoría
    - top productos
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        # Órdenes "exitosas": todas menos pending / cancelled
        success_qs = Order.objects.exclude(status__in=["pending", "cancelled"])

        # ---- Totales ----
        total_orders = success_qs.count()
        total_revenue = success_qs.aggregate(total=Sum("total"))["total"] or 0

        # últimos 30 días
        since_30 = timezone.now() - timedelta(days=30)
        last_30_qs = success_qs.filter(created_at__gte=since_30)
        last_30_revenue = last_30_qs.aggregate(total=Sum("total"))["total"] or 0
        last_30_count = last_30_qs.count()

        # ---- Por estado (sobre todas las órdenes) ----
        by_status_qs = (
            Order.objects.values("status")
            .annotate(
                count=Count("id"),
                total=Sum("total"),
            )
            .order_by("status")
        )
        by_status = [
            {
                "status": row["status"],
                "count": row["count"],
                "total": row["total"] or 0,
            }
            for row in by_status_qs
        ]

        # ---- Ventas por categoría (sólo órdenes exitosas) ----
        cat_qs = (
            OrderItem.objects
            .filter(order__in=success_qs)
            .values("product__category__id", "product__category__name")
            .annotate(
                total=Sum(F("unit_price") * F("qty")),
                qty=Sum("qty"),
            )
            .order_by("-total")
        )
        by_category = [
            {
                "id": row["product__category__id"],
                "name": row["product__category__name"] or "Sin categoría",
                "total": row["total"] or 0,
                "qty": row["qty"] or 0,
            }
            for row in cat_qs
        ]

        # ---- Top productos (por cantidad vendida, sólo órdenes exitosas) ----
        prod_qs = (
            OrderItem.objects
            .filter(order__in=success_qs)
            .values("product_id", "product__name")
            .annotate(
                total=Sum(F("unit_price") * F("qty")),
                qty=Sum("qty"),
            )
            .order_by("-qty")[:5]
        )
        top_products = [
            {
                "id": row["product_id"],
                "name": row["product__name"] or "Producto",
                "total": row["total"] or 0,
                "qty": row["qty"] or 0,
            }
            for row in prod_qs
        ]

        data = {
            "total_orders": total_orders,
            "total_revenue": total_revenue,
            "last_30_revenue": last_30_revenue,
            "last_30_count": last_30_count,
            "by_status": by_status,
            "by_category": by_category,
            "top_products": top_products,
        }
        return Response(data)


# =========================================
#  ALERTA STOCK BAJO (ADMIN)
# =========================================

class LowStockView(APIView):
    """
    Devuelve productos con stock menor o igual a 'limit'.
    GET /api/admin/products/low-stock/?limit=5
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        try:
            limit = int(request.query_params.get("limit", 5))
        except ValueError:
            limit = 5
        if limit <= 0:
            limit = 5

        qs = Product.objects.filter(stock__lte=limit).order_by("stock", "name")

        data = [
            {
                "id": p.id,
                "name": p.name,
                "stock": p.stock,
                "category": p.category.name if p.category else None,
            }
            for p in qs
        ]
        return Response({"low_stock": data})


# =========================================
#  EXPORTAR ÓRDENES A CSV (ADMIN)
# =========================================

class OrderExportCSVView(APIView):
    """
    Exporta órdenes a un CSV.
    GET /api/admin/orders/export-csv/?status=paid&date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = Order.objects.all().order_by("-created_at")

        # Filtro por estado
        status = request.query_params.get("status")
        if status:
            qs = qs.filter(status=status)

        # Filtro por fechas
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)

        # Filtro por email
        email = request.query_params.get("email")
        if email:
            qs = qs.filter(email__icontains=email)

        # FK correcta: user
        qs = qs.select_related("user")

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="ordenes.csv"'

        # BOM para Excel
        response.write("\ufeff")

        writer = csv.writer(response)

        writer.writerow([
            "ID",
            "Cliente",
            "Email",
            "Estado",
            "Total",
            "Creada",
            "Pagada",
            "Método de pago",
        ])

        for o in qs:
            user = getattr(o, "user", None)

            if user:
                full_name = user.get_full_name() or user.username
                user_email = user.email or ""
            else:
                full_name = ""
                user_email = ""

            email_val = o.email or user_email

            created_at = (
                o.created_at.strftime("%Y-%m-%d %H:%M")
                if getattr(o, "created_at", None)
                else ""
            )
            paid_at_val = getattr(o, "paid_at", None)
            paid_at_str = (
                paid_at_val.strftime("%Y-%m-%d %H:%M")
                if paid_at_val
                else ""
            )

            writer.writerow([
                o.id,
                full_name,
                email_val,
                getattr(o, "status", ""),
                getattr(o, "total", ""),
                created_at,
                paid_at_str,
                getattr(o, "payment_method", ""),
            ])

        return response


# =========================================
#  CONTACT MESSAGES (ADMIN)
# =========================================

class ContactMessageAdminList(ListAPIView):
    """
    Lista de mensajes de contacto para admin.
    """
    permission_classes = [IsAdminUser]
    serializer_class = ContactMessageAdminSerializer
    queryset = ContactMessage.objects.all().order_by("-created_at")


class ContactMessageAdminDetail(RetrieveUpdateAPIView):
    """
    Ver / actualizar un mensaje de contacto.
    """
    permission_classes = [IsAdminUser]
    serializer_class = ContactMessageAdminSerializer
    queryset = ContactMessage.objects.all()

    def perform_update(self, serializer):
        instance_before = self.get_object()
        had_reply_before = bool(instance_before.admin_reply)

        instance = serializer.save()

        # si ahora tiene respuesta y antes no, marcamos y enviamos correo
        if instance.admin_reply and not had_reply_before:
            instance.status = "answered"
            instance.replied_at = timezone.now()
            instance.save(update_fields=["status", "replied_at"])

            # enviar correo al cliente (siempre que haya email)
            if instance.email:
                from django.core.mail import send_mail

                try:
                    send_mail(
                        subject=f"Respuesta a tu mensaje: {instance.subject or 'Consulta'}",
                        message=(
                            "Hola {name},\n\n"
                            "Hemos respondido tu mensaje:\n\n"
                            "Tu consulta:\n{original}\n\n"
                            "Nuestra respuesta:\n{reply}\n\n"
                            "Saludos,\nCocinas Appel"
                        ).format(
                            name=instance.name,
                            original=instance.message,
                            reply=instance.admin_reply,
                        ),
                        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                        recipient_list=[instance.email],
                        fail_silently=True,
                    )
                except Exception:
                    # no reventamos si el correo falla
                    pass


class ContactMessageStats(APIView):
    """
    Stats de mensajes de contacto para el panel.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, *args, **kwargs):
        total = ContactMessage.objects.count()
        pending = ContactMessage.objects.filter(status="pending").count()
        answered = ContactMessage.objects.filter(status="answered").count()
        closed = ContactMessage.objects.filter(status="closed").count()
        return Response(
            {
                "total": total,
                "pending": pending,
                "answered": answered,
                "closed": closed,
            }
        )


# =========================================
#  NEWS IMAGES (ADMIN)
# =========================================

class AdminNewsImageViewSet(viewsets.ModelViewSet):
    """
    CRUD de imágenes de noticias para el panel admin.
    /api/admin/news-images/
    """
    queryset = NewsImage.objects.all().order_by("order", "-created_at")
    serializer_class = NewsImageSerializer
    permission_classes = [IsAdminUser]

    # ACEPTA JSON PARA EL PATCH DEL BOTÓN + multipart para crear
    parser_classes = [
        parsers.JSONParser,
        parsers.MultiPartParser,
        parsers.FormParser,
    ]


# =========================================
#  VISITAS (ADMIN)
# =========================================

class AdminVisitStatsView(APIView):
    """
    Stats de visitas para el panel admin.
    GET /api/admin/visit-stats/?days=30
    Devuelve lista: [{date: "2025-11-23", sessions: 12}, ...]
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            days = 30
        if days <= 0:
            days = 30

        today = timezone.now().date()
        since = today - timezone.timedelta(days=days - 1)

        qs = (
            DailyVisit.objects
            .filter(date__gte=since)
            .order_by("date")
            .values("date", "sessions")
        )
        return Response(list(qs))
