from django.contrib.auth.mixins import UserPassesTestMixin


class TeacherRequiredMixin(UserPassesTestMixin):
    """Só professor aprovado. Deixa o tenant da requisição em `self.teacher`."""

    def test_func(self):
        self.teacher = getattr(self.request.user, 'teacher_profile', None)
        return self.teacher is not None and self.teacher.is_approved


class StudentRequiredMixin(UserPassesTestMixin):
    """Só quem tem cadastro de aluno. Deixa o aluno em `self.student`."""

    def test_func(self):
        self.student = getattr(self.request.user, 'student_profile', None)
        return self.student is not None
