# backend/accounts/views.py
from django.contrib.auth import authenticate, login, logout, get_user_model
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from .serializers import RegisterSerializer
from shop.utils import merge_guest_cart_to_user
import logging
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from rest_framework import permissions, status

User = get_user_model()
# ===== Recuperar contraseña por email =====

class PasswordResetRequestView(APIView):
    """
    Recibe un email y envía un link de recuperación.
    POST /api/auth/password-reset/
    body: { "email": "usuario@correo.com" }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return Response({"detail": "email_required"}, status=status.HTTP_400_BAD_REQUEST)

        User = get_user_model()
        try:
            user = User.objects.get(email__iexact=email, is_active=True)
        except User.DoesNotExist:
            # No filtramos si existe o no: siempre respondemos OK por seguridad
            return Response({"detail": "ok"}, status=status.HTTP_200_OK)

        token_generator = PasswordResetTokenGenerator()
        token = token_generator.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        frontend = getattr(settings, "FRONTEND_URL", "http://127.0.0.1:5173").rstrip("/")
        # Ruta del frontend donde estará el formulario de nueva contraseña
        reset_link = f"{frontend}/recuperar-clave/nueva?uid={uid}&token={token}"

        subject = "Restablecer contraseña - Cocinas Appel"
        message = (
            "Hola,\n\n"
            "Recibimos una solicitud para restablecer tu contraseña en Cocinas Appel.\n"
            "Para elegir una nueva contraseña, haz clic en el siguiente enlace:\n\n"
            f"{reset_link}\n\n"
            "Si tú no hiciste esta solicitud, puedes ignorar este correo.\n\n"
            "Saludos,\nCocinas Appel"
        )

        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@example.com"),
            recipient_list=[user.email],
            fail_silently=True,
        )

        return Response({"detail": "ok"}, status=status.HTTP_200_OK)


class PasswordResetConfirmView(APIView):
    """
    Cambia la contraseña usando uid + token del email.
    POST /api/auth/password-reset/confirm/
    body: { "uid": "...", "token": "...", "new_password1": "...", "new_password2": "..." }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        uidb64 = request.data.get("uid")
        token = request.data.get("token")
        pw1 = request.data.get("new_password1")
        pw2 = request.data.get("new_password2")

        if not (uidb64 and token and pw1 and pw2):
            return Response({"detail": "missing_data"}, status=status.HTTP_400_BAD_REQUEST)

        if pw1 != pw2:
            return Response({"detail": "password_mismatch"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            User = get_user_model()
            user = User.objects.get(pk=uid, is_active=True)
        except Exception:
            return Response({"detail": "invalid_link"}, status=status.HTTP_400_BAD_REQUEST)

        token_generator = PasswordResetTokenGenerator()
        if not token_generator.check_token(user, token):
            return Response({"detail": "invalid_or_expired"}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(pw1)
        user.save()

        return Response({"detail": "password_reset_ok"}, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    """
    Cambiar contraseña del usuario logueado.
    POST /api/auth/change-password/
    body:
      {
        "old_password": "...",
        "new_password1": "...",
        "new_password2": "..."
      }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        old_password = request.data.get("old_password") or ""
        new_password1 = request.data.get("new_password1") or ""
        new_password2 = request.data.get("new_password2") or ""

        # Validar antigua
        if not user.check_password(old_password):
            return Response(
                {"detail": "La contraseña actual no es correcta."},
                status=400,
            )

        # Validar coincidencia
        if new_password1 != new_password2:
            return Response(
                {"detail": "Las contraseñas nuevas no coinciden."},
                status=400,
            )

        # Validar con las reglas de Django
        try:
            validate_password(new_password1, user=user)
        except DjangoValidationError as e:
            return Response(
                {"detail": "La nueva contraseña no es válida.", "errors": e.messages},
                status=400,
            )

        # Guardar
        user.set_password(new_password1)
        user.save(update_fields=["password"])

        return Response({"detail": "Contraseña actualizada correctamente."})

class Ping(APIView):
    def get(self, request):
        return Response({"message": "pong"})

@method_decorator(ensure_csrf_cookie, name='dispatch')
class Csrf(APIView):
    def get(self, request):
        return Response({"detail": "ok"})

class Register(APIView):
    permission_classes = [AllowAny]  # público, pero CSRF sigue aplicando
    def post(self, request):
        s = RegisterSerializer(data=request.data)
        if not s.is_valid():
            return Response(s.errors, status=400)
        user = s.save()
        login(request, user)  # auto-login tras registrar
        return Response({"detail": "registered", "username": user.username}, status=201)

logger = logging.getLogger(__name__)

class Login(APIView):
    def post(self, request):
        data = request.data or {}
        username = data.get("username")
        password = data.get("password")

        if not username or not password:
            return Response({"detail": "missing_fields"}, status=400)

        user = authenticate(request, username=username, password=password)
        if not user:
            return Response({"detail": "invalid_credentials"}, status=400)

        login(request, user)

        # <-- FUSIÓN DE CARRITO INVITADO -> USUARIO
        try:
            merged = merge_guest_cart_to_user(request, user)
            # Si quieres devolver info del merge, descomenta:
            # return Response({"detail": "logged", **merged})
        except Exception as e:
            logger.exception("Cart merge failed: %s", e)

        return Response({"detail": "logged"})

class Logout(APIView):
    def post(self, request):
        logout(request)
        return Response({"detail": "logged_out"})

class Me(APIView):
    def get(self, request):
        if request.user.is_authenticated:
            return Response({
                "authenticated": True,
                "username": request.user.username,
                "email": request.user.email,
                "is_staff": request.user.is_staff,  
            })
        return Response({"authenticated": False})


