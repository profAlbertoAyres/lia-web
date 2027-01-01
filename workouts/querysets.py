from django.db import models
from django.db.models import Q
from django.utils import timezone

from accounts.models import LinkStatus
from core.querysets import TenantQuerySet


class ExerciseQuerySet(models.QuerySet):
    def available_to(self, teacher):
        """Exercícios ativos da biblioteca comum e os do próprio professor."""
        return self.filter(
            Q(teacher=None) | Q(teacher=teacher),
            is_active=True,
        )

    def visible_to(self, teacher):
        """Inclui os desativados do professor, para ele poder reativar."""
        return self.filter(
            Q(teacher=None, is_active=True) | Q(teacher=teacher)
        )


class WorkoutQuerySet(TenantQuerySet):
    teacher_lookup = 'teacher'

    def for_teacher(self, teacher):
        """Modelos do professor e treinos dos alunos com vínculo ativo."""
        return super().for_teacher(teacher).filter(
            Q(link=None) | Q(link__status=LinkStatus.APPROVED),
        )

    def templates(self):
        return self.filter(link=None, student=None)

    def own(self, student):
        """Os que o próprio aluno montou, do atual para o mais antigo."""
        return self.filter(student=student).order_by('-pk')

    def active(self):
        today = timezone.localdate()
        return self.filter(start_date__lte=today, end_date__gte=today)

    def scheduled(self):
        return self.filter(start_date__gt=timezone.localdate())

    def expired(self):
        return self.filter(end_date__lt=timezone.localdate())


class WorkoutSessionQuerySet(TenantQuerySet):
    def for_teacher(self, teacher):
        """Só alunos com vínculo ativo; encerrado, o professor perde o acesso."""
        return super().for_teacher(teacher).filter(
            link__status=LinkStatus.APPROVED,
        )

    def for_student(self, student):
        """Feitos com professores e no treino próprio atual ou anterior."""
        own = student.own_workouts.order_by('-pk')[:2]
        since = min((workout.start_date for workout in own), default=None)
        sessions = Q(link__student=student)
        if since:
            sessions |= Q(student=student, started_at__date__gte=since)
        return self.filter(sessions)

    def with_details(self):
        """Encerrado o vínculo, o treino do professor não é mais mostrado."""
        return self.filter(Q(link=None) | Q(link__status=LinkStatus.APPROVED))
