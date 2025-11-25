from django.contrib import admin
from .models import Product, Category, ProductImage, Cart, CartItem, Order, OrderItem, HomeImage, GalleryImage, ContactMessage, NewsImage

class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ('image',)

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "stock", "category", "is_active")
    list_filter = ("is_active", "category")
    search_fields = ("name", "slug", "description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductImageInline]
    fieldsets = (
        ('Información básica', {
            'fields': ('name', 'slug', 'category', 'description')
        }),
        ('Precio y stock', {
            'fields': ('price', 'stock', 'is_active')
        }),
        ('Imagen principal', {
            'fields': ('image',)
        }),
    )

admin.site.register(Cart)
admin.site.register(CartItem)
admin.site.register(ProductImage)

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("get_product_display", "qty", "unit_price", "subtotal")
    fields = ("get_product_display", "qty", "unit_price", "subtotal")
    
    def get_product_display(self, obj):
        """Mostrar nombre del producto, incluso si fue eliminado"""
        if obj.product:
            return obj.product.name
        elif obj.product_name:
            return f"{obj.product_name} (Eliminado)"
        return "Producto no disponible"
    get_product_display.short_description = "Producto"

# shop/admin.py
@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "email", "status", "total", "created_at")
    list_filter  = ("status", "created_at")
    search_fields = ("number", "email", "full_name")
    ordering = ("-created_at",)

    readonly_fields = ("subtotal", "shipping", "total", "created_at")
    inlines = [OrderItemInline]
    
    # Permitir eliminación de órdenes
    actions = ['delete_selected_orders']
    
    def delete_selected_orders(self, request, queryset):
        """Acción personalizada para eliminar órdenes seleccionadas"""
        count = queryset.count()
        queryset.delete()
        self.message_user(request, f'{count} pedido(s) eliminado(s) exitosamente.')
    delete_selected_orders.short_description = "Eliminar pedidos seleccionados"
    
    def has_delete_permission(self, request, obj=None):
        """Permitir la eliminación de órdenes"""
        return True



@admin.register(HomeImage)
class HomeImageAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "order", "is_active", "created_at")
    list_editable = ("order", "is_active")
    search_fields = ("title", "caption")

@admin.register(GalleryImage)
class GalleryImageAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "order", "is_active", "created_at")
    list_editable = ("order", "is_active")
    search_fields = ("title", "caption")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "order")
    list_editable = ("is_active", "order")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("order", "name")

@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "subject", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "email", "subject", "message")

@admin.register(NewsImage)
class NewsImageAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "is_active", "order", "created_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("title", "caption")
    ordering = ("order", "-created_at")
