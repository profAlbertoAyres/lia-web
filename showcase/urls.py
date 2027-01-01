from django.urls import path

from . import views

urlpatterns = [
    path(
        'my-page/photos/', views.PhotoListView.as_view(), name='my_page_photos'
    ),
    path(
        'my-page/photos/new/',
        views.PhotoCreateView.as_view(),
        name='page_photo_create',
    ),
    path(
        'my-page/photos/<int:pk>/',
        views.PhotoUpdateView.as_view(),
        name='page_photo_update',
    ),
    path(
        'my-page/photos/<int:pk>/delete/',
        views.PhotoDeleteView.as_view(),
        name='page_photo_delete',
    ),
    path(
        'my-page/videos/', views.VideoListView.as_view(), name='my_page_videos'
    ),
    path(
        'my-page/videos/new/',
        views.VideoCreateView.as_view(),
        name='page_video_create',
    ),
    path(
        'my-page/videos/<int:pk>/',
        views.VideoUpdateView.as_view(),
        name='page_video_update',
    ),
    path(
        'my-page/videos/<int:pk>/delete/',
        views.VideoDeleteView.as_view(),
        name='page_video_delete',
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
