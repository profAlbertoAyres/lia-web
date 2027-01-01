from django import forms
from django.db import transaction

from accounts.forms import TeacherSignupForm
from accounts.models import TeacherProfile, User


class TeacherCreateForm(TeacherSignupForm):
    """O mesmo cadastro do professor, preenchido pela administração."""

    class Meta(TeacherSignupForm.Meta):
        error_messages = {
            'email': {
                'unique': (
                    'Já existe uma conta com este e-mail. Se o cadastro de '
                    'professor estiver pendente, aprove-o na lista. Se for '
                    'aluno, ele deve entrar na conta e usar “Quero ser '
                    'professor”.'
                ),
            },
        }


class TeacherUpdateForm(forms.ModelForm):
    """O e-mail fica de fora: quem troca é o próprio professor."""

    name = User._meta.get_field('name').formfield()
    phone = User._meta.get_field('phone').formfield(widget=forms.TelInput)

    class Meta:
        model = TeacherProfile
        fields = ['cref']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['name'] = self.instance.user.name
        self.initial['phone'] = self.instance.user.phone

    @transaction.atomic
    def save(self):
        teacher = super().save()
        teacher.user.name = self.cleaned_data['name']
        teacher.user.phone = self.cleaned_data['phone']
        teacher.user.save(update_fields=['name', 'phone'])
        return teacher
