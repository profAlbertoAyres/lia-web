"""Frase do rodapé das telas internas: uma para cada dia da semana."""
from django.utils import timezone

PHRASES = [
    'Segunda é dia de dar o primeiro passo.',
    'Constância vale mais que pressa.',
    'Metade da semana, movimento inteiro.',
    'Cada série conta.',
    'Feche a semana em movimento.',
    'Sábado também é dia de se mexer.',
    'Descansar também faz parte do treino.',
]


def get_daily_phrase():
    return PHRASES[timezone.localdate().weekday()]
