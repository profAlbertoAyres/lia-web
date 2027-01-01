"""Treino guiado: o aluno faz uma série por vez, com descanso entre elas."""
from django.utils.translation import gettext


def get_steps(block):
    """Séries do bloco, na ordem de fazer.

    Exercícios agrupados se alternam: a série 1 de cada um, depois a 2.
    """
    steps = [
        (number, item) for item in block for number in item.set_numbers
    ]
    # A ordenação mantém a ordem dos exercícios dentro da mesma série.
    return sorted(steps, key=lambda step: step[0])


def get_next_step(block):
    """A primeira série ainda não anotada ou None."""
    return next(
        (
            (number, item)
            for number, item in get_steps(block)
            if number not in item.done_sets
        ),
        None,
    )


def get_action(block, number, item, has_other_blocks):
    """Texto do botão que conclui esta série e segundos de descanso depois."""
    steps = get_steps(block)
    pending = [
        step
        for step in steps[steps.index((number, item)) + 1:]
        if step[0] not in step[1].done_sets
    ]
    if not pending:
        rest = item.transition_seconds if has_other_blocks else 0
        return gettext('Concluir exercício'), rest
    # No grupo, o descanso vem só depois do último exercício da volta.
    if pending[0][0] == number:
        return gettext('Ir para o próximo'), 0
    return gettext('Iniciar descanso'), item.rest_seconds
