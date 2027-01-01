"""Telas do treino do aluno."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import TemplateView, View

from core.mixins import StudentRequiredMixin

from .execution import (
    close_old_sessions,
    describe_performed,
    finish_session,
    get_current_workouts,
    get_last_time,
    get_performed,
    get_queue,
    get_today_session,
    record_exercises,
    undo_exercises,
)
from .forms import PerformedForm
from .models import SheetExercise, WorkoutSheet
from .services import get_blocks


class StudentWorkoutMixin(StudentRequiredMixin):
    """Busca sempre a partir do treino em uso do aluno logado."""

    def dispatch(self, request, *args, **kwargs):
        if self.test_func():
            close_old_sessions(self.student)
        return super().dispatch(request, *args, **kwargs)

    def get_sheet(self, **filters):
        return get_object_or_404(
            WorkoutSheet.objects.filter(
                workout__in=get_current_workouts(self.student)
            )
            .select_related('workout__link__teacher__user')
            .distinct(),
            **filters,
        )

    def get_blocks(self, sheet, session):
        """Blocos da ficha, com o que já foi feito em cada exercício."""
        performed = get_performed(session)
        blocks = get_blocks(
            sheet.sheet_exercises.select_related(
                'exercise'
            ).prefetch_related('prescribed_sets')
        )
        for block in blocks:
            for item in block:
                item.rows = performed.get((item.exercise_id, item.order))
                if item.rows:
                    item.done_lines = describe_performed(item.rows)
        return blocks


def is_done(block):
    return all(item.rows for item in block)


class MyWorkoutView(StudentWorkoutMixin, TemplateView):
    """As fichas em fila: a da vez em cima."""

    template_name = 'workouts/student/my_workout.html'

    def get_context_data(self, **kwargs):
        workouts = get_current_workouts(self.student)
        for workout in workouts:
            workout.queue = get_queue(workout)
        return super().get_context_data(workouts=workouts, **kwargs)


class SheetRunView(StudentWorkoutMixin, TemplateView):
    template_name = 'workouts/student/sheet.html'

    def get_context_data(self, **kwargs):
        sheet = self.get_sheet(pk=self.kwargs['pk'])
        session = get_today_session(sheet)
        blocks = self.get_blocks(sheet, session)
        items = [item for block in blocks for item in block]
        done_count = sum(1 for item in items if item.rows)
        return super().get_context_data(
            sheet=sheet,
            session=session,
            todo=[block for block in blocks if not is_done(block)],
            done=[block for block in blocks if is_done(block)],
            total=len(items),
            done_count=done_count,
            percent=round(100 * done_count / len(items)) if items else 0,
            **kwargs,
        )


class ExerciseRunView(StudentWorkoutMixin, View):
    """Anotação de um exercício ou dos que são feitos em sequência."""

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.sheet = self.session = self.block = None

    def load(self):
        item = get_object_or_404(SheetExercise, pk=self.kwargs['pk'])
        self.sheet = self.get_sheet(pk=item.sheet_id)
        self.session = get_today_session(self.sheet)
        self.block = next(
            block
            for block in self.get_blocks(self.sheet, self.session)
            if item in block
        )

    def get(self, request, pk):
        self.load()
        return self.render_form(PerformedForm(items=self.block))

    def post(self, request, pk):
        self.load()
        if 'undo' in request.POST:
            if self.session:
                undo_exercises(self.session, self.block)
            messages.success(request, 'O exercício voltou para “A fazer”.')
            return redirect('my_sheet', pk=self.sheet.pk)
        form = PerformedForm(request.POST, items=self.block)
        if not form.is_valid():
            return self.render_form(form)
        record_exercises(self.sheet, form.get_results(), request.user)
        return redirect('my_sheet', pk=self.sheet.pk)

    def render_form(self, form):
        for item in self.block:
            item.last_time = get_last_time(
                self.sheet.workout.link, item.exercise, self.session
            )
        return render(
            self.request,
            'workouts/student/exercise.html',
            {
                'sheet': self.sheet,
                'form': form,
                'is_done': is_done(self.block),
            },
        )


class SheetFinishView(StudentWorkoutMixin, View):
    """Conclui a ficha; se faltou exercício, avisa antes."""

    def load(self):
        sheet = self.get_sheet(pk=self.kwargs['pk'])
        session = get_today_session(sheet)
        if session is None:
            raise Http404
        return sheet, session

    def get(self, request, pk):
        sheet, session = self.load()
        missing = [
            item
            for block in self.get_blocks(sheet, session)
            for item in block
            if not item.rows
        ]
        return render(
            request,
            'workouts/student/finish.html',
            {'sheet': sheet, 'missing': missing},
        )

    def post(self, request, pk):
        sheet, session = self.load()
        if session.finished_at is None:
            finish_session(session)
            messages.success(request, f'{sheet.name} concluído. Bom trabalho!')
        return redirect('my_workout')
