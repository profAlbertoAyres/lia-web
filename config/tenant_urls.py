"""Endereços disponíveis no subdomínio de cada professor."""
from django.conf import settings
from django.conf.urls.static import static
from django.urls import path

from accounts.views import TeacherPageView

urlpatterns = [
    path('', TeacherPageView.as_view(), name='teacher_page'),
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]
