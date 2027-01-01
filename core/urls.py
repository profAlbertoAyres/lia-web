from django.urls import path

from .views import AreaSwitchView

urlpatterns = [
    path('area/', AreaSwitchView.as_view(), name='area_switch'),
]
