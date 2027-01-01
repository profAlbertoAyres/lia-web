from django.urls import path

from . import views

urlpatterns = [
    path('my-page/media/', views.MediaView.as_view(), name='my_page_media'),
    path(
        'my-page/media/photo/new/',
        views.PhotoCreateView.as_view(),
        name='page_photo_create',
    ),
    path(
        'my-page/media/video/new/',
        views.VideoCreateView.as_view(),
        name='page_video_create',
    ),
    path(
        'my-page/media/<str:kind>/<int:pk>/delete/',
        views.MediaDeleteView.as_view(),
        name='page_media_delete',
    ),
    path('my-page/plans/', views.PlanListView.as_view(), name='my_page_plans'),
    path(
        'my-page/plans/new/', views.PlanCreateView.as_view(), name='plan_create'
    ),
    path(
        'my-page/plans/<int:pk>/',
        views.PlanUpdateView.as_view(),
        name='plan_update',
    ),
    path(
        'my-page/plans/<int:pk>/delete/',
        views.PlanDeleteView.as_view(),
        name='plan_delete',
    ),
    path(
        'my-page/theme/',
        views.PageThemeView.as_view(),
        name='my_page_theme',
    ),
    path(
        'my-page/whatsapp/',
        views.WhatsappView.as_view(),
        name='my_page_whatsapp',
    ),
    path(
        'messages/',
        views.ContactMessageListView.as_view(),
        name='contact_messages',
    ),
    path(
        'messages/<int:pk>/read/',
        views.ContactMessageReadView.as_view(),
        name='contact_message_read',
    ),
]
