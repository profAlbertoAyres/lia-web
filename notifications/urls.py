from django.urls import path

from . import views

urlpatterns = [
    path(
        'notifications/',
        views.NotificationListView.as_view(),
        name='notifications',
    ),
    path(
        'notifications/<int:pk>/open/',
        views.NotificationOpenView.as_view(),
        name='notification_open',
    ),
    path(
        'notifications/read-all/',
        views.NotificationReadAllView.as_view(),
        name='notification_read_all',
    ),
]
