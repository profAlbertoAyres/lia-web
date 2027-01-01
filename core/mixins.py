from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.shortcuts import redirect
from django.utils.translation import gettext

SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS']


class TeacherRequiredMixin(UserPassesTestMixin):
    """Só professor aprovado. Deixa o tenant da requisição em `self.teacher`."""

    def test_func(self):
        self.teacher = getattr(self.request.user, 'teacher_profile', None)
        return self.teacher is not None and self.teacher.is_approved

    def dispatch(self, request, *args, **kwargs):
        """Em atraso com a plataforma, o professor só consulta."""
        if (
            request.method not in SAFE_METHODS
            and self.test_func()
            and self.teacher.is_read_only
        ):
            messages.error(
                request,
                gettext(
                    'Sua assinatura está em atraso: você só pode consultar.'
                ),
            )
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)


class StudentRequiredMixin(UserPassesTestMixin):
    """Só quem tem cadastro de aluno. Deixa o aluno em `self.student`."""

    def test_func(self):
        self.student = getattr(self.request.user, 'student_profile', None)
        return self.student is not None
