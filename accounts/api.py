"""Entrada e saída do aplicativo. As regras são as do site."""

from django.contrib.auth import authenticate
from django.utils.translation import gettext
from knox.models import get_token_model
from knox.views import LoginView
from rest_framework import serializers
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.permissions import AllowAny

from .models import User
from .services import count_wrong_password, is_login_blocked


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'name', 'email']


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)
    device = serializers.CharField(max_length=100)


class AppLoginView(LoginView):
    """Cria uma conexão por aparelho. O limite de senhas é o do site."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request, format=None):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.login_data = serializer.validated_data
        email = self.login_data['email']
        if is_login_blocked(email, request):
            raise Throttled(
                detail=gettext(
                    'Houve muitas senhas erradas em pouco tempo. '
                    'Tente de novo daqui a uma hora.'
                )
            )
        user = authenticate(
            request, username=email, password=self.login_data['password']
        )
        if user is None:
            count_wrong_password(email, request)
            raise ValidationError(
                {'detail': gettext('E-mail ou senha incorretos.')}
            )
        request.user = user
        return super().post(request)

    def create_token(self):
        return get_token_model().objects.create(
            user=self.request.user, device=self.login_data['device']
        )
