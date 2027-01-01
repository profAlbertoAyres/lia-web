from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    UpdateView,
)

from core.mixins import TeacherRequiredMixin
from core.text import matches
from core.views import RecordSearchView

from . import build_views
from .forms import (
    ExerciseFilterForm,
    ExerciseForm,
    WorkoutCreateForm,
    WorkoutForm,
    WorkoutTemplateCreateForm,
    WorkoutTemplateForm,
)
from .models import Exercise, Workout
from .services import create_workout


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


class WorkoutMixin(TeacherRequiredMixin, build_views.BuildMixin):
    """Busca sempre a partir dos treinos do professor logado."""

    def get_workouts(self):
        return Workout.objects.for_teacher(self.teacher).select_related(
            'link__student__user'
        )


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


class WorkoutDetailView(WorkoutMixin, build_views.WorkoutDetailView):
    pass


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


class WorkoutDeleteView(WorkoutMixin, build_views.WorkoutDeleteView):
    success_url = reverse_lazy('workouts')


class SheetCreateView(WorkoutMixin, build_views.SheetCreateView):
    pass


class SheetDetailView(WorkoutMixin, build_views.SheetDetailView):
    pass


class SheetUpdateView(WorkoutMixin, build_views.SheetUpdateView):
    pass


class SheetDeleteView(WorkoutMixin, build_views.SheetDeleteView):
    pass


class SheetExercisesAddView(WorkoutMixin, build_views.SheetExercisesAddView):
    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'teacher': self.teacher}


class SheetExerciseUpdateView(
    WorkoutMixin, build_views.SheetExerciseUpdateView
):
    pass


class SheetExerciseSetsView(WorkoutMixin, build_views.SheetExerciseSetsView):
    pass


class SheetExerciseArrangeView(
    WorkoutMixin, build_views.SheetExerciseArrangeView
):
    pass


class SheetExerciseDeleteView(
    WorkoutMixin, build_views.SheetExerciseDeleteView
):
    pass
