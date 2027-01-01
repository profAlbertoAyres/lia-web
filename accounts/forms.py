from django import forms
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (
    LinkStatus,
    Modality,
    StudentProfile,
    TeacherProfile,
    TeacherStudent,
    User,
)


class SignupForm(forms.ModelForm):
    """Cadastro sem senha: a conta fica inativa até ser aprovada."""

    class Meta:
        model = User
        fields = ['name', 'email', 'phone']
        # No celular, abre o teclado de números.
        widgets = {'phone': forms.TelInput()}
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


class TeacherSignupForm(SignupForm):
    cref = TeacherProfile._meta.get_field('cref').formfield()
    subdomain = TeacherProfile._meta.get_field('subdomain').formfield()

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
        )
        return user


class StudentSignupForm(SignupForm):
    birth_date = StudentProfile._meta.get_field('birth_date').formfield(
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
    )
    modality = forms.ModelChoiceField(
        label='Modalidade',
        queryset=Modality.objects.none(),
        empty_label='Selecione',
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher
        self.fields['modality'].queryset = teacher.modalities.filter(
            is_active=True
        )

    def clean_birth_date(self):
        birth_date = self.cleaned_data['birth_date']
        if birth_date >= timezone.localdate():
            raise forms.ValidationError('Informe uma data anterior a hoje.')
        return birth_date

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
            requested_by=TeacherStudent.RequestedBy.STUDENT,
        )
        return user


class StudentCreateForm(StudentSignupForm):
    """Cadastro do aluno feito pelo professor.

    Se o e-mail já tem conta, `existing_user` guarda a pessoa, que recebe um
    convite. Os dados digitados pelo professor não alteram a conta dela.
    """

    existing_user = None
    LINK_ERRORS = {
        LinkStatus.APPROVED: 'Esta pessoa já é sua aluna.',
        LinkStatus.PENDING: 'Já existe um pedido ou convite em aberto.',
        LinkStatus.REJECTED: 'Já houve um pedido ou convite recusado.',
        LinkStatus.ENDED: 'O vínculo com esta pessoa foi encerrado.',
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
        if link:
            self.add_error('email', self.LINK_ERRORS[link.status])
        self.existing_user = user
        return None

    @transaction.atomic
    def save(self):
        user = self.existing_user or SignupForm.save(self)
        student, _ = StudentProfile.objects.get_or_create(
            user=user,
            defaults={'birth_date': self.cleaned_data['birth_date']},
        )
        return TeacherStudent.objects.create(
            teacher=self.teacher,
            student=student,
            modality=self.cleaned_data['modality'],
            requested_by=TeacherStudent.RequestedBy.TEACHER,
        )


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Lido por static/js/photo-resize.js.
        self.fields['photo'].widget.attrs['data-max-bytes'] = (
            self.MAX_PHOTO_BYTES
        )

    def clean_photo(self):
        photo = self.cleaned_data['photo']
        if (
            photo
            and 'photo' in self.changed_data
            and photo.size > self.MAX_PHOTO_BYTES
        ):
            raise forms.ValidationError('A foto deve ter no máximo 5 MB.')
        return photo


class TeacherProfileForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = [
            'bio',
            'modalities',
            'instagram',
            'youtube',
            'tiktok',
            'facebook',
        ]
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
            'modalities': forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Modalidade desativada só aparece para quem já a atende.
        self.fields['modalities'].queryset = Modality.objects.filter(
            Q(is_active=True) | Q(teachers=self.instance)
        ).distinct()


class RejectionForm(forms.Form):
    reason = forms.CharField(
        label='Motivo da recusa',
        help_text='O motivo será enviado por e-mail à pessoa.',
        widget=forms.Textarea(attrs={'rows': 4}),
    )
