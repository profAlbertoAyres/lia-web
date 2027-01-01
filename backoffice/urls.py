from django.urls import path

from . import views

app_name = 'backoffice'

urlpatterns = [
    path('teachers/', views.TeacherListView.as_view(), name='teacher_list'),
    path(
        'teachers/new/',
        views.TeacherCreateView.as_view(),
        name='teacher_create',
    ),
    path(
        'teachers/<int:pk>/',
        views.TeacherDetailView.as_view(),
        name='teacher_detail',
    ),
    path(
        'teachers/<int:pk>/edit/',
        views.TeacherUpdateView.as_view(),
        name='teacher_update',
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
    path(
        'muscle-groups/',
        views.MuscleGroupListView.as_view(),
        name='muscle_group_list',
    ),
    path(
        'muscle-groups/new/',
        views.MuscleGroupCreateView.as_view(),
        name='muscle_group_create',
    ),
    path(
        'muscle-groups/<int:pk>/',
        views.MuscleGroupUpdateView.as_view(),
        name='muscle_group_update',
    ),
    path(
        'exercises/',
        views.ExerciseListView.as_view(),
        name='exercise_list',
    ),
    path(
        'exercises/new/',
        views.ExerciseCreateView.as_view(),
        name='exercise_create',
    ),
    path(
        'exercises/<int:pk>/',
        views.ExerciseUpdateView.as_view(),
        name='exercise_update',
    ),
]
