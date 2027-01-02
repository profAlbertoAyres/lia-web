from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = 'website'

urlpatterns = [
    path('', views.HomeView.as_view(), name='home'),
    path('teachers/', views.TeacherListView.as_view(), name='teachers'),
    path(
        'about/',
        TemplateView.as_view(template_name='website/about.html'),
        name='about',
    ),
    path(
        'plans/',
        TemplateView.as_view(template_name='website/plans.html'),
        name='plans',
    ),
    path(
        'contact/',
        TemplateView.as_view(template_name='website/contact.html'),
        name='contact',
    ),
    path(
        'terms/',
        TemplateView.as_view(template_name='website/terms.html'),
        name='terms',
    ),
    path(
        'privacy/',
        TemplateView.as_view(template_name='website/privacy.html'),
        name='privacy',
    ),
]
