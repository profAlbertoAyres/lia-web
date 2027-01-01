"""Montagem do treino: telas iguais para o professor e para o aluno.

Quem herda confere o acesso e informa, em `get_workouts()`, os treinos que a
pessoa pode mudar.
"""
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import gettext, ngettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    DeleteView,
    DetailView,
    FormView,
    UpdateView,
    View,
)

from .forms import (
    SheetExerciseForm,
    SheetExercisesAddForm,
    WorkoutSheetForm,
    build_stage_formset,
)
from .models import SheetExercise, WorkoutSheet
from .services import (
    add_exercises,
    add_sheet,
    delete_sheet_exercise,
    get_blocks,
    move_sheet_exercise,
    replace_sets,
    save_sheet_exercise,
    toggle_group,
)


class BuildMixin:
    """Busca sempre a partir de `get_workouts()`."""

    # Começo dos nomes dos endereços; as telas também usam.
    url_prefix = ''

    def get_workouts(self):
        raise NotImplementedError

    def get_url(self, name, *args):
        return reverse(f'{self.url_prefix}{name}', args=args)

    def get_sheets(self):
        return WorkoutSheet.objects.filter(
            workout__in=self.get_workouts()
        ).select_related('workout__link__student__user')

    def get_sheet_exercises(self):
        return SheetExercise.objects.filter(
            sheet__workout__in=self.get_workouts()
        ).select_related('sheet__workout', 'exercise')


class WorkoutDetailView(BuildMixin, DetailView):
    template_name = 'workouts/workout_detail.html'
    context_object_name = 'workout'

    def get_queryset(self):
        return self.get_workouts()

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            sheets=self.object.sheets.annotate(
                exercise_count=Count('sheet_exercises')
            ),
            **kwargs,
        )


class ConfirmDeleteView(BuildMixin, SuccessMessageMixin, DeleteView):
    template_name = 'workouts/confirm_delete.html'
    context_object_name = 'item'

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=self.title, cancel_url=self.get_cancel_url(), **kwargs
        )


class WorkoutDeleteView(ConfirmDeleteView):
    title = _('Excluir treino')
    success_message = _('Treino excluído.')

    def get_queryset(self):
        return self.get_workouts()

    def get_cancel_url(self):
        return self.get_url('workout_detail', self.object.pk)


class SheetCreateView(BuildMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        sheet = add_sheet(get_object_or_404(self.get_workouts(), pk=pk))
        messages.success(
            request, gettext('%(name)s criado.') % {'name': sheet.name}
        )
        return redirect(self.get_url('sheet_detail', sheet.pk))


class SheetDetailView(BuildMixin, DetailView):
    template_name = 'workouts/sheet_detail.html'
    context_object_name = 'sheet'

    def get_queryset(self):
        return self.get_sheets()

    def get_context_data(self, **kwargs):
        items = self.object.sheet_exercises.select_related(
            'exercise'
        ).prefetch_related('prescribed_sets')
        blocks = get_blocks(items)
        return super().get_context_data(
            blocks=blocks,
            first_item=blocks[0][0] if blocks else None,
            last_item=blocks[-1][-1] if blocks else None,
            **kwargs,
        )


class SheetUpdateView(BuildMixin, SuccessMessageMixin, UpdateView):
    form_class = WorkoutSheetForm
    template_name = 'workouts/sheet_form.html'
    context_object_name = 'sheet'
    success_message = _('Ficha salva.')

    def get_queryset(self):
        return self.get_sheets()

    def get_success_url(self):
        return self.get_url('sheet_detail', self.object.pk)


class SheetDeleteView(ConfirmDeleteView):
    title = _('Excluir ficha')
    success_message = _('Ficha excluída.')

    def get_queryset(self):
        return self.get_sheets()

    def get_cancel_url(self):
        return self.get_url('sheet_detail', self.object.pk)

    def get_success_url(self):
        return self.get_url('workout_detail', self.object.workout_id)


class SheetExercisesAddView(BuildMixin, FormView):
    """Escolha dos exercícios que entram na ficha."""

    form_class = SheetExercisesAddForm
    template_name = 'workouts/sheet_exercises_add.html'

    @cached_property
    def sheet(self):
        return get_object_or_404(self.get_sheets(), pk=self.kwargs['pk'])

    def get_context_data(self, **kwargs):
        return super().get_context_data(sheet=self.sheet, **kwargs)

    def form_valid(self, form):
        items = form.get_items()
        add_exercises(self.sheet, items)
        count = len(items)
        messages.success(
            self.request,
            ngettext(
                '%(count)s exercício adicionado.',
                '%(count)s exercícios adicionados.',
                count,
            )
            % {'count': count},
        )
        return redirect(self.get_url('sheet_detail', self.sheet.pk))


class SheetExerciseUpdateView(BuildMixin, View):
    """Séries, descanso e observação do exercício na ficha."""

    def get_item(self):
        return get_object_or_404(
            self.get_sheet_exercises(), pk=self.kwargs['pk']
        )

    def get(self, request, **kwargs):
        item = self.get_item()
        sets = item.get_sets()
        form = SheetExerciseForm(instance=item, initial={'sets': len(sets)})
        return self.render_forms(form, self.build_stages(item, sets[0]))

    def post(self, request, **kwargs):
        item = self.get_item()
        form = SheetExerciseForm(request.POST, instance=item)
        stages = self.build_stages(item, [], request.POST)
        # Valida os dois para mostrar todos os erros de uma vez.
        if not all([form.is_valid(), stages.is_valid()]):
            return self.render_forms(form, stages)
        save_sheet_exercise(
            form.save(commit=False),
            form.cleaned_data['sets'],
            stages.get_stages(),
        )
        if 'adjust' in request.POST:
            return redirect(self.get_url('sheet_exercise_sets', item.pk))
        messages.success(request, gettext('Exercício salvo na ficha.'))
        return redirect(self.get_url('sheet_detail', item.sheet_id))

    def build_stages(self, item, stages, data=None):
        return build_stage_formset(
            item.exercise.get_measure_display(), stages, 'stages', data
        )

    def render_forms(self, form, stages):
        item = form.instance
        sets = item.get_sets()
        return render(
            self.request,
            'workouts/sheet_exercise_form.html',
            {
                'view': self,
                'item': item,
                'form': form,
                'stages': stages,
                'has_different_sets': any(row != sets[0] for row in sets),
            },
        )


class SheetExerciseSetsView(BuildMixin, View):
    """Ajuste de cada série, quando elas não são iguais."""

    def get(self, request, pk):
        return self.render_sets(self.get_item(pk))

    def post(self, request, pk):
        item = self.get_item(pk)
        formsets = self.build_formsets(item, request.POST)
        if not all([formset.is_valid() for formset in formsets]):
            return self.render_sets(item, formsets)
        replace_sets(item, [formset.get_stages() for formset in formsets])
        messages.success(request, gettext('Séries salvas.'))
        return redirect(self.get_url('sheet_detail', item.sheet_id))

    def get_item(self, pk):
        return get_object_or_404(self.get_sheet_exercises(), pk=pk)

    def build_formsets(self, item, data=None):
        return [
            build_stage_formset(
                item.exercise.get_measure_display(),
                [] if data else stages,
                f'set{number}',
                data,
            )
            for number, stages in enumerate(item.get_sets(), 1)
        ]

    def render_sets(self, item, formsets=None):
        return render(
            self.request,
            'workouts/sheet_exercise_sets.html',
            {
                'view': self,
                'item': item,
                'formsets': formsets or self.build_formsets(item),
            },
        )


class SheetExerciseArrangeView(BuildMixin, View):
    """Muda a posição do exercício ou o junta ao de cima."""

    http_method_names = ['post']

    def post(self, request, pk, action):
        item = get_object_or_404(self.get_sheet_exercises(), pk=pk)
        if action == 'group':
            toggle_group(item)
        elif action in ('up', 'down'):
            move_sheet_exercise(item, -1 if action == 'up' else 1)
        else:
            raise Http404
        return redirect(self.get_url('sheet_detail', item.sheet_id))


class SheetExerciseDeleteView(ConfirmDeleteView):
    title = _('Tirar exercício da ficha')
    success_message = _('Exercício tirado da ficha.')

    def get_queryset(self):
        return self.get_sheet_exercises()

    def get_cancel_url(self):
        return self.get_url('sheet_exercise_update', self.object.pk)

    def get_success_url(self):
        return self.get_url('sheet_detail', self.object.sheet_id)

    def form_valid(self, form):
        success_url = self.get_success_url()
        delete_sheet_exercise(self.object)
        messages.success(self.request, self.success_message)
        return redirect(success_url)
