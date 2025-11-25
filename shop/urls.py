# shop/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views_customer import MyOrderViewSet, MyContactMessagesView
from .views import (
    CartDetail,
    CartAddItem,
    CartUpdateItem,
    CartRemoveItem,
    CheckoutSummary,
    CheckoutConfirm,
)

# Vistas admin (contactos, news, stats, etc.)
from .views_admin import (
    ContactMessageAdminList,
    ContactMessageAdminDetail,
    ContactMessageStats,
    AdminNewsImageViewSet,
)

# Vistas públicas del sitio / API
from .views_public import (
    ProductViewSet,
    ProductList as PublicProductList,
    MyOrdersList,
    MyOrderDetail,
    CartAttachView,
    CustomerProfileView,
    mercadopago_checkout,
    mercadopago_success,
    mercadopago_failure,
    mercadopago_pending,
    mercadopago_confirm,
    chatbot_gratis,
    NewsImageSiteList,
    TrackVisitView,   # suma visitas (público)
    VisitStatsView,   # devuelve {"points": [...]} para el gráfico admin
)

from .views_site import HomeImageList, GalleryImageList, ContactSubmit

router = DefaultRouter()
router.register(r"v2/products", ProductViewSet, basename="products-v2")
router.register(r"my/orders", MyOrderViewSet, basename="my-orders")
router.register(r"admin/news-images", AdminNewsImageViewSet, basename="admin-news-images")

urlpatterns = [
    # Productos (público)
    path("products/", PublicProductList.as_view(), name="products-list"),

    # Carrito
    path("cart/", CartDetail.as_view(), name="cart-detail"),
    path("cart/items/", CartAddItem.as_view(), name="cart-add-item"),
    path("cart/items/<int:item_id>/", CartUpdateItem.as_view(), name="cart-update-item"),
    path("cart/items/<int:item_id>/delete/", CartRemoveItem.as_view(), name="cart-remove-item"),
    path("cart/attach/", CartAttachView.as_view(), name="cart-attach"),

    # Checkout tradicional
    path("checkout/", CheckoutConfirm.as_view(), name="checkout"),
    path("checkout/summary/", CheckoutSummary.as_view(), name="checkout-summary"),

    # Mercado Pago
    path("checkout/mercadopago/", mercadopago_checkout, name="checkout-mercadopago"),
    path("mercadopago/success/", mercadopago_success, name="mercadopago-success"),
    path("mercadopago/failure/", mercadopago_failure, name="mercadopago-failure"),
    path("mercadopago/pending/", mercadopago_pending, name="mercadopago-pending"),
    path("mercadopago/confirm/", mercadopago_confirm, name="mercadopago-confirm"),

    # Cliente (API protegida, las vistas ya usan IsAuthenticated)
    path("me/profile/", CustomerProfileView.as_view(), name="customer-profile"),
    path("my/contact-messages/", MyContactMessagesView.as_view(), name="my-contact-messages"),

    # Chatbot público
    path("chatbot/", chatbot_gratis, name="chatbot_gratis"),

    # Tracking de visitas (público, AllowAny)
    # -> /api/site/track-visit/
    path("site/track-visit/", TrackVisitView.as_view(), name="track-visit"),

    # Estadísticas de visitas para el dashboard admin
    # -> /api/admin/visit-stats/?days=14
    # VisitStatsView ya tiene IsAdminUser en views_public
    path("admin/visit-stats/", VisitStatsView.as_view(), name="admin-visit-stats"),

    # Sitio público (home, galería, contacto, noticias)
    path("site/home-images/", HomeImageList.as_view(), name="site-home-images"),
    path("site/gallery-images/", GalleryImageList.as_view(), name="site-gallery-images"),
    path("site/contact/", ContactSubmit.as_view(), name="site-contact"),
    path("site/news-images/", NewsImageSiteList.as_view(), name="site-news-images"),

    # Admin de mensajes de contacto (seguro: IsAdminUser en las vistas)
    path("contact-messages/", ContactMessageAdminList.as_view(), name="admin-contact-list"),
    path("contact-messages/<int:pk>/", ContactMessageAdminDetail.as_view(), name="admin-contact-detail"),
    path("contact-messages/stats/", ContactMessageStats.as_view(), name="admin-contact-stats"),

    # Rutas registradas en el router (v2/products, my/orders, admin/news-images)
    path("", include(router.urls)),
]
