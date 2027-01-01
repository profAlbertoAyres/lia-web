from django.urls import path

from . import views

urlpatterns = [
    path('my-gyms/', views.MyGymListView.as_view(), name='my_gyms'),
    path('my-gyms/new/', views.GymRequestView.as_view(), name='gym_request'),
    path('my-gyms/<int:pk>/join/', views.GymJoinView.as_view(), name='gym_join'),
    path(
        'my-gyms/<int:pk>/leave/', views.GymLeaveView.as_view(), name='gym_leave'
    ),
    path('places/', views.PlaceSearchView.as_view(), name='place_search'),
]
