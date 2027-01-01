from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from core.forms import address_formfields, require_address
from core.models import ADDRESS_FIELDS

from .models import (
    ApprovalStatus,
    LinkStatus,
    Modality,
    ServiceMode,
    StudentProfile,
    TeacherProfile,
    TeacherStudent,
    User,
)


class LoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'E-mail ou senha incorretos.',
    }


class SignupForm(forms.ModelForm):
    """Cadastro sem senha: a conta fica inativa até ser aprovada."""

    class Meta:
        model = User
        fields = ['name', 'email', 'phone']
        error_messages = {
            'email': {
                'unique': (
                    'Já existe um cadastro com este e-mail. '
                    'Se você já tem senha, entre na sua conta.'
                ),
            },
        }

    def save(self):
        user = super().save(commit=False)
        user.is_active = False
        user.set_unusable_password()
        user.save()
        return user


class EmailConfirmationResendForm(forms.Form):
    email = forms.EmailField(label='E-mail')

    def clean_email(self):
        return User.objects.normalize_email(self.cleaned_data['email'])


class SignupEmailForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['email']


class TeacherSignupForm(SignupForm):
    cref = TeacherProfile._meta.get_field('cref').formfield()
    subdomain = TeacherProfile._meta.get_field('subdomain').formfield()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields |= address_formfields(TeacherProfile)
        require_address(self)

    def clean_subdomain(self):
        subdomain = self.cleaned_data['subdomain'].lower()
        # O campo é de outra tabela: o ModelForm não o valida sozinho.
        field = TeacherProfile._meta.get_field('subdomain')
        field.run_validators(subdomain)
        if TeacherProfile.objects.filter(subdomain=subdomain).exists():
            raise forms.ValidationError(field.error_messages['unique'])
        return subdomain

    @transaction.atomic
    def save(self):
        user = super().save()
        TeacherProfile.objects.create(
            user=user,
            cref=self.cleaned_data['cref'],
            subdomain=self.cleaned_data['subdomain'],
            **{name: self.cleaned_data[name] for name in ADDRESS_FIELDS},
        )
        return user


class TeacherPublicSignupForm(TeacherSignupForm):
    """Cadastro pelo site, que depende da confirmação do e-mail."""

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data['email'])
        user = (
            User.objects.select_related('teacher_profile')
            .filter(email=email)
            .first()
        )
        message = self.get_taken_message(user) if user else None
        if message:
            raise forms.ValidationError(message)
        return email

    @staticmethod
    def get_taken_message(user):
        """Sem aviso próprio, vale o geral, de e-mail já cadastrado."""
        link = '<a class="text-reset fw-semibold" href="{}">{}</a>'
        teacher = getattr(user, 'teacher_profile', None)
        if teacher is None:
            # Aluno que ainda não foi aprovado não consegue entrar.
            if not user.is_active:
                return None
            return format_html(
                f'Você já tem conta. {link} e peça para ser professor.',
                reverse('login'),
                'Entre nela',
            )
        if teacher.is_awaiting_email:
            return format_html(
                f'Este e-mail já tem um cadastro aguardando confirmação. {link}',
                reverse('teacher_email_resend'),
                'Pedir outro link',
            )
        if teacher.is_approved:
            return format_html(
                f'Este e-mail já é de um professor cadastrado. {link}',
                reverse('login'),
                'Entrar',
            )
        if teacher.status == ApprovalStatus.REJECTED:
            return (
                'Este cadastro foi recusado. '
                'Veja o motivo no e-mail que enviamos.'
            )
        return 'Este e-mail já tem um pedido aguardando aprovação.'


def clean_birth_date(birth_date):
    if birth_date >= timezone.localdate():
        raise forms.ValidationError('Informe uma data anterior a hoje.')
    return birth_date


def birth_date_field():
    return StudentProfile._meta.get_field('birth_date').formfield(
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
    )


def service_field(model, label):
    return forms.ModelChoiceField(
        label=label, queryset=model.objects.none(), empty_label='Selecione'
    )


def limit_services(form, teacher):
    """O aluno escolhe só entre o que o professor atende."""
    active = {'is_active': True}
    form.fields['modality'].queryset = teacher.modalities.filter(**active)
    form.fields['service_mode'].queryset = teacher.service_modes.filter(
        **active
    )


class StudentSignupForm(SignupForm):
    birth_date = birth_date_field()
    modality = service_field(Modality, 'Modalidade')
    service_mode = service_field(ServiceMode, 'Atendimento')

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher
        limit_services(self, teacher)

    def clean_birth_date(self):
        return clean_birth_date(self.cleaned_data['birth_date'])

    @transaction.atomic
    def save(self):
        user = super().save()
        student = StudentProfile.objects.create(
            user=user, birth_date=self.cleaned_data['birth_date']
        )
        TeacherStudent.objects.create(
            teacher=self.teacher,
            student=student,
            modality=self.cleaned_data['modality'],
            service_mode=self.cleaned_data['service_mode'],
            requested_by=TeacherStudent.RequestedBy.STUDENT,
        )
        return user


class StudentCreateForm(StudentSignupForm):
    """Cadastro do aluno feito pelo professor.

    Se o e-mail já tem conta, `existing_user` guarda a pessoa, que recebe um
    convite. Os dados digitados pelo professor não alteram a conta dela.
    """

    existing_user = None
    existing_link = None
    LINK_ERRORS = {
        LinkStatus.APPROVED: 'Esta pessoa já é sua aluna.',
        LinkStatus.PENDING: 'Já existe um pedido ou convite em aberto.',
        LinkStatus.REJECTED: (
            'Já houve um pedido ou convite recusado. O pedido de um aluno '
            'pode ser aprovado em “Ver pedidos recusados”.'
        ),
    }

    def validate_unique(self):
        # O e-mail repetido não é erro aqui. O modelo já o deixou minúsculo.
        user = User.objects.filter(email=self.instance.email).first()
        if user is None:
            return super().validate_unique()
        if user == self.teacher.user:
            self.add_error('email', 'Este é o seu próprio e-mail.')
            return None
        link = TeacherStudent.objects.filter(
            teacher=self.teacher, student__user=user
        ).first()
        if link and not link.can_be_invited_again:
            self.add_error('email', self.LINK_ERRORS[link.status])
        self.existing_link = link
        self.existing_user = user
        return None

    @transaction.atomic
    def save(self):
        user = self.existing_user or SignupForm.save(self)
        student, _ = StudentProfile.objects.get_or_create(
            user=user,
            defaults={'birth_date': self.cleaned_data['birth_date']},
        )
        link = self.existing_link or TeacherStudent(
            teacher=self.teacher, student=student
        )
        if link.status == LinkStatus.ENDED:
            link.invites_sent = 0
        link.status = LinkStatus.PENDING
        link.modality = self.cleaned_data['modality']
        link.service_mode = self.cleaned_data['service_mode']
        link.requested_by = TeacherStudent.RequestedBy.TEACHER
        link.rejection_reason = ''
        link.save()
        return link


class TeacherLinkForm(forms.Form):
    """Pedido de professor feito por quem já tem conta."""

    modality = service_field(Modality, 'Modalidade')
    service_mode = service_field(ServiceMode, 'Atendimento')

    def __init__(self, *args, teacher, student, **kwargs):
        super().__init__(*args, **kwargs)
        limit_services(self, teacher)
        if student is None:
            self.fields['birth_date'] = birth_date_field()

    def clean_birth_date(self):
        return clean_birth_date(self.cleaned_data['birth_date'])


class SubdomainForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['subdomain']

    def clean_subdomain(self):
        return self.cleaned_data['subdomain'].lower()


class TeacherRequestForm(SubdomainForm):
    class Meta(SubdomainForm.Meta):
        fields = ['cref', 'subdomain']


class UserPhotoForm(forms.ModelForm):
    MAX_PHOTO_BYTES = 5 * 1024 * 1024

    class Meta:
        model = User
        fields = ['photo']

    def clean_photo(self):
        photo = self.cleaned_data['photo']
        if (
            photo
            and 'photo' in self.changed_data
            and photo.size > self.MAX_PHOTO_BYTES
        ):
            raise forms.ValidationError('A foto deve ter no máximo 5 MB.')
        return photo


class ChoiceButtons(forms.CheckboxSelectMultiple):
    """Opções como botões só com o texto (includes/choice_grid.html)."""

    def __init__(self, attrs=None, choices=()):
        # Classe do Bootstrap que esconde a caixa e deixa só o botão.
        super().__init__({'class': 'btn-check', **(attrs or {})}, choices)

    def longest_label(self):
        """Letras do maior nome, que define a largura dos botões."""
        return max((len(str(label)) for _, label in self.choices), default=0)


class TeacherProfileForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = [
            'bio',
            'modalities',
            'service_modes',
            *ADDRESS_FIELDS,
            'instagram',
            'youtube',
            'tiktok',
            'facebook',
        ]
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
            'modalities': ChoiceButtons,
            'service_modes': ChoiceButtons,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # O item desativado só aparece para quem já o atende.
        for name in ['modalities', 'service_modes']:
            field = self.fields[name]
            field.queryset = field.queryset.filter(
                Q(is_active=True) | Q(teachers=self.instance)
            ).distinct()


class AccountForm(UserPhotoForm):
    """Perfil de quem não está na área de professor."""

    class Meta(UserPhotoForm.Meta):
        fields = ['name', 'phone', 'photo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = getattr(self.instance, 'student_profile', None)
        if self.student:
            self.fields['birth_date'] = birth_date_field()
            self.initial['birth_date'] = self.student.birth_date

    def clean_birth_date(self):
        return clean_birth_date(self.cleaned_data['birth_date'])

    @transaction.atomic
    def save(self):
        user = super().save()
        if self.student:
            self.student.birth_date = self.cleaned_data['birth_date']
            self.student.save()
        return user


class EmailChangeForm(forms.Form):
    email = forms.EmailField(label='Novo e-mail')
    password = forms.CharField(
        label='Senha atual',
        strip=False,
        widget=forms.PasswordInput(
            attrs={'autocomplete': 'current-password'}
        ),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data['email'])
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(
                'Este já é o seu e-mail.'
                if email == self.user.email
                else 'Já existe uma conta com este e-mail.'
            )
        return email

    def clean_password(self):
        password = self.cleaned_data['password']
        if not self.user.check_password(password):
            raise forms.ValidationError('Senha incorreta.')
        return password


class InviteRejectionForm(forms.Form):
    reason = forms.CharField(
        label='Motivo (opcional)',
        help_text='O professor verá o motivo.',
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
    )


class RejectionForm(forms.Form):
    reason = forms.CharField(
        label='Motivo da recusa',
        help_text='O motivo será enviado por e-mail à pessoa.',
        widget=forms.Textarea(attrs={'rows': 4}),
    )
