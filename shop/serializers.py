from decimal import Decimal
from rest_framework import serializers
from .models import (
    Product, ProductImage, Cart, CartItem, Order, OrderItem,
    HomeImage, GalleryImage, ContactMessage, Category, NewsImage
)

# ====== Categorías ======
class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "is_active", "order"]

# === Campo reutilizable que devuelve URL ABSOLUTA ===
class AbsImageField(serializers.ImageField):
    def to_representation(self, value):
        url = super().to_representation(value)
        req = self.context.get("request")
        return req.build_absolute_uri(url) if req and url else url

# ====== Productos ======
class ProductImageSerializer(serializers.ModelSerializer):
    image = AbsImageField()

    class Meta:
        model = ProductImage
        fields = ["id", "image"]

class ProductSerializer(serializers.ModelSerializer):
    image = AbsImageField(read_only=True)  # principal absoluta
    images = ProductImageSerializer(many=True, read_only=True)  # galería de imágenes
    # categoría como string (name) para el frontend público
    category = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "price",
            "stock",
            "is_active",
            "image",
            "images",  # galería de imágenes adicionales
            "category", 
        ]

    def get_category(self, obj: Product):
        # si hay categoría, devolvemos el nombre; si no, None
        return obj.category.name if getattr(obj, "category", None) else None


class ProductAdminSerializer(serializers.ModelSerializer):
    image = AbsImageField(required=False, allow_null=True)
    images = ProductImageSerializer(many=True, read_only=True)

    category = CategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        source="category",
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "price",
            "stock",
            "is_active",
            "image",
            "images",
            "category",
            "category_id",
        ]
        extra_kwargs = {
            "image": {"required": False, "allow_null": True},
        }


# ====== Carrito ======
class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)

    class Meta:
        model = CartItem
        fields = ["id", "product", "qty", "unit_price", "subtotal"]

class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total = serializers.SerializerMethodField()
    # ← NUEVO: exponer id del usuario propietario (o None si es de sesión)
    user = serializers.IntegerField(source="user_id", read_only=True)

    class Meta:
        model = Cart
        fields = ["id", "user", "items", "total"]

    def get_total(self, obj: Cart):
        # Sumar en Decimal (no mezclar con int)
        return sum((i.subtotal for i in obj.items.all()), Decimal("0"))

# ====== Órdenes ======
class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_name", "qty", "unit_price", "subtotal"]

class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    # ← NUEVO: exponer user como id (solo lectura)
    user = serializers.IntegerField(source="user_id", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "number", "status", "email", "full_name", "phone", "address", "city", "region", "notes",
            "subtotal", "shipping", "total", "created_at", "items", "user"
        ]

class OrderAdminSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    # ← NUEVO: también en admin
    user = serializers.IntegerField(source="user_id", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "number", "status", "email", "full_name", "phone", "address", "city", "region",
            "notes", "subtotal", "shipping", "total", "created_at", "items", "user"
        ]

# ====== Home & Galería ======
class HomeImageSerializer(serializers.ModelSerializer):
    image = AbsImageField()

    class Meta:
        model = HomeImage
        fields = ["id", "image", "title", "caption", "order", "is_active", "created_at"]

class GalleryImageSerializer(serializers.ModelSerializer):
    image = AbsImageField()

    class Meta:
        model = GalleryImage
        fields = ["id", "image", "title", "caption", "order", "is_active", "created_at"]

# ====== Contacto ======

# shop/serializers.py
class ContactMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "subject",
            "message",
            "status",
            "admin_reply",
            "created_at",
            "replied_at",
            "recaptcha_token",
        ]
        read_only_fields = ["status", "admin_reply", "created_at", "replied_at"]

    recaptcha_token = serializers.CharField(write_only=True, required=False)

    def validate(self, attrs):
        recaptcha_token = attrs.pop("recaptcha_token", None)
        # Si quieres hacerlo obligatorio siempre, quita required=False arriba y valida aquí.
        # O valida solo si no es admin, etc.
        
        # Validación con Google
        if recaptcha_token:
            import requests
            from django.conf import settings
            
            secret_key = getattr(settings, "RECAPTCHA_SECRET_KEY", None)
            if secret_key:
                data = {
                    "secret": secret_key,
                    "response": recaptcha_token
                }
                r = requests.post("https://www.google.com/recaptcha/api/siteverify", data=data)
                result = r.json()
                if not result.get("success"):
                    raise serializers.ValidationError({"recaptcha_token": "Invalid CAPTCHA"})
            else:
                # Si no hay key configurada, ¿pasamos o fallamos?
                # Para dev, quizás pasar. Para prod, fallar.
                pass
        else:
             # Si es obligatorio:
             # raise serializers.ValidationError({"recaptcha_token": "This field is required."})
             pass

        return attrs

    def create(self, validated_data):
        """
        Si el usuario está logueado, guardar el reclamo ligado a request.user.
        Si no, se guarda con user = None (cliente anónimo).
        """
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            validated_data["user"] = user

        return super().create(validated_data)


class ContactMessagePublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = ["id", "name", "email", "phone", "subject", "message"]

    def create(self, validated_data):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            validated_data["user"] = user
        return super().create(validated_data)


class ContactMessageAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = "__all__"
        read_only_fields = [
            "id", "user", "name", "email", "phone",
            "subject", "message", "created_at", "replied_at",
        ]


class ContactMessageCustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = [
            "id", "subject", "message",
            "admin_reply", "status",
            "created_at", "replied_at",
        ]

class NewsImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsImage
        fields = [
            "id",
            "title",
            "caption",
            "image",
            "order",
            "is_active",
            "created_at",
        ]

# ====== Entrada para Checkout ======
class CheckoutInSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=50, allow_blank=True, required=False)
    address = serializers.CharField(max_length=300, allow_blank=True, required=False)
    city = serializers.CharField(max_length=120, allow_blank=True, required=False)
    region = serializers.CharField(max_length=120, allow_blank=True, required=False)
    notes = serializers.CharField(allow_blank=True, required=False)
    payment_method = serializers.ChoiceField(choices=["transfer", "cod", "stripe"], default="transfer")
# ====== Salida de Checkout ======