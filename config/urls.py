"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LoginView
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from accounts.forms import LoginForm
from backoffice.payment_views import MySubscriptionView

urlpatterns = [
    path('', include('website.urls')),
    path('', include('core.urls')),
    path('', include('accounts.urls')),
    path('', include('workouts.urls')),
    path('', include('scheduling.urls')),
    path('', include('billing.urls')),
    path('', include('gyms.urls')),
    path('', include('showcase.urls')),
    path('', include('assessments.urls')),
    path('', include('notifications.urls')),
    path(
        'accounts/login/',
        LoginView.as_view(
            authentication_form=LoginForm,
            extra_context={'google_enabled': bool(settings.GOOGLE_CLIENT_ID)},
        ),
        name='login',
    ),
    path('accounts/', include('django.contrib.auth.urls')),
    path(
        'subscription/',
        MySubscriptionView.as_view(),
        name='my_subscription',
    ),
    path('backoffice/', include('backoffice.urls')),
    path('admin/', admin.site.urls),
    # Textos do JavaScript, no idioma da tela.
    path(
        'jsi18n/',
        JavaScriptCatalog.as_view(packages=['core']),
        name='javascript-catalog',
    ),
    # Só funciona com DEBUG; em produção, o servidor web entrega os arquivos.
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]
