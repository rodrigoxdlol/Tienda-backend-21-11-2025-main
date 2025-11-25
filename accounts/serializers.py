# backend/accounts/serializers.py
from django.contrib.auth import get_user_model, password_validation
from rest_framework import serializers

User = get_user_model()

class RegisterSerializer(serializers.Serializer):
    username  = serializers.CharField(max_length=150)
    email     = serializers.EmailField()
    password  = serializers.CharField(write_only=True, trim_whitespace=False)
    password2 = serializers.CharField(write_only=True, trim_whitespace=False)
    recaptcha_token = serializers.CharField(write_only=True, required=False)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("username_taken")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("email_taken")
        return value

    def validate(self, data):
        # Validación de reCAPTCHA
        recaptcha_token = data.pop("recaptcha_token", None)
        
        if recaptcha_token:
            import requests
            from django.conf import settings
            
            secret_key = getattr(settings, "RECAPTCHA_SECRET_KEY", None)
            if secret_key:
                response = requests.post(
                    "https://www.google.com/recaptcha/api/siteverify",
                    data={
                        "secret": secret_key,
                        "response": recaptcha_token
                    }
                )
                result = response.json()
                if not result.get("success"):
                    raise serializers.ValidationError({"recaptcha_token": "Invalid CAPTCHA. Please try again."})
        else:
            # Si es obligatorio, descomentar:
            # raise serializers.ValidationError({"recaptcha_token": "CAPTCHA verification is required."})
            pass
        
        # Validación de contraseñas
        if data["password"] != data["password2"]:
            raise serializers.ValidationError({"password2": "password_mismatch"})
        # Reglas de seguridad de Django (fuerza mínima, etc.)
        password_validation.validate_password(data["password"])
        return data

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
        )
        return user


class AdminUserSerializer(serializers.ModelSerializer):
    # Campo opcional, solo escritura
    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        trim_whitespace=False,
    )

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "is_active",
            "is_staff",
            "is_superuser",
            "date_joined",
            "last_login",
            "password",     
        ]
        read_only_fields = ["id", "date_joined", "last_login"]

    def create(self, validated_data):
        password = validated_data.pop("password", None)

        # creamos el usuario con el resto de campos
        user = User(**validated_data)

        if password:
            # AQUÍ se encripta
            user.set_password(password)
        else:
            # si no se envía password, queda sin contraseña usable
            user.set_unusable_password()

        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)

        # actualizar resto de campos
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        # si viene password nueva, se encripta
        if password:
            instance.set_password(password)

        instance.save()
        return instance


