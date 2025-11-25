from django.conf import settings
from django.db import models
from django.utils import timezone
from decimal import Decimal

User = settings.AUTH_USER_MODEL

class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

class Product(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True, help_text="Descripción detallada del producto")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    image = models.ImageField(upload_to="products/main/", blank=True, null=True)  # imagen principal
    created_at = models.DateTimeField(default=timezone.now)

    category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
    )

    def __str__(self):
        return self.name

class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name="images", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="products/gallery/")
    created_at = models.DateTimeField(default=timezone.now)

class Cart(models.Model):
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    session_key = models.CharField(max_length=40, null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)



    class Meta:
        indexes = [
            models.Index(fields=["user"]),
            models.Index(fields=["session_key"]),
        ]

    def __str__(self):
        ident = self.user.username if self.user_id else self.session_key
        return f"Cart({ident})"
    
    @property
    def total(self):
        return sum((i.subtotal for i in self.items.select_related("product")), Decimal("0"))


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    qty = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)  # se copia del product

    class Meta:
        unique_together = ("cart", "product")

    @property
    def subtotal(self):
        return self.unit_price * self.qty
    
class Order(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pendiente"),
        ("paid", "Pagada"),
        ("in_production", "En producción"),
        ("ready", "Lista para entrega"),
        ("delivered", "Entregada"),
        ("cancelled", "Cancelada"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    email = models.EmailField()
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    region = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    shipping = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    number = models.CharField(max_length=20, unique=True, db_index=True)

    def save(self, *args, **kwargs):
        creating = self.pk is None
        super().save(*args, **kwargs)
        if creating and not self.number:
            # formato ORD-YYYYMMDD-000001 (secuencia simple por día)
            today = timezone.localdate()
            prefix = f"ORD-{today.strftime('%Y%m%d')}-"
            seq = f"{self.pk:06d}"
            self.number = prefix + seq
            super().save(update_fields=["number"])

    def __str__(self):
        return self.number
    
class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=200, default="")  # Guardar nombre del producto
    qty = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

def upload_home_path(instance, filename):
    return f"site/home/{filename}"

def upload_gallery_path(instance, filename):
    return f"site/gallery/{filename}"

class HomeImage(models.Model):
    image = models.ImageField(upload_to=upload_home_path)
    title = models.CharField(max_length=200, blank=True)
    caption = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.title or f"HomeImage #{self.pk}"

class GalleryImage(models.Model):
    image = models.ImageField(upload_to=upload_gallery_path)
    title = models.CharField(max_length=200, blank=True)
    caption = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.title or f"GalleryImage #{self.pk}"

class ContactMessage(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pendiente"),
        ("answered", "Respondido"),
        ("closed", "Cerrado"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="contact_messages",
    )

    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=50, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    message = models.TextField()

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    admin_reply = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    replied_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} - {self.subject or 'Sin asunto'}"


class NewsImage(models.Model):
    title = models.CharField("Título", max_length=150, blank=True)
    caption = models.CharField("Descripción breve", max_length=255, blank=True)
    image = models.ImageField("Imagen", upload_to="news/")
    is_active = models.BooleanField("Visible en la web", default=True)
    order = models.PositiveIntegerField("Orden", default=0)
    created_at = models.DateTimeField("Fecha de creación", auto_now_add=True)

    class Meta:
        ordering = ["order", "-created_at"]
        verbose_name = "Imagen de noticia"
        verbose_name_plural = "Imágenes de noticias"

    def __str__(self):
        return self.title or f"Noticia #{self.pk}"

class DailyVisit(models.Model):
    date = models.DateField(unique=True)
    visits = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"{self.date} - {self.visits} visitas"