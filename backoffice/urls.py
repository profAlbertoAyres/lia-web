from django.urls import path

from . import views

app_name = 'backoffice'

urlpatterns = [
    path('teachers/', views.TeacherListView.as_view(), name='teacher_list'),
    path(
        'teachers/<int:pk>/',
        views.TeacherDetailView.as_view(),
        name='teacher_detail',
    ),
    path(
        'teachers/<int:pk>/approve/',
        views.TeacherApproveView.as_view(),
        name='teacher_approve',
    ),
    path(
        'teachers/<int:pk>/reject/',
        views.TeacherRejectView.as_view(),
        name='teacher_reject',
    ),
    path(
        'teachers/<int:pk>/subdomain/',
        views.TeacherSubdomainView.as_view(),
        name='teacher_subdomain',
    ),
    path(
        'teachers/<int:pk>/resend-link/',
        views.TeacherResendLinkView.as_view(),
        name='teacher_resend_link',
    ),
    path('modalities/', views.ModalityListView.as_view(), name='modality_list'),
    path(
        'modalities/new/',
        views.ModalityCreateView.as_view(),
        name='modality_create',
    ),
    path(
        'modalities/<int:pk>/',
        views.ModalityUpdateView.as_view(),
        name='modality_update',
    ),
]
