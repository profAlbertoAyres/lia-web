from django import forms
from django.db import transaction
from django.db.models import Q

from .models import Modality, TeacherProfile, User


class TeacherSignupForm(forms.ModelForm):
    cref = TeacherProfile._meta.get_field('cref').formfield()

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

    @transaction.atomic
    def save(self):
        user = super().save(commit=False)
        user.is_active = False
        user.set_unusable_password()
        user.save()
        TeacherProfile.objects.create(user=user, cref=self.cleaned_data['cref'])
        return user


class TeacherRequestForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['cref']


class UserPhotoForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['photo']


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
