"""Endereços da API do aplicativo.

Aplicativo instalado depende deles: mudança que quebra vai para /api/v2/.
"""

from django.urls import path
from knox.views import LogoutView

from accounts.api import AppLoginView

urlpatterns = [
    path('login/', AppLoginView.as_view(), name='api_login'),
    path('logout/', LogoutView.as_view(), name='api_logout'),
]
