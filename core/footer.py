"""Frase do rodapé das telas internas: uma para cada dia da semana."""
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

PHRASES = [
    _('Segunda é dia de dar o primeiro passo.'),
    _('Constância vale mais que pressa.'),
    _('Metade da semana, movimento inteiro.'),
    _('Cada série conta.'),
    _('Feche a semana em movimento.'),
    _('Sábado também é dia de se mexer.'),
    _('Descansar também faz parte do treino.'),
]


def get_daily_phrase():
    return PHRASES[timezone.localdate().weekday()]
