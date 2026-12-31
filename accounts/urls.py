from django.urls import path
from django.views.generic import TemplateView

from . import views

urlpatterns = [
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path(
        'teachers/signup/',
        views.TeacherSignupView.as_view(),
        name='teacher_signup',
    ),
    path(
        'teachers/signup/done/',
        TemplateView.as_view(template_name='accounts/teacher_signup_done.html'),
        name='teacher_signup_done',
    ),
    path(
        'teachers/request/',
        views.TeacherRequestView.as_view(),
        name='teacher_request',
    ),
    path(
        'students/choose-teacher/',
        views.TeacherChoiceView.as_view(),
        name='teacher_choice',
    ),
    path(
        'accounts/create-password/<uidb64>/<token>/',
        views.PasswordCreateView.as_view(),
        name='password_create',
    ),
    path('profile/', views.ProfileEditView.as_view(), name='profile_edit'),
]
