from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from .models import HomeImage, GalleryImage
from .serializers import HomeImageSerializer, GalleryImageSerializer, HomeImageSerializer, GalleryImageSerializer, ContactMessageSerializer
from django.core.mail import send_mail
from django.conf import settings
from rest_framework import status
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.generics import ListAPIView
from .throttles import ContactAnonThrottle  

class HomeImageList(APIView):
    permission_classes = [AllowAny]
    def get(self, request):
        qs = HomeImage.objects.filter(is_active=True).order_by("order","-created_at")
        ser = HomeImageSerializer(qs, many=True, context={"request": request})
        return Response(ser.data)

class GalleryImageList(APIView):
    permission_classes = [AllowAny]
    def get(self, request):
        qs = GalleryImage.objects.filter(is_active=True).order_by("order","-created_at")
        ser = GalleryImageSerializer(qs, many=True, context={"request": request})
        return Response(ser.data)

@method_decorator(csrf_exempt, name="dispatch")
class ContactSubmit(APIView):
    """
    Formulario de contacto público.

    Protecciones:
    - AllowAny: cualquiera puede enviar mensaje
    - csrf_exempt + authentication_classes = []: igual que antes, no rompemos tu front
    - throttle_classes: limita el spam (p.ej. 5/min por IP, según tu configuración)
    """
    permission_classes = [AllowAny]
    authentication_classes: list = []            # sin auth (igual que lo tenías)
    throttle_classes = [ContactAnonThrottle]     # 👈 ANTI-SPAM

    def post(self, request, *args, **kwargs):
        serializer = ContactMessageSerializer(
            data=request.data,
            context={"request": request},  # para IP u otras cosas en el futuro
        )
        if serializer.is_valid():
            serializer.save()
            return Response({"ok": True}, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)