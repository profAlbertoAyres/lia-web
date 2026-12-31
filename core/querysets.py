from django.db import models


class TenantQuerySet(models.QuerySet):
    """Limita os dados ao professor (tenant) ou ao aluno logado.

    Os registros dos apps apontam para o vínculo entre professor e aluno pelo
    campo `link`. Quem guarda esses dados de outra forma redefine os caminhos.
    """

    teacher_lookup = 'link__teacher'
    student_lookup = 'link__student'

    def for_teacher(self, teacher):
        return self.filter(**{self.teacher_lookup: teacher})

    def for_student(self, student):
        return self.filter(**{self.student_lookup: student})
