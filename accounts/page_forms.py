"""Formulários de "Minha página", um por seção."""

from django import forms
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext

from .models import Education, TeacherModality, TeacherProfile, WorkStep

FIRST_YEAR = 1950


def validate_year(year):
    if year is not None and not FIRST_YEAR <= year <= timezone.localdate().year:
        raise forms.ValidationError(
            gettext('Informe um ano válido, com 4 números.')
        )
    return year


class AboutForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['headline', 'bio']
        widgets = {'bio': forms.Textarea(attrs={'rows': 6})}


class ExperienceForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['since_year', 'extra_info']
        widgets = {'extra_info': forms.Textarea(attrs={'rows': 4})}

    def clean_since_year(self):
        return validate_year(self.cleaned_data['since_year'])


class RowForm(forms.ModelForm):
    """Linha de uma lista: em branco é ignorada; começada, pede tudo."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False

    @property
    def is_filled(self):
        return any(self.cleaned_data.get(name) for name in self._meta.fields)

    def clean(self):
        data = super().clean()
        missing = [
            name
            for name in self._meta.fields
            if name not in self.errors and not data.get(name)
        ]
        if missing and (self.errors or self.is_filled):
            for name in missing:
                self.add_error(name, gettext('Este campo é obrigatório.'))
        return data

    def _post_clean(self):
        # A linha em branco não vira registro: não há modelo a validar.
        if self.is_filled:
            super()._post_clean()


class EducationForm(RowForm):
    class Meta:
        model = Education
        fields = ['course', 'institution', 'year']

    def clean_year(self):
        return validate_year(self.cleaned_data['year'])


class WorkStepForm(RowForm):
    class Meta:
        model = WorkStep
        fields = ['title', 'text']
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}


class BaseRowFormSet(forms.BaseFormSet):
    """Troca a lista inteira do professor pelas linhas preenchidas."""

    @transaction.atomic
    def save(self, teacher):
        model = self.form._meta.model
        model.objects.filter(teacher=teacher).delete()
        for form in self.forms:
            if form.is_filled:
                form.instance.teacher = teacher
                form.instance.save()


EducationFormSet = forms.formset_factory(
    EducationForm,
    formset=BaseRowFormSet,
    extra=1,
    max_num=10,
    validate_max=True,
    absolute_max=10,
)
WorkStepFormSet = forms.formset_factory(
    WorkStepForm,
    formset=BaseRowFormSet,
    extra=WorkStep.MAX_STEPS,
    max_num=WorkStep.MAX_STEPS,
    validate_max=True,
    absolute_max=WorkStep.MAX_STEPS,
)


class ChoiceButtons(forms.CheckboxSelectMultiple):
    """Opções como botões só com o texto (includes/choice_grid.html)."""

    def __init__(self, attrs=None, choices=()):
        # Classe do Bootstrap que esconde a caixa e deixa só o botão.
        super().__init__({'class': 'btn-check', **(attrs or {})}, choices)

    def longest_label(self):
        """Letras do maior nome, que define a largura dos botões."""
        return max((len(str(label)) for _, label in self.choices), default=0)


class ServicesForm(forms.ModelForm):
    """Modalidades e atendimento, com os textos de cada modalidade."""

    TEXTS = ['description', 'differential']

    class Meta:
        model = TeacherProfile
        fields = ['modalities', 'service_modes']
        widgets = {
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
        saved = {
            item.modality_id: item
            for item in self.instance.teacher_modalities.all()
        }
        self.available = list(self.fields['modalities'].queryset)
        for modality in self.available:
            for name in self.TEXTS:
                self.fields[f'{name}_{modality.pk}'] = (
                    TeacherModality._meta.get_field(name).formfield(
                        initial=getattr(saved.get(modality.pk), name, ''),
                        widget=forms.Textarea(attrs={'rows': 3}),
                    )
                )

    def text_groups(self):
        return [
            (modality, [self[f'{name}_{modality.pk}'] for name in self.TEXTS])
            for modality in self.available
        ]

    @transaction.atomic
    def save(self):
        teacher = super().save()
        for item in teacher.teacher_modalities.all():
            for name in self.TEXTS:
                setattr(
                    item, name, self.cleaned_data[f'{name}_{item.modality_id}']
                )
            item.save()
        return teacher


class LocationsForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['other_locations']
        widgets = {'other_locations': forms.Textarea(attrs={'rows': 3})}


class SocialForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['instagram', 'youtube', 'tiktok', 'facebook']
