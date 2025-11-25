# shop/views_public.py
from django.utils import timezone
from decimal import Decimal
import datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from django.shortcuts import redirect
from django.http import JsonResponse
from rest_framework.throttling import AnonRateThrottle

from difflib import SequenceMatcher
from django.views.decorators.csrf import csrf_exempt
from rest_framework import viewsets, generics, permissions, status, serializers
from rest_framework.generics import ListAPIView
from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
    throttle_classes,
)
from rest_framework.permissions import IsAuthenticated, AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle
import mercadopago

from .models import (
    Product,
    Cart,
    CartItem,
    Order,
    OrderItem,
    NewsImage,
    DailyVisit,
)
from .serializers import (
    ProductSerializer,
    OrderSerializer,
    CheckoutInSerializer,
    CartSerializer,
    NewsImageSerializer,
)

# =========================
# Usuario
# =========================

User = get_user_model()

# =========================
# SDK de Mercado Pago
# =========================
# Idealmente configuras MERCADOPAGO_ACCESS_TOKEN en settings, y dejamos tu token
# anterior como fallback para no romper el entorno actual.
MP_ACCESS_TOKEN = getattr(
    settings,
    "MERCADOPAGO_ACCESS_TOKEN",
    "APP_USR-6569843217761215-112213-f5c35186ac68bef857d36a77f5cf9973-3008631447",
)
sdk_mp = mercadopago.SDK(MP_ACCESS_TOKEN)


# =========================
# Perfil cliente (mi cuenta)
# =========================


class CustomerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email"]
        read_only_fields = ["id", "username"]


class CustomerProfileView(APIView):
    """
    GET  /api/me/profile/   -> obtener datos del usuario logueado
    PUT  /api/me/profile/   -> actualizar nombre/apellido/email
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        ser = CustomerProfileSerializer(request.user)
        return Response(ser.data)

    def put(self, request):
        ser = CustomerProfileSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


# =========================
# Productos públicos
# =========================


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """
    API pública de productos (para la tienda).
    """
    queryset = Product.objects.filter(is_active=True, stock__gt=0).order_by("-created_at")
    serializer_class = ProductSerializer
    permission_classes = [AllowAny]


class ProductList(generics.ListAPIView):
    """
    GET /api/products/
    Lista de productos activos.
    """

    queryset = Product.objects.filter(is_active=True, stock__gt=0).order_by("-id")
    serializer_class = ProductSerializer
    permission_classes = [AllowAny]


class ProductListLegacy(APIView):
    """
    (Opcional) Mantén esta ruta solo si ya tienes consumidores antiguos
    que esperan este formato exacto de respuesta.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        qs = Product.objects.filter(is_active=True, stock__gt=0).order_by("-id")
        ser = ProductSerializer(qs, many=True, context={"request": request})
        return Response(ser.data)


# =========================
# Helpers de carrito
# =========================


def _ensure_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _get_cart_from_session(request):
    """
    Busca carrito por:
    1) user autenticado -> carrito de usuario
    2) session_key
    3) (legado) request.session['cart_id']
    """
    # 1) Carrito de usuario autenticado
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return Cart.objects.prefetch_related("items__product").get(id=cart.id)

    # 2) Carrito por session_key
    sk = _ensure_session_key(request)
    try:
        return Cart.objects.prefetch_related("items__product").get(
            session_key=sk, user__isnull=True
        )
    except Cart.DoesNotExist:
        pass

    # 3) (Legado) por id en sesión
    cart_id = request.session.get("cart_id")
    if cart_id:
        try:
            return Cart.objects.prefetch_related("items__product").get(id=cart_id)
        except Cart.DoesNotExist:
            request.session.pop("cart_id", None)

    # Si no existe, créalo por session_key
    cart = Cart.objects.create(session_key=sk)
    return Cart.objects.prefetch_related("items__product").get(id=cart.id)


def _get_session_cart(request):
    cart_id = request.session.get("cart_id")
    if not cart_id:
        return None
    return Cart.objects.prefetch_related("items__product").filter(id=cart_id).first()


def _get_or_create_user_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


# =========================
# Checkout “normal” (sin pasarela)
# =========================


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@transaction.atomic
def checkout(request):
    """
    POST /api/checkout/
    Versión sin pasarela (por si quieres transferencia/efectivo).
    """
    cart = _get_cart_from_session(request)
    if not cart or cart.items.count() == 0:
        return Response(
            {"detail": "El carrito está vacío."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    ser = CheckoutInSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = ser.validated_data

    # Validar stock disponible
    for ci in cart.items.select_related("product"):
        if ci.qty > ci.product.stock:
            return Response(
                {
                    "detail": f"Stock insuficiente para {ci.product.name}. Disponible: {ci.product.stock}, solicitado: {ci.qty}"
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    order = Order.objects.create(
        user=request.user if request.user.is_authenticated else None,
        status="pending",
        email=data["email"],
        full_name=data["full_name"],
        phone=data.get("phone", ""),
        address=data.get("address", ""),
        city=data.get("city", ""),
        region=data.get("region", ""),
        notes=data.get("notes", ""),
        subtotal=Decimal("0"),
        shipping=Decimal("0"),
        total=Decimal("0"),
    )

    subtotal = Decimal("0")
    for ci in cart.items.select_related("product"):
        line_subtotal = Decimal(ci.qty) * Decimal(ci.unit_price)
        OrderItem.objects.create(
            order=order,
            product=ci.product,
            product_name=ci.product.name,
            qty=ci.qty,
            unit_price=Decimal(ci.unit_price),
            subtotal=line_subtotal,
        )
        # Descontar stock
        ci.product.stock -= ci.qty
        ci.product.save(update_fields=["stock"])
        subtotal += line_subtotal

    shipping = Decimal("0")
    total = subtotal + shipping

    order.subtotal = subtotal
    order.shipping = shipping
    order.total = total
    order.save()

    cart.items.all().delete()
    request.session.modified = True

    payload = OrderSerializer(order, context={"request": request}).data
    return Response({"order": payload}, status=status.HTTP_201_CREATED)


# =========================
# Mis pedidos + attach carrito
# =========================


class MyOrdersList(generics.ListAPIView):
    """
    GET /api/my/orders/
    Lista los pedidos del usuario autenticado (más recientes primero).
    """

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .prefetch_related("items__product")
            .order_by("-created_at")
        )


class MyOrderDetail(generics.RetrieveAPIView):
    """
    GET /api/my/orders/<id>/
    Ve el detalle de un pedido del usuario autenticado.
    """

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related(
            "items__product"
        )


class CartAttachView(APIView):
    """
    POST /api/cart/attach/
    Une el carrito de sesión al carrito del usuario autenticado.
    """

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        session_cart = _get_session_cart(request)
        user_cart = _get_or_create_user_cart(request.user)

        if not session_cart or session_cart.items.count() == 0:
            return Response(
                {"cart": CartSerializer(user_cart, context={"request": request}).data},
                status=status.HTTP_200_OK,
            )

        existing = {
            ci.product_id: ci for ci in user_cart.items.select_related("product")
        }

        for sci in session_cart.items.select_related("product"):
            if sci.product_id in existing:
                uci = existing[sci.product_id]
                uci.qty = F("qty") + sci.qty
                uci.unit_price = sci.product.price
                uci.save(update_fields=["qty", "unit_price"])
            else:
                CartItem.objects.create(
                    cart=user_cart,
                    product=sci.product,
                    qty=sci.qty,
                    unit_price=sci.product.price,
                )

        session_cart.items.all().delete()
        session_cart.delete()
        if "cart_id" in request.session:
            del request.session["cart_id"]
        request.session.modified = True

        data = CartSerializer(user_cart, context={"request": request}).data
        return Response({"cart": data}, status=status.HTTP_200_OK)


# =========================
# MERCADO PAGO – Checkout
# =========================


@api_view(["POST"])
@permission_classes([permissions.AllowAny])  # si quieres exigir login, cambia a [IsAuthenticated]
@transaction.atomic
def mercadopago_checkout(request):
    """
    POST /api/checkout/mercadopago/
    """
    try:
        cart = _get_cart_from_session(request)
        if not cart or cart.items.count() == 0:
            return JsonResponse({"error": "El carrito está vacío"}, status=400)

        data = request.data
        full_name = data.get("full_name", "").strip()
        email = data.get("email", "").strip()

        if not full_name or not email:
            return JsonResponse(
                {"error": "Nombre y correo son obligatorios"},
                status=400,
            )

        # Validar stock disponible
        for ci in cart.items.select_related("product"):
            if ci.qty > ci.product.stock:
                return JsonResponse(
                    {
                        "error": f"Stock insuficiente para {ci.product.name}. Disponible: {ci.product.stock}, solicitado: {ci.qty}"
                    },
                    status=400,
                )

        subtotal = Decimal("0")
        for ci in cart.items.select_related("product"):
            subtotal += Decimal(ci.qty) * Decimal(ci.unit_price)

        shipping = Decimal("0")
        total = subtotal + shipping

        user = request.user if request.user.is_authenticated else None

        order = Order.objects.create(
            user=user,
            status="pending",
            email=email,
            full_name=full_name,
            phone=data.get("phone", ""),
            address=data.get("address", ""),
            city=data.get("city", ""),
            region=data.get("region", ""),
            notes=data.get("notes", ""),
            subtotal=subtotal,
            shipping=shipping,
            total=total,
        )

        mp_items = []
        for ci in cart.items.select_related("product"):
            line_subtotal = Decimal(ci.qty) * Decimal(ci.unit_price)
            OrderItem.objects.create(
                order=order,
                product=ci.product,
                product_name=ci.product.name,
                qty=ci.qty,
                unit_price=Decimal(ci.unit_price),
                subtotal=line_subtotal,
            )
            
            # Descontar stock
            ci.product.stock -= ci.qty
            ci.product.save(update_fields=["stock"])

            mp_items.append(
                {
                    "id": str(ci.product.id),
                    "title": ci.product.name,
                    "quantity": int(ci.qty),
                    "currency_id": "CLP",
                    "unit_price": float(ci.unit_price),
                }
            )

        cart.items.all().delete()
        request.session.modified = True

        success_url = f"{settings.BACKEND_URL}/api/mercadopago/success/"
        failure_url = f"{settings.BACKEND_URL}/api/mercadopago/failure/"
        pending_url = f"{settings.BACKEND_URL}/api/mercadopago/pending/"

        preference_data = {
            "items": mp_items,
            "back_urls": {
                "success": success_url,
                "failure": failure_url,
                "pending": pending_url,
            },
            "external_reference": str(order.id),
        }

        # Sólo auto-return en producción
        if not settings.DEBUG:
            preference_data["auto_return"] = "approved"

        preference_response = sdk_mp.preference().create(preference_data)
        print("MP preference_response:", preference_response)

        if preference_response.get("status") not in (200, 201):
            return JsonResponse(
                {
                    "error": "Error al crear preferencia en Mercado Pago",
                    "detail": preference_response,
                },
                status=500,
            )

        init_point = (
            preference_response["response"].get("sandbox_init_point")
            or preference_response["response"].get("init_point")
        )

        if not init_point:
            return JsonResponse(
                {"error": "Mercado Pago no devolvió init_point"},
                status=500,
            )

        return JsonResponse({"init_point": init_point}, status=200)

    except Product.DoesNotExist:
        return JsonResponse({"error": "Producto no encontrado"}, status=404)

    except Exception as e:
        print("Error MP:", e)
        return JsonResponse(
            {"error": f"Error al crear la preferencia de pago: {str(e)}"},
            status=500,
        )


# =========================
# MERCADO PAGO – callbacks
# =========================


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def mercadopago_success(request):
    """
    GET /api/mercadopago/success/
    (Callback de redirección del navegador)
    """
    order_id = request.GET.get("external_reference") or request.GET.get("order_id")
    mp_status = request.GET.get("status")
    payment_id = request.GET.get("payment_id")

    if not order_id:
        return redirect(f"{settings.FRONTEND_URL}/checkout/exito?status=error")

    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        return redirect(
            f"{settings.FRONTEND_URL}/checkout/exito?status=order_not_found"
        )

    # OJO: aquí lo ideal es validar contra la API de Mercado Pago.
    # De momento mantenemos la lógica actual, pero en proyecto real
    # conviene hacer un sdk_mp.payment().get(payment_id) y verificar.
    if mp_status == "approved":
        order.status = "paid"
    else:
        order.status = "pending"

    extra = f"[MP success] payment_id={payment_id}, status={mp_status}"
    if order.notes:
        order.notes += "\n" + extra
    else:
        order.notes = extra

    order.save(update_fields=["status", "notes"])

    num = getattr(order, "number", None) or order.id

    return redirect(
        f"{settings.FRONTEND_URL}/checkout/exito?status=success&o={num}"
    )


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def mercadopago_failure(request):
    """
    GET /api/mercadopago/failure/
    """
    order_id = request.GET.get("external_reference") or request.GET.get("order_id", "")
    payment_id = request.GET.get("payment_id")
    mp_status = request.GET.get("status")

    if order_id:
        try:
            order = Order.objects.get(id=order_id)
            order.status = "cancelled"
            extra = f"[MP failure] payment_id={payment_id}, status={mp_status}"
            if order.notes:
                order.notes += "\n" + extra
            else:
                order.notes = extra
            order.save(update_fields=["status", "notes"])
        except Order.DoesNotExist:
            pass

    return redirect(
        f"{settings.FRONTEND_URL}/checkout/exito?status=failure&o={order_id}"
    )


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def mercadopago_pending(request):
    """
    GET /api/mercadopago/pending/
    """
    order_id = request.GET.get("external_reference") or request.GET.get("order_id", "")
    payment_id = request.GET.get("payment_id")
    mp_status = request.GET.get("status")

    if order_id:
        try:
            order = Order.objects.get(id=order_id)
            order.status = "pending"
            extra = f"[MP pending] payment_id={payment_id}, status={mp_status}"
            if order.notes:
                order.notes += "\n" + extra
            else:
                order.notes = extra
            order.save(update_fields=["status", "notes"])
        except Order.DoesNotExist:
            pass

    return redirect(
        f"{settings.FRONTEND_URL}/checkout/exito?status=pending&o={order_id}"
    )


# =========================
# Noticias públicas
# =========================


class NewsImageSiteList(generics.ListAPIView):
    """
    Lista de noticias públicas (solo imágenes).
    GET /api/site/news-images/
    """

    permission_classes = [AllowAny]
    serializer_class = NewsImageSerializer

    def get_queryset(self):
        # solo activas, ordenadas por orden y fecha
        return NewsImage.objects.filter(is_active=True).order_by(
            "order", "-created_at"
        )


# =========================
# MERCADO PAGO – confirm manual (opcional)
# =========================


@api_view(["POST"])
@permission_classes([IsAdminUser])
def mercadopago_confirm(request):
    """
    POST /api/mercadopago/confirm/

    IMPORTANTE:
    - Lo dejamos sólo para admin (IsAdminUser) para evitar que cualquiera
      pueda cambiar el estado de una orden.
    - Si lo quisieras como webhook público de Mercado Pago, aquí deberías
      implementar verificación con un token secreto o firma.
    """
    data = request.data
    order_id = data.get("order_id") or data.get("external_reference")
    mp_status = data.get("status")
    payment_id = data.get("payment_id")

    if not order_id:
        return Response({"error": "order_id requerido"}, status=400)

    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        return Response({"error": "Orden no encontrada"}, status=404)

    if mp_status == "approved":
        order.status = "paid"
    elif mp_status in ["rejected", "cancelled"]:
        order.status = "cancelled"
    else:
        order.status = "pending"

    extra = f"[MP] payment_id={payment_id}, status={mp_status}"
    if order.notes:
        order.notes += "\n" + extra
    else:
        order.notes = extra

    order.save(update_fields=["status", "notes"])

    return Response(
        {
            "ok": True,
            "order_id": order.id,
            "status": order.status,
        },
        status=200,
    )


# =========================
# CHAT BOT GRATIS
# =========================

# =========================
# THROTTLING ESPECÍFICO PARA EL CHATBOT
# =========================

class ChatbotAnonThrottle(AnonRateThrottle):
    """
    Límite de peticiones para el chatbot gratuito.
    Puedes ajustar 'rate' según cuánto quieras permitir.
    """
    rate = "30/minute"  # 👉 por ejemplo 30 mensajes por minuto por IP


FAQS = [
    {
        "question": "¿Cuál es el horario de atención?",
        "answer": "Nuestro horario de atención es de lunes a viernes de 10:00 a 18:00 hrs. Sábados de 10:00 a 14:00 hrs.",
        "keywords": ["horario", "hora", "abren", "cierran", "atención", "abierto"],
    },
    {
        "question": "¿Instalan las cocinas?",
        "answer": "No, No contamos con servicio de instalación.",
        "keywords": ["instalan", "instalación", "instalar cocina", "montaje"],
    },
    {
        "question": "¿Qué métodos de pago aceptan?",
        "answer": "Aceptamos tarjetas de débito, crédito y pagos a través de Mercado Pago.",
        "keywords": ["pago", "pagos", "metodo", "métodos", "tarjeta", "mercado pago", "webpay"],
    },
    {
        "question": "¿Tienen garantía?",
        "answer": "Sí, para que se cumpla la garantía es importante conservar el comprobante de compra. La garantía no cubre daños ocasionados por mal uso, desgaste natural o instalación incorrecta.",
        "keywords": ["garantia", "garantía", "falla", "defecto"],
    },
    {
        "question": "¿Tienen tienda física?",
        "answer": "Si, Trabajamos principalmente de manera fisica. Nuestra dirección es Lautaro 855, Coyhaique Chile.",
        "keywords": ["tienda física", "local", "dirección", "ubicación"],
    },
    {
        "question": "¿Cómo puedo contactar con ustedes?",
        "answer": "Puedes escribirnos por WhatsApp o al correo que aparece en la sección de contacto de la página.",
        "keywords": ["contacto", "whatsapp", "correo", "email", "hablar", "consultar"],
    },
]


# =========================
# CHAT BOT GRATIS
# =========================

def find_faq_answer(message: str) -> str:
    text = message.lower().strip()

    # 1) Coincidencia por palabras clave
    best_answer = None
    best_score = 0
    for faq in FAQS:
        score = 0
        for kw in faq["keywords"]:
            if kw in text:
                score += 1
        if score > best_score:
            best_score = score
            best_answer = faq["answer"]

    if best_answer and best_score > 0:
        return best_answer

    # 2) Similaridad con la pregunta completa
    best_ratio = 0
    best_answer_sim = None
    for faq in FAQS:
        ratio = SequenceMatcher(None, text, faq["question"].lower()).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_answer_sim = faq["answer"]

    if best_answer_sim and best_ratio >= 0.55:
        return best_answer_sim

    # 3) Respuesta genérica
    return (
        "Por ahora no tengo una respuesta exacta para eso 🤖.\n"
        "Puedes revisar la sección de Preguntas Frecuentes o escribirnos por WhatsApp."
    )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])  # sin SessionAuthentication -> no exige CSRF
@permission_classes([AllowAny])
@throttle_classes([ChatbotAnonThrottle])  # 👈 limita spam por IP
def chatbot_gratis(request):
    """
    Chatbot gratuito basado en reglas.
    Espera: { "message": "texto del usuario" }
    Responde: { "answer": "texto de respuesta" }
    """
    message = (request.data.get("message") or "").strip()

    if not message:
        return Response(
            {"answer": "Por favor escribe un mensaje para que pueda ayudarte 😊"},
            status=status.HTTP_200_OK,
        )

    answer = find_faq_answer(message)
    return Response({"answer": answer}, status=status.HTTP_200_OK)




# =========================
# TRACKING DE VISITAS
# =========================


class TrackVisitView(APIView):
    """
    Incrementa el contador de visitas del día.
    POST /api/site/track-visit/
    """
    permission_classes = [AllowAny]  # público, pero protegido por CSRF

    def post(self, request, *args, **kwargs):
        today = timezone.localdate()
        obj, created = DailyVisit.objects.get_or_create(
            date=today,
            defaults={"visits": 0},
        )
        # incrementa de forma atómica
        DailyVisit.objects.filter(pk=obj.pk).update(visits=F("visits") + 1)
        return Response({"ok": True})


class VisitStatsView(APIView):
    """
    Devuelve visitas por día para los últimos N días.
    GET /api/admin/visit-stats/?days=14

    Nota: esta vista es sólo admin. Tu frontend admin la llama
    mediante /api/admin/visit-stats/?days=N.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, *args, **kwargs):
        days = int(request.query_params.get("days", 14))
        today = timezone.localdate()
        start = today - datetime.timedelta(days=days - 1)

        qs = DailyVisit.objects.filter(
            date__gte=start,
            date__lte=today,
        ).order_by("date")

        visits_by_date = {obj.date: obj.visits for obj in qs}

        points = []
        for i in range(days):
            d = start + datetime.timedelta(days=i)
            points.append(
                {
                    "date": d.isoformat(),
                    "visits": int(visits_by_date.get(d, 0)),
                }
            )

        return Response({"points": points})
