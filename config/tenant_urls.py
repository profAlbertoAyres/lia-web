"""Endereços disponíveis no subdomínio de cada professor."""
from django.conf import settings
from django.conf.urls.static import static
from django.urls import path
from django.views.i18n import JavaScriptCatalog

from accounts.views import (
    StudentSignupDoneView,
    StudentSignupView,
    TeacherPageView,
)
from showcase.views import ContactDoneView, ContactView

urlpatterns = [
    path('', TeacherPageView.as_view(), name='teacher_page'),
    path('signup/', StudentSignupView.as_view(), name='student_signup'),
    path(
        'signup/done/',
        StudentSignupDoneView.as_view(),
        name='student_signup_done',
    ),
    path('message/', ContactView.as_view(), name='contact'),
    path('message/done/', ContactDoneView.as_view(), name='contact_done'),
    path(
        'jsi18n/',
        JavaScriptCatalog.as_view(packages=['core']),
        name='javascript-catalog',
    ),
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]
