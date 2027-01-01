from django.urls import path

from . import views

urlpatterns = [
    path('my-page/gyms/', views.MyGymListView.as_view(), name='my_gyms'),
    path('my-page/gyms/new/', views.GymRequestView.as_view(), name='gym_request'),
    path('my-page/gyms/<int:pk>/join/', views.GymJoinView.as_view(), name='gym_join'),
    path(
        'my-page/gyms/<int:pk>/leave/', views.GymLeaveView.as_view(), name='gym_leave'
    ),
    path('places/', views.PlaceSearchView.as_view(), name='place_search'),
]
