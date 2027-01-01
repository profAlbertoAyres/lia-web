from string import ascii_uppercase

from django.db import transaction
from django.utils.translation import gettext

from .models import PrescribedSet, SheetExercise, WorkoutSheet


def add_sheet(workout):
    """Cria a próxima ficha: Treino A, Treino B e assim por diante."""
    sheets = list(workout.sheets.all())
    names = {sheet.name for sheet in sheets}
    options = ((
        gettext('Treino %(letter)s')
        % {'letter': letter}
    ) for letter in ascii_uppercase)
    return workout.sheets.create(
        name=next(
            (name for name in options if name not in names),
            gettext('Treino %(value)s') % {'value': len(sheets) + 1},
        ),
        order=max((sheet.order for sheet in sheets), default=0) + 1,
    )


@transaction.atomic
def create_workout(workout, source=None):
    """Salva o treino novo com a ficha A ou com a cópia de outro treino."""
    workout.save()
    if source is None:
        add_sheet(workout)
        return
    sheets = source.sheets.prefetch_related('sheet_exercises__prescribed_sets')
    for sheet in sheets:
        new_sheet = WorkoutSheet.objects.create(
            workout=workout, name=sheet.name, order=sheet.order
        )
        for item in sheet.sheet_exercises.all():
            new_item = SheetExercise.objects.create(
                sheet=new_sheet,
                exercise_id=item.exercise_id,
                order=item.order,
                group=item.group,
                rest_seconds=item.rest_seconds,
                notes=item.notes,
            )
            _create_sets(new_item, item.get_sets())


@transaction.atomic
def save_sheet_exercise(item, set_count, stages):
    """Salva o exercício com a quantidade de séries e as etapas informadas.

    Se as etapas não mudaram, as séries já ajustadas uma a uma são mantidas.
    """
    if item.pk is None:
        last = item.sheet.sheet_exercises.last()
        item.order = last.order + 1 if last else 1
        sets = []
    else:
        sets = item.get_sets()
    item.save()
    if sets and sets[0] == stages:
        sets = sets[:set_count] + [sets[-1]] * (set_count - len(sets))
    else:
        sets = [stages] * set_count
    replace_sets(item, sets)


@transaction.atomic
def add_exercises(sheet, exercises, set_count, targets):
    """Põe os exercícios no fim da ficha, todos com as mesmas séries.

    `targets` traz a meta de cada medida. A carga e o descanso de cada um
    são ajustados depois.
    """
    for exercise in exercises:
        save_sheet_exercise(
            SheetExercise(sheet=sheet, exercise=exercise),
            set_count,
            [(targets[exercise.measure], None)],
        )


@transaction.atomic
def replace_sets(item, sets):
    PrescribedSet.objects.filter(sheet_exercise=item).delete()
    _create_sets(item, sets)


def _create_sets(item, sets):
    PrescribedSet.objects.bulk_create(
        PrescribedSet(
            sheet_exercise=item,
            set_number=set_number,
            stage=stage_number,
            target=target,
            load=load,
        )
        for set_number, stages in enumerate(sets, 1)
        for stage_number, (target, load) in enumerate(stages, 1)
    )


def get_blocks(items):
    """Divide os exercícios em blocos: um sozinho ou um grupo em sequência."""
    blocks = []
    for item in items:
        if blocks and item.group and blocks[-1][-1].group == item.group:
            blocks[-1].append(item)
        else:
            blocks.append([item])
    return blocks


@transaction.atomic
def move_sheet_exercise(item, step):
    """Sobe (-1) ou desce (1). Na ponta do grupo, move o grupo inteiro."""
    blocks, block_index, index = _locate(item)
    block = blocks[block_index]
    if 0 <= index + step < len(block):
        block.insert(index + step, block.pop(index))
    elif 0 <= block_index + step < len(blocks):
        blocks.insert(block_index + step, blocks.pop(block_index))
    _save_blocks(blocks)


@transaction.atomic
def toggle_group(item):
    """Junta o exercício ao de cima ou, se já estiver junto, separa."""
    blocks, block_index, index = _locate(item)
    block = blocks[block_index]
    if index:
        blocks[block_index:block_index + 1] = [block[:index], block[index:]]
    elif block_index:
        blocks[block_index - 1:block_index + 1] = [
            blocks[block_index - 1] + block
        ]
    _save_blocks(blocks)


@transaction.atomic
def delete_sheet_exercise(item):
    sheet = item.sheet
    item.delete()
    _save_blocks(get_blocks(sheet.sheet_exercises.all()))


def _locate(item):
    blocks = get_blocks(item.sheet.sheet_exercises.all())
    for block_index, block in enumerate(blocks):
        if item in block:
            return blocks, block_index, block.index(item)
    raise SheetExercise.DoesNotExist


def _save_blocks(blocks):
    """Regrava a ordem. Quem ficou sozinho deixa de ter grupo."""
    items = []
    for group, block in enumerate(blocks, 1):
        for item in block:
            item.order = len(items) + 1
            item.group = group if len(block) > 1 else None
            items.append(item)
    SheetExercise.objects.bulk_update(items, ['order', 'group'])
