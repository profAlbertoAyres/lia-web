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
    """O e-mail só pode ser corrigido enquanto não há senha criada."""

    name = User._meta.get_field('name').formfield()
    email = User._meta.get_field('email').formfield(
        help_text='Ao corrigir, o link para criar a senha é enviado de novo.'
    )
    phone = User._meta.get_field('phone').formfield(widget=forms.TelInput)

    class Meta:
        model = TeacherProfile
        fields = ['cref']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.initial |= {
            'name': user.name,
            'email': user.email,
            'phone': user.phone,
        }
        # Depois da senha criada, só o próprio professor troca o e-mail.
        if user.has_usable_password():
            del self.fields['email']
        elif not self.instance.is_approved:
            self.fields['email'].help_text = ''

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data['email'])
        others = User.objects.exclude(pk=self.instance.user_id)
        if others.filter(email=email).exists():
            raise forms.ValidationError('Já existe uma conta com este e-mail.')
        return email

    @transaction.atomic
    def save(self):
        teacher = super().save()
        fields = [
            name
            for name in ['name', 'email', 'phone']
            if name in self.cleaned_data
        ]
        for name in fields:
            setattr(teacher.user, name, self.cleaned_data[name])
        teacher.user.save(update_fields=fields)
        return teacher
