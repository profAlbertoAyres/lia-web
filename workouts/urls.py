from django.urls import path

from . import views

urlpatterns = [
    path('exercises/', views.ExerciseListView.as_view(), name='exercises'),
    path(
        'exercises/new/',
        views.ExerciseCreateView.as_view(),
        name='exercise_create',
    ),
    path(
        'exercises/<int:pk>/',
        views.ExerciseDetailView.as_view(),
        name='exercise_detail',
    ),
    path(
        'exercises/<int:pk>/edit/',
        views.ExerciseUpdateView.as_view(),
        name='exercise_update',
    ),
]
