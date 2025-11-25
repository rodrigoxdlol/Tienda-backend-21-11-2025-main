# shop/throttles.py
from rest_framework.throttling import SimpleRateThrottle, AnonRateThrottle, UserRateThrottle

class ChatbotAnonThrottle(SimpleRateThrottle):
    scope = 'chatbot_anon'

    def get_cache_key(self, request, view):
        # Usuarios no autenticados: usar IP
        if request.user.is_authenticated:
            return None
        return self.get_ident(request)


class ChatbotUserThrottle(SimpleRateThrottle):
    scope = 'chatbot_user'

    def get_cache_key(self, request, view):
        # Usuarios autenticados: usar ID de usuario
        if not request.user.is_authenticated:
            return None
        return f"chatbot_user_{request.user.id}"


class ContactAnonThrottle(SimpleRateThrottle):
    scope = 'contact_anon'

    def get_cache_key(self, request, view):
        if request.user.is_authenticated:
            return None
        return self.get_ident(request)


class ContactUserThrottle(SimpleRateThrottle):
    scope = 'contact_user'

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return f"contact_user_{request.user.id}"


class ChatbotAnonThrottle(AnonRateThrottle):
    """
    Límite para el chatbot público.
    Scope configurado en REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['chatbot']
    """
    scope = "chatbot"


class ContactAnonThrottle(AnonRateThrottle):
    """
    Límite para el formulario de contacto público.
    Scope: 'contact_form'
    """
    scope = "contact_form"

class ContactAnonThrottle(AnonRateThrottle):
    scope = "contact"