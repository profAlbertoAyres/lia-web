from django.urls import path

from .views import AreaSwitchView, UnderConstructionView

urlpatterns = [
    path('area/', AreaSwitchView.as_view(), name='area_switch'),
]

# Cada endereço sai daqui quando a tela de verdade for criada no app dela.
UNDER_CONSTRUCTION = {
    'schedule': 'Agenda',
    'payments': 'Mensalidades',
    'my-workout': 'Treino',
    'progress': 'Evolução',
    'notifications': 'Notificações',
}

urlpatterns += [
    path(
        f'{slug}/',
        UnderConstructionView.as_view(title=title),
        name=slug.replace('-', '_'),
    )
    for slug, title in UNDER_CONSTRUCTION.items()
]
