from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views_admin import (
    ProductAdminViewSet,
    OrderAdminViewSet,
    HomeImageViewSet,
    GalleryImageViewSet,
    ProductMainImageUpload,
    ProductGalleryUpload,
    ProductGalleryDelete,
    OrderStatusUpdate,
    HomeImageReorder,
    GalleryImageReorder,
    AdminCategoryViewSet,  
    AdminStatsView,
    OrderStats,
    LowStockView,
    OrderExportCSVView,
    ContactMessageAdminList,
    ContactMessageAdminDetail,
    ContactMessageStats,
    AdminVisitStatsView,
)

router = DefaultRouter()
router.register(r'admin/products', ProductAdminViewSet, basename='admin-products')
router.register(r'admin/categories', AdminCategoryViewSet, basename='admin-categories')
router.register(r'admin/orders', OrderAdminViewSet, basename='admin-orders')
router.register(r'admin/home-images', HomeImageViewSet, basename='admin-home-images')
router.register(r'admin/gallery-images', GalleryImageViewSet, basename='admin-gallery-images')

urlpatterns = [
    path("admin/orders/export-csv/", OrderExportCSVView.as_view(), name="admin-orders-export-csv"),
    path("", include(router.urls)),
    path("admin/products/<int:pk>/upload-main/", ProductMainImageUpload.as_view()),
    path("admin/products/<int:pk>/gallery/", ProductGalleryUpload.as_view()),
    path("admin/products/gallery/<int:img_id>/delete/", ProductGalleryDelete.as_view()),
    path("admin/orders/<int:pk>/status/", OrderStatusUpdate.as_view()),
    path("admin/home-images/reorder/", HomeImageReorder.as_view()),
    path("admin/orders-stats/", OrderStats.as_view()),
    path("admin/gallery-images/reorder/", GalleryImageReorder.as_view()),
    path("admin/stats/", AdminStatsView.as_view()),
    path("admin/products/low-stock/", LowStockView.as_view()),
    path("contact-messages/", ContactMessageAdminList.as_view(), name="admin-contact-list"),
    path("contact-messages/<int:pk>/", ContactMessageAdminDetail.as_view(), name="admin-contact-detail"),
    path("contact-messages/stats/", ContactMessageStats.as_view(), name="admin-contact-stats"),
    path("api/admin/visit-stats/", AdminVisitStatsView.as_view(), name="admin-visit-stats"),
]


