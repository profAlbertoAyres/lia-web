from django.urls import path

from .views import AreaSwitchView, UnderConstructionView

urlpatterns = [
    path('area/', AreaSwitchView.as_view(), name='area_switch'),
]

# Cada endereço sai daqui quando a tela de verdade for criada no app dela.
UNDER_CONSTRUCTION = {
    'students': 'Alunos',
    'workouts': 'Treinos',
    'schedule': 'Agenda',
    'payments': 'Mensalidades',
    'exercises': 'Exercícios',
    'my-workout': 'Treino',
    'progress': 'Evolução',
}

urlpatterns += [
    path(
        f'{slug}/',
        UnderConstructionView.as_view(title=title),
        name=slug.replace('-', '_'),
    )
    for slug, title in UNDER_CONSTRUCTION.items()
]
