from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.functional import cached_property
from django.utils.translation import gettext, ngettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    FormView,
    ListView,
    UpdateView,
    View,
)

from core.mixins import TeacherRequiredMixin
from core.text import matches
from core.views import RecordSearchView

from .forms import (
    ExerciseFilterForm,
    ExerciseForm,
    SheetExerciseForm,
    SheetExercisesAddForm,
    WorkoutCreateForm,
    WorkoutForm,
    WorkoutSheetForm,
    WorkoutTemplateCreateForm,
    WorkoutTemplateForm,
    build_stage_formset,
)
from .models import Exercise, SheetExercise, Workout, WorkoutSheet
from .services import (
    add_exercises,
    add_sheet,
    create_workout,
    delete_sheet_exercise,
    get_blocks,
    move_sheet_exercise,
    replace_sets,
    save_sheet_exercise,
    toggle_group,
)


class ExerciseFilterMixin:
    """Lista de exercícios com busca por nome e filtro por grupo."""

    context_object_name = 'exercises'
    paginate_by = 20

    def get_queryset(self):
        self.filter_form = ExerciseFilterForm(self.request.GET)
        return self.filter_form.filter(
            super().get_queryset().select_related('muscle_group')
        )

    def get_context_data(self, **kwargs):
        params = self.request.GET.copy()
        params.pop('page', None)
        return super().get_context_data(
            filter_form=self.filter_form,
            is_filtered=any(self.filter_form.cleaned_data.values()),
            page_extra=params.urlencode(),
            **kwargs,
        )


class TeacherExerciseMixin(TeacherRequiredMixin):
    """Biblioteca comum e exercícios do professor logado."""

    def get_queryset(self):
        return Exercise.objects.visible_to(self.teacher)


class ExerciseListView(ExerciseFilterMixin, TeacherExerciseMixin, ListView):
    template_name = 'workouts/exercise_list.html'


class ExerciseSearchView(TeacherRequiredMixin, RecordSearchView):
    """Exercícios que podem entrar na ficha, para a janela de pesquisa."""

    def get_records(self):
        return Exercise.objects.available_to(self.teacher).select_related(
            'muscle_group'
        )


class ExerciseDetailView(TeacherExerciseMixin, DetailView):
    template_name = 'workouts/exercise_detail.html'
    context_object_name = 'exercise'


class ExerciseFormMixin(TeacherRequiredMixin, SuccessMessageMixin):
    form_class = ExerciseForm
    template_name = 'workouts/exercise_form.html'
    success_message = _('Exercício salvo.')

    def get_queryset(self):
        # Os da biblioteca comum só a administração altera.
        return Exercise.objects.filter(teacher=self.teacher)

    def get_success_url(self):
        return reverse('exercise_detail', args=[self.object.pk])


class ExerciseCreateView(ExerciseFormMixin, CreateView):
    def form_valid(self, form):
        form.instance.teacher = self.teacher
        return super().form_valid(form)


class ExerciseUpdateView(ExerciseFormMixin, UpdateView):
    pass


class WorkoutMixin(TeacherRequiredMixin):
    """Busca sempre a partir dos treinos do professor logado."""

    def get_workouts(self):
        return Workout.objects.for_teacher(self.teacher).select_related(
            'link__student__user'
        )

    def get_sheets(self):
        return WorkoutSheet.objects.filter(
            workout__in=Workout.objects.for_teacher(self.teacher)
        ).select_related('workout__link__student__user')

    def get_sheet_exercises(self):
        return SheetExercise.objects.filter(
            sheet__workout__in=Workout.objects.for_teacher(self.teacher)
        ).select_related('sheet__workout', 'exercise')


class WorkoutListView(WorkoutMixin, ListView):
    template_name = 'workouts/workout_list.html'
    context_object_name = 'workouts'
    paginate_by = 20
    tabs = {
        'active': _('Ativos'),
        'scheduled': _('Programados'),
        'expired': _('Vencidos'),
        'templates': _('Modelos'),
    }

    def get_queryset(self):
        self.tab = self.request.GET.get('tab')
        if self.tab not in self.tabs:
            self.tab = 'active'
        self.query = self.request.GET.get('q', '').strip()
        order = {'templates': 'name', 'expired': '-end_date'}
        # Todas as abas são pesquisadas, para mostrar a quantidade em cada uma.
        self.results = {
            tab: [
                workout
                for workout in getattr(self.get_workouts(), tab)().order_by(
                    order.get(tab, 'end_date'), 'pk'
                )
                if self.is_match(workout)
            ]
            for tab in self.tabs
        }
        return self.results[self.tab]

    def is_match(self, workout):
        student = str(workout.link.student) if workout.link_id else ''
        return matches(self.query, workout.name, student)

    def get_query_string(self, tab):
        params = {'tab': tab}
        if self.query:
            params['q'] = self.query
        return urlencode(params)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            tab=self.tab,
            query=self.query,
            page_extra=self.get_query_string(self.tab),
            tabs=[
                {
                    'value': tab,
                    'label': label,
                    'count': len(self.results[tab]),
                    'query': self.get_query_string(tab),
                }
                for tab, label in self.tabs.items()
            ],
            **kwargs,
        )


class WorkoutSearchView(WorkoutMixin, RecordSearchView):
    """Treinos e modelos do professor, para a janela de pesquisa."""

    def get_records(self):
        return self.get_workouts()


class WorkoutDetailView(WorkoutMixin, DetailView):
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


class WorkoutFormMixin(WorkoutMixin):
    template_name = 'workouts/workout_form.html'

    def get_queryset(self):
        return self.get_workouts()

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def get_success_url(self):
        return reverse('workout_detail', args=[self.object.pk])


class WorkoutCreateView(WorkoutFormMixin, CreateView):
    form_class = WorkoutCreateForm
    extra_context = {'title': _('Novo treino')}

    def get_initial(self):
        # Atalhos da ficha do aluno e do treino que será copiado.
        return {
            name: self.request.GET[name]
            for name in ['link', 'source']
            if self.request.GET.get(name, '').isdecimal()
        }

    def form_valid(self, form):
        self.object = form.save(commit=False)
        create_workout(self.object, form.cleaned_data['source'])
        messages.success(self.request, gettext('Treino criado.'))
        return redirect(self.get_success_url())


class WorkoutTemplateCreateView(WorkoutCreateView):
    form_class = WorkoutTemplateCreateForm
    extra_context = {'title': _('Novo modelo')}


class WorkoutUpdateView(WorkoutFormMixin, SuccessMessageMixin, UpdateView):
    success_message = _('Treino salvo.')
    extra_context = {'title': _('Editar treino')}

    def get_form_class(self):
        if self.object.is_template:
            return WorkoutTemplateForm
        return WorkoutForm


class ConfirmDeleteView(WorkoutMixin, SuccessMessageMixin, DeleteView):
    template_name = 'workouts/confirm_delete.html'
    context_object_name = 'item'

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=self.title, cancel_url=self.get_cancel_url(), **kwargs
        )


class WorkoutDeleteView(ConfirmDeleteView):
    title = _('Excluir treino')
    success_message = _('Treino excluído.')
    success_url = reverse_lazy('workouts')

    def get_queryset(self):
        return self.get_workouts()

    def get_cancel_url(self):
        return reverse('workout_detail', args=[self.object.pk])


class SheetCreateView(WorkoutMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        sheet = add_sheet(get_object_or_404(self.get_workouts(), pk=pk))
        messages.success(request, f'{sheet.name} criado.')
        return redirect('sheet_detail', pk=sheet.pk)


class SheetDetailView(WorkoutMixin, DetailView):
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


class SheetUpdateView(WorkoutMixin, SuccessMessageMixin, UpdateView):
    form_class = WorkoutSheetForm
    template_name = 'workouts/sheet_form.html'
    context_object_name = 'sheet'
    success_message = _('Ficha salva.')

    def get_queryset(self):
        return self.get_sheets()

    def get_success_url(self):
        return reverse('sheet_detail', args=[self.object.pk])


class SheetDeleteView(ConfirmDeleteView):
    title = _('Excluir ficha')
    success_message = _('Ficha excluída.')

    def get_queryset(self):
        return self.get_sheets()

    def get_cancel_url(self):
        return reverse('sheet_detail', args=[self.object.pk])

    def get_success_url(self):
        return reverse('workout_detail', args=[self.object.workout_id])


class SheetExercisesAddView(WorkoutMixin, FormView):
    """Escolha dos exercícios que entram na ficha."""

    form_class = SheetExercisesAddForm
    template_name = 'workouts/sheet_exercises_add.html'

    @cached_property
    def sheet(self):
        return get_object_or_404(self.get_sheets(), pk=self.kwargs['pk'])

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}

    def get_context_data(self, **kwargs):
        return super().get_context_data(sheet=self.sheet, **kwargs)

    def form_valid(self, form):
        exercises = form.get_exercises()
        data = form.cleaned_data
        add_exercises(self.sheet, exercises, data['sets'], data)
        count = len(exercises)
        messages.success(
            self.request,
            ngettext(
                '%(count)s exercício adicionado.',
                '%(count)s exercícios adicionados.',
                count,
            )
            % {'count': count},
        )
        return redirect('sheet_detail', pk=self.sheet.pk)


class SheetExerciseUpdateView(WorkoutMixin, View):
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
            return redirect('sheet_exercise_sets', pk=item.pk)
        messages.success(request, gettext('Exercício salvo na ficha.'))
        return redirect('sheet_detail', pk=item.sheet_id)

    def build_stages(self, item, stages, data=None):
        return build_stage_formset(item.exercise, stages, 'stages', data)

    def render_forms(self, form, stages):
        item = form.instance
        sets = item.get_sets()
        return render(
            self.request,
            'workouts/sheet_exercise_form.html',
            {
                'item': item,
                'form': form,
                'stages': stages,
                'has_different_sets': any(row != sets[0] for row in sets),
            },
        )


class SheetExerciseSetsView(WorkoutMixin, View):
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
        return redirect('sheet_detail', pk=item.sheet_id)

    def get_item(self, pk):
        return get_object_or_404(self.get_sheet_exercises(), pk=pk)

    def build_formsets(self, item, data=None):
        return [
            build_stage_formset(
                item.exercise, [] if data else stages, f'set{number}', data
            )
            for number, stages in enumerate(item.get_sets(), 1)
        ]

    def render_sets(self, item, formsets=None):
        return render(
            self.request,
            'workouts/sheet_exercise_sets.html',
            {'item': item, 'formsets': formsets or self.build_formsets(item)},
        )


class SheetExerciseArrangeView(WorkoutMixin, View):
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
        return redirect('sheet_detail', pk=item.sheet_id)


class SheetExerciseDeleteView(ConfirmDeleteView):
    title = _('Tirar exercício da ficha')
    success_message = _('Exercício tirado da ficha.')

    def get_queryset(self):
        return self.get_sheet_exercises()

    def get_cancel_url(self):
        return reverse('sheet_exercise_update', args=[self.object.pk])

    def get_success_url(self):
        return reverse('sheet_detail', args=[self.object.sheet_id])

    def form_valid(self, form):
        success_url = self.get_success_url()
        delete_sheet_exercise(self.object)
        messages.success(self.request, self.success_message)
        return redirect(success_url)
