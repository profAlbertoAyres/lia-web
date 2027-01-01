from django.db import models
from django.db.models import Q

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
        return self.filter(link=None)


class WorkoutSessionQuerySet(TenantQuerySet):
    def for_teacher(self, teacher):
        """Só alunos com vínculo ativo; encerrado, o professor perde o acesso."""
        return super().for_teacher(teacher).filter(
            link__status=LinkStatus.APPROVED,
        )
