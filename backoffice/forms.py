from django import forms
from django.db import transaction
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.forms import TeacherSignupForm
from accounts.models import TeacherProfile, User
from billing.forms import LocalizedAmountMixin
from scheduling.forms import date_input

from .models import PlatformCharge, Subscription


class TeacherCreateForm(TeacherSignupForm):
    """O mesmo cadastro do professor, preenchido pela administração."""

    class Meta(TeacherSignupForm.Meta):
        error_messages = {
            'email': {
                'unique': _(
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
        help_text=_(
            'Ao corrigir, o link para criar a senha é enviado de novo.'
        )
    )
    phone = User._meta.get_field('phone').formfield()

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
        elif self.instance.is_awaiting_email:
            self.fields['email'].help_text = gettext(
                'Ao corrigir, o link de confirmação vai para o novo e-mail.'
            )
        elif not self.instance.is_approved:
            self.fields['email'].help_text = ''

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data['email'])
        others = User.objects.exclude(pk=self.instance.user_id)
        if others.filter(email=email).exists():
            raise forms.ValidationError(
                gettext('Já existe uma conta com este e-mail.')
            )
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


class SubscriptionForm(LocalizedAmountMixin, forms.ModelForm):
    first_due_date = forms.DateField(
        label=_('Primeiro vencimento'), widget=date_input()
    )

    class Meta:
        model = Subscription
        fields = ['amount', 'tolerance_days', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.localize_amount()
        # Com cobrança em aberto, a próxima sai sozinha ao marcar como paga.
        if self.instance.teacher.platform_charges.unpaid().exists():
            del self.fields['first_due_date']
        else:
            self.fields['first_due_date'].required = False

    def clean(self):
        data = super().clean()
        if (
            data.get('is_active')
            and 'first_due_date' in self.fields
            and 'first_due_date' not in self.errors
            and not data.get('first_due_date')
        ):
            self.add_error(
                'first_due_date',
                gettext('Informe o primeiro vencimento.'),
            )
        return data


class PlatformChargeForm(LocalizedAmountMixin, forms.ModelForm):
    class Meta:
        model = PlatformCharge
        fields = ['amount', 'due_date']
        widgets = {'due_date': date_input()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.localize_amount()

    def save(self, commit=True):
        if 'due_date' in self.changed_data:
            self.instance.due_day = self.cleaned_data['due_date'].day
        return super().save(commit)
