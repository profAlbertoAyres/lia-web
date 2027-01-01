"""Execução do treino: o aluno anota o seu, e o professor, por ele."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext
from django.views.generic import ListView, TemplateView, View
from django.views.generic.base import ContextMixin

from accounts.models import LinkStatus, TeacherStudent
from billing.services import get_access
from core.mixins import StudentRequiredMixin, TeacherRequiredMixin

from .execution import (
    close_old_sessions,
    compare_session,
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
from .forms import GuidedSetForm, PerformedForm
from .guide import get_action, get_next_step
from .models import Measure, SheetExercise, WorkoutSession, WorkoutSheet
from .own import can_share
from .services import get_blocks


class RunMixin:
    """Busca sempre a partir do treino em uso do aluno.

    Quem herda informa `self.student`, `get_links()` e os nomes dos endereços.
    """

    url_prefix = ''
    url_args = []

    def dispatch(self, request, *args, **kwargs):
        if self.test_func():
            self.load_student()
            close_old_sessions(self.student)
        return super().dispatch(request, *args, **kwargs)

    def load_student(self):
        pass

    def get_url(self, name, *args):
        return reverse(
            f'{self.url_prefix}_{name}', args=[*self.url_args, *args]
        )

    def get_history_url(self):
        return self.get_url('sessions')

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            home_url=self.get_url('workout'),
            history_url=self.get_history_url(),
            student=None if self.is_student else self.student,
            **kwargs,
        )

    def get_workouts(self):
        return get_current_workouts(self.get_links())

    def get_open_workouts(self):
        """Os que podem ser feitos; o bloqueio vale só para o aluno."""
        return self.get_workouts()

    def add_sheet_urls(self, sheet):
        sheet.url = self.get_url('sheet', sheet.pk)
        sheet.finish_url = self.get_url('sheet_finish', sheet.pk)
        return sheet

    def get_sheet(self, pk):
        sheet = get_object_or_404(
            WorkoutSheet.objects.filter(
                workout__in=self.get_open_workouts()
            ).select_related('workout__link__teacher__user'),
            pk=pk,
        )
        return self.add_sheet_urls(sheet)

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
                item.url = self.get_url('exercise', item.pk)
                item.rows = performed.get((item.exercise_id, item.order))
                item.set_numbers = sorted({
                    planned.set_number
                    for planned in item.prescribed_sets.all()
                })
                item.done_sets = {row.set_number for row in item.rows or []}
                # Na ficha já concluída, o que faltou está gravado com zero.
                item.is_done = bool(item.rows) and (
                    session.finished_at is not None
                    or item.done_sets.issuperset(item.set_numbers)
                )
                if item.rows:
                    item.done_lines = describe_performed(item.rows)
        return blocks


def is_done(block):
    return all(item.is_done for item in block)


class StudentRunMixin(StudentRequiredMixin, RunMixin):
    is_student = True
    url_prefix = 'my'

    def get_links(self):
        return TeacherStudent.objects.for_student(self.student)

    def get_workouts(self):
        workouts = super().get_workouts()
        for workout in workouts:
            access = get_access(workout.link)
            workout.block_reason = '' if access.can_train else access.reason
        return workouts

    def get_open_workouts(self):
        return [
            workout
            for workout in self.get_workouts()
            if not workout.block_reason
        ]


class TeacherRunMixin(TeacherRequiredMixin, RunMixin):
    """O professor anota pelo aluno; o sistema guarda quem anotou."""

    is_student = False
    url_prefix = 'student'

    def load_student(self):
        self.link = get_object_or_404(
            self.get_links(), pk=self.kwargs['link_pk']
        )
        self.student = self.link.student
        self.url_args = [self.link.pk]

    def get_links(self):
        return (
            TeacherStudent.objects.for_teacher(self.teacher)
            .filter(
                pk=self.kwargs['link_pk'], status=LinkStatus.APPROVED
            )
            .select_related('student__user')
        )


class WorkoutRunView(TemplateView):
    """As fichas em fila: a da vez em cima."""

    template_name = 'workouts/run/workout.html'

    def get_context_data(self, **kwargs):
        workouts = self.get_workouts()
        for workout in workouts:
            workout.queue = [
                self.add_sheet_urls(sheet) for sheet in get_queue(workout)
            ]
        return super().get_context_data(workouts=workouts, **kwargs)


class SheetRunView(TemplateView):
    template_name = 'workouts/run/sheet.html'

    def get_context_data(self, **kwargs):
        sheet = self.get_sheet(self.kwargs['pk'])
        session = get_today_session(sheet)
        blocks = self.get_blocks(sheet, session)
        items = [item for block in blocks for item in block]
        done_count = sum(1 for item in items if item.is_done)
        return super().get_context_data(
            sheet=sheet,
            session=session,
            todo=[block for block in blocks if not is_done(block)],
            done=[block for block in blocks if is_done(block)],
            total=len(items),
            done_count=done_count,
            is_guided=self.is_student
            and not (session and session.finished_at),
            percent=round(100 * done_count / len(items)) if items else 0,
            **kwargs,
        )


class ExerciseRunView(ContextMixin, View):
    """Anotação de um exercício ou dos que são feitos em sequência."""

    def load(self):
        item = get_object_or_404(SheetExercise, pk=self.kwargs['pk'])
        self.sheet = self.get_sheet(item.sheet_id)
        self.session = get_today_session(self.sheet)
        self.blocks = self.get_blocks(self.sheet, self.session)
        self.block = next(block for block in self.blocks if item in block)

    def get(self, request, **kwargs):
        self.load()
        return self.render_form(PerformedForm(items=self.block))

    def post(self, request, **kwargs):
        self.load()
        if 'undo' in request.POST:
            if self.session:
                undo_exercises(self.session, self.block)
            messages.success(
                request,
                gettext('O exercício voltou para “A fazer”.'),
            )
            return redirect(self.sheet.url)
        form = PerformedForm(request.POST, items=self.block)
        if not form.is_valid():
            return self.render_form(form)
        record_exercises(self.sheet, form.get_results(), request.user)
        return redirect(self.sheet.url)

    def render_form(self, form):
        for item in self.block:
            item.last_time = get_last_time(
                self.sheet.workout, item.exercise, self.session
            )
        return render(
            self.request,
            'workouts/run/exercise.html',
            self.get_context_data(
                sheet=self.sheet, form=form, is_done=is_done(self.block)
            ),
        )


class GuidedExerciseRunView(ExerciseRunView):
    """O aluno faz uma série por vez; a tabela fica para as correções."""

    def get(self, request, **kwargs):
        self.load()
        step = self.get_step()
        if step is None:
            return self.render_form(PerformedForm(items=self.block))
        return self.render_step(*step)

    def post(self, request, **kwargs):
        if 'set_number' not in request.POST:
            return super().post(request, **kwargs)
        self.load()
        item = next(
            item for item in self.block if item.pk == self.kwargs['pk']
        )
        number = request.POST['set_number']
        # O professor pode ter mudado as séries, ou a ficha já foi concluída.
        if self.get_step() is None or number not in map(
            str, item.set_numbers
        ):
            return redirect(self.sheet.url)
        number = int(number)
        form = GuidedSetForm(request.POST, item=item, set_number=number)
        if not form.is_valid():
            return self.render_step(number, item, form)
        record_exercises(
            self.sheet, form.get_results(), request.user, number
        )
        return redirect(self.get_next_url())

    def get_step(self):
        if self.session and self.session.finished_at:
            return None
        return get_next_step(self.block)

    def get_next_url(self):
        """Mesmo bloco até acabar; depois, o primeiro que falta."""
        self.load()
        blocks = [self.block, *self.blocks]
        step = next(filter(None, map(get_next_step, blocks)), None)
        return step[1].url if step else self.sheet.url

    def render_step(self, number, item, form=None):
        item.last_time = get_last_time(
            self.sheet.workout, item.exercise, self.session
        )
        items = [item for block in self.blocks for item in block]
        others = [
            block
            for block in self.blocks
            if block is not self.block and get_next_step(block)
        ]
        label, rest = get_action(self.block, number, item, bool(others))
        return render(
            self.request,
            'workouts/run/guided.html',
            self.get_context_data(
                sheet=self.sheet,
                item=item,
                number=number,
                form=form or GuidedSetForm(item=item, set_number=number),
                position=items.index(item) + 1,
                total=len(items),
                items=items,
                label=label,
                rest=rest,
                is_group=len(self.block) > 1,
                # No descanso, só dá para trocar antes de começar outro.
                is_new=not any(row.done_sets for row in self.block),
                is_timed=item.exercise.measure == Measure.TIME,
            ),
        )


class SheetFinishView(ContextMixin, View):
    """Conclui a ficha; se faltou exercício, avisa antes."""

    def load(self):
        sheet = self.get_sheet(self.kwargs['pk'])
        session = get_today_session(sheet)
        if session is None:
            raise Http404
        return sheet, session

    def get(self, request, **kwargs):
        sheet, session = self.load()
        missing = [
            item
            for block in self.get_blocks(sheet, session)
            for item in block
            if not item.is_done
        ]
        return render(
            request,
            'workouts/run/finish.html',
            self.get_context_data(sheet=sheet, missing=missing),
        )

    def post(self, request, **kwargs):
        sheet, session = self.load()
        if session.finished_at is None:
            finish_session(session)
            messages.success(
                request,
                gettext('%(name)s concluído. Bom trabalho!')
                % {'name': sheet.name},
            )
        return redirect(self.get_url('workout'))


class SessionListView(ListView):
    """Treinos já feitos, do mais novo ao mais antigo."""

    template_name = 'workouts/run/session_list.html'
    context_object_name = 'sessions'
    paginate_by = 20

    def get_queryset(self):
        sessions = self.get_sessions().select_related(
            'link__teacher__user', 'recorded_by'
        )
        for session in sessions:
            session.url = self.get_session_url(session)
        return sessions

    def get_session_url(self, session):
        return self.get_url('session', session.pk)


class SessionDetailView(TemplateView):
    template_name = 'workouts/run/session_detail.html'

    def get_context_data(self, **kwargs):
        session = get_object_or_404(
            self.get_sessions().select_related(
                'link__teacher__user', 'recorded_by'
            ),
            pk=self.kwargs['pk'],
        )
        return super().get_context_data(
            session=session, exercises=compare_session(session), **kwargs
        )


class StudentSessionMixin(StudentRunMixin):
    """Com vínculo encerrado, o aluno vê só as datas em que treinou."""

    def get_sessions(self):
        return WorkoutSession.objects.for_student(self.student)


class TeacherSessionMixin(TeacherRunMixin):
    def get_sessions(self):
        return WorkoutSession.objects.for_teacher(self.teacher).filter(
            link=self.link
        )


class MyWorkoutView(StudentRunMixin, WorkoutRunView):
    pass


class MySheetView(StudentRunMixin, SheetRunView):
    pass


class MySheetFinishView(StudentRunMixin, SheetFinishView):
    pass


class MyExerciseView(StudentRunMixin, GuidedExerciseRunView):
    pass


class MySessionListView(StudentSessionMixin, SessionListView):
    def get_session_url(self, session):
        if session.link and session.link.status != LinkStatus.APPROVED:
            return ''
        return super().get_session_url(session)


class MySessionView(StudentSessionMixin, SessionDetailView):
    def get_sessions(self):
        return super().get_sessions().with_details()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session = context['session']
        if session.student_id:
            shared = set(session.shares.values_list('link_id', flat=True))
            links = self.get_links().filter(status=LinkStatus.APPROVED)
            context['share_links'] = [
                {'link': link, 'is_shared': link.pk in shared}
                for link in links.select_related('teacher__user')
                if link.pk in shared or can_share(session)
            ]
        return context


class StudentWorkoutView(TeacherRunMixin, WorkoutRunView):
    pass


class StudentSheetView(TeacherRunMixin, SheetRunView):
    pass


class StudentSheetFinishView(TeacherRunMixin, SheetFinishView):
    pass


class StudentExerciseView(TeacherRunMixin, ExerciseRunView):
    pass


class StudentSessionListView(TeacherSessionMixin, SessionListView):
    pass


class StudentSessionView(TeacherSessionMixin, SessionDetailView):
    pass


class SharedSessionMixin(TeacherRunMixin):
    """Treino próprio que o aluno compartilhou com este professor."""

    def get_sessions(self):
        return WorkoutSession.objects.filter(shares__link=self.link)


class SharedSessionListView(SharedSessionMixin, SessionListView):
    template_name = 'workouts/run/shared_list.html'

    def get_session_url(self, session):
        return reverse(
            'student_shared_session', args=[self.link.pk, session.pk]
        )


class SharedSessionView(SharedSessionMixin, TemplateView):
    """Só o que foi feito no dia: sem o planejado e sem o que faltou."""

    template_name = 'workouts/run/shared_session.html'

    def get_context_data(self, **kwargs):
        session = get_object_or_404(self.get_sessions(), pk=self.kwargs['pk'])
        return super().get_context_data(
            session=session,
            exercises=[
                {
                    'exercise': rows[0].exercise,
                    'lines': describe_performed(rows),
                }
                for rows in get_performed(session).values()
            ],
            **kwargs,
        )
