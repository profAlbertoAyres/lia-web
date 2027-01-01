"""Treino que o próprio aluno monta e executa.

Nada aqui consulta os treinos nem os exercícios dos professores.
"""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, TemplateView, UpdateView, View

from accounts.models import LinkStatus, TeacherStudent
from core.mixins import StudentRequiredMixin
from core.views import RecordSearchView

from . import build_views, run_views
from .forms import OwnWorkoutForm
from .models import Exercise, Workout, WorkoutSession
from .own import (
    can_share,
    get_own_workouts,
    get_sheets_with_loads,
    share_session,
)
from .services import create_workout


class OwnRunMixin(StudentRequiredMixin, run_views.RunMixin):
    """Execução do treino próprio; mensalidade em atraso não bloqueia."""

    is_student = True
    url_prefix = 'own'

    def get_history_url(self):
        return reverse('my_sessions')

    def get_workouts(self):
        return get_own_workouts(self.student)[:1]


class OwnWorkoutView(OwnRunMixin, run_views.WorkoutRunView):
    """O treino atual, em fila, e o anterior, só para consulta."""

    template_name = 'workouts/own/workout.html'

    def get_context_data(self, **kwargs):
        previous = get_own_workouts(self.student)[1:]
        return super().get_context_data(
            previous=previous[0] if previous else None, **kwargs
        )


class OwnWorkoutLoadsView(StudentRequiredMixin, TemplateView):
    """Exercícios e cargas do treino atual ou do anterior."""

    template_name = 'workouts/own/loads.html'

    def get_context_data(self, **kwargs):
        workouts = get_own_workouts(self.student)
        workout = next(
            (item for item in workouts if item.pk == self.kwargs['pk']), None
        )
        if workout is None:
            raise Http404
        return super().get_context_data(
            workout=workout,
            is_current=workout == workouts[0],
            sheets=get_sheets_with_loads(workout),
            **kwargs,
        )


class OwnSheetView(OwnRunMixin, run_views.SheetRunView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session = context['session']
        if session and can_share(session) and get_teachers(self.student):
            context['share_url'] = reverse('my_session', args=[session.pk])
        return context


class OwnSheetFinishView(OwnRunMixin, run_views.SheetFinishView):
    pass


class OwnExerciseView(OwnRunMixin, run_views.GuidedExerciseRunView):
    pass


def get_teachers(student):
    return (
        TeacherStudent.objects.for_student(student)
        .filter(status=LinkStatus.APPROVED)
        .select_related('teacher__user', 'student__user')
        .order_by('teacher__user__name', 'pk')
    )


class SessionShareView(StudentRequiredMixin, View):
    """O aluno mostra a um professor dele o que fez no dia."""

    http_method_names = ['post']

    def post(self, request, pk, link_pk):
        session = get_object_or_404(
            WorkoutSession.objects.filter(student=self.student), pk=pk
        )
        link = get_object_or_404(get_teachers(self.student), pk=link_pk)
        if can_share(session):
            share_session(session, link)
            messages.success(
                request,
                gettext('Compartilhado com %(teacher)s.')
                % {'teacher': link.teacher},
            )
        else:
            messages.error(
                request,
                gettext(
                    'Só dá para compartilhar o treino concluído, '
                    'no dia em que foi feito.'
                ),
            )
        return redirect('my_session', pk=session.pk)


class OwnBuildMixin(StudentRequiredMixin, build_views.BuildMixin):
    """Montagem: só o treino atual pode mudar."""

    url_prefix = 'own_'
    is_own = True

    def get_workouts(self):
        keys = [item.pk for item in get_own_workouts(self.student)[:1]]
        return Workout.objects.filter(pk__in=keys)


class OwnWorkoutFormMixin(OwnBuildMixin):
    form_class = OwnWorkoutForm
    template_name = 'workouts/workout_form.html'

    def get_queryset(self):
        return self.get_workouts()

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'student': self.student}


class OwnWorkoutCreateView(OwnWorkoutFormMixin, CreateView):
    extra_context = {'title': _('Montar meu treino')}

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            replaces=self.get_workouts().first(), **kwargs
        )

    def form_valid(self, form):
        workout = form.save(commit=False)
        create_workout(workout)
        messages.success(self.request, gettext('Treino criado.'))
        return redirect('own_workout_detail', pk=workout.pk)


class OwnWorkoutUpdateView(OwnWorkoutFormMixin, UpdateView):
    extra_context = {'title': _('Editar treino')}

    def get_success_url(self):
        messages.success(self.request, gettext('Treino salvo.'))
        return self.get_url('workout_detail', self.object.pk)


class OwnExerciseSearchView(StudentRequiredMixin, RecordSearchView):
    """Só a biblioteca comum, para a janela de pesquisa."""

    def get_records(self):
        return Exercise.objects.available_to(None).select_related(
            'muscle_group'
        )


class OwnWorkoutDetailView(OwnBuildMixin, build_views.WorkoutDetailView):
    pass


class OwnWorkoutDeleteView(OwnBuildMixin, build_views.WorkoutDeleteView):
    success_url = reverse_lazy('own_workout')


class OwnSheetCreateView(OwnBuildMixin, build_views.SheetCreateView):
    pass


class OwnSheetDetailView(OwnBuildMixin, build_views.SheetDetailView):
    pass


class OwnSheetUpdateView(OwnBuildMixin, build_views.SheetUpdateView):
    pass


class OwnSheetDeleteView(OwnBuildMixin, build_views.SheetDeleteView):
    pass


class OwnSheetExercisesAddView(
    OwnBuildMixin, build_views.SheetExercisesAddView
):
    def get_form_kwargs(self):
        return {
            **super().get_form_kwargs(),
            'teacher': None,
            'search_url': 'own_exercise_search',
        }


class OwnSheetExerciseUpdateView(
    OwnBuildMixin, build_views.SheetExerciseUpdateView
):
    pass


class OwnSheetExerciseSetsView(
    OwnBuildMixin, build_views.SheetExerciseSetsView
):
    pass


class OwnSheetExerciseArrangeView(
    OwnBuildMixin, build_views.SheetExerciseArrangeView
):
    pass


class OwnSheetExerciseDeleteView(
    OwnBuildMixin, build_views.SheetExerciseDeleteView
):
    pass
