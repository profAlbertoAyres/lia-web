from django import forms
from django.db.models import Q

from core.text import fold_text

from .models import Exercise, MuscleGroup


class ExerciseForm(forms.ModelForm):
    class Meta:
        model = Exercise
        fields = [
            'name',
            'muscle_group',
            'measure',
            'instructions',
            'video_url',
            'is_active',
        ]
        labels = {
            'instructions': 'Instruções (opcional)',
            'video_url': 'Link do YouTube (opcional)',
        }
        help_texts = {
            'is_active': 'Desativado, não aparece ao montar novos treinos.',
        }
        widgets = {'instructions': forms.Textarea(attrs={'rows': 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Grupo desativado só aparece no exercício que já o usa.
        self.fields['muscle_group'].queryset = MuscleGroup.objects.filter(
            Q(is_active=True) | Q(pk=self.instance.muscle_group_id)
        )
        self.fields['muscle_group'].empty_label = 'Selecione'
        if self.instance.pk is None:
            del self.fields['is_active']


class ExerciseFilterForm(forms.Form):
    q = forms.CharField(
        label='Buscar por nome',
        required=False,
        widget=forms.SearchInput(
            attrs={'autocomplete': 'off', 'enterkeyhint': 'search'}
        ),
    )
    muscle_group = forms.ModelChoiceField(
        label='Grupo muscular',
        queryset=MuscleGroup.objects.filter(is_active=True),
        required=False,
        empty_label='Todos',
    )

    def filter(self, exercises):
        self.is_valid()
        if group := self.cleaned_data.get('muscle_group'):
            exercises = exercises.filter(muscle_group=group)
        # Feito aqui porque o SQLite não trata bem nomes com acento.
        term = fold_text(self.cleaned_data.get('q', ''))
        return sorted(
            (item for item in exercises if term in fold_text(item.name)),
            key=lambda item: (fold_text(item.name), item.pk),
        )
