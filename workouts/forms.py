from django import forms
from django.db.models import Q

from accounts.models import LinkStatus, TeacherStudent
from core.text import fold_text

from .models import Exercise, MuscleGroup, SheetExercise, Workout, WorkoutSheet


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
            attrs={
                'autocomplete': 'off',
                'enterkeyhint': 'search',
                'placeholder': 'Nome do exercício',
            }
        ),
    )
    muscle_group = forms.ModelChoiceField(
        label='Grupo muscular',
        queryset=MuscleGroup.objects.filter(is_active=True),
        required=False,
        empty_label='Todos os grupos',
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


class WorkoutTemplateForm(forms.ModelForm):
    """Modelo pronto: só tem nome."""

    class Meta:
        model = Workout
        fields = ['name']

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.teacher = teacher


class WorkoutForm(WorkoutTemplateForm):
    """Treino do aluno: as datas são obrigatórias."""

    class Meta(WorkoutTemplateForm.Meta):
        fields = ['name', 'start_date', 'end_date']
        widgets = {
            name: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
            for name in ['start_date', 'end_date']
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ['start_date', 'end_date']:
            self.fields[name].required = True


class WorkoutSourceField(forms.ModelChoiceField):
    def label_from_instance(self, workout):
        owner = workout.link.student if workout.link_id else 'Modelo'
        return f'{owner}: {workout.name}'


class WorkoutSourceMixin(forms.Form):
    """Na criação, o treino pode partir de um modelo ou de outro treino."""

    source = WorkoutSourceField(
        label='Começar a partir de',
        queryset=Workout.objects.none(),
        required=False,
        empty_label='Treino em branco',
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, teacher=teacher, **kwargs)
        self.fields['source'].queryset = (
            Workout.objects.for_teacher(teacher)
            .select_related('link__student__user')
            .order_by('link__student__user__name', 'name', 'pk')
        )


class WorkoutTemplateCreateForm(WorkoutSourceMixin, WorkoutTemplateForm):
    pass


class StudentLinkField(forms.ModelChoiceField):
    def label_from_instance(self, link):
        return str(link.student)


class WorkoutCreateForm(WorkoutSourceMixin, WorkoutForm):
    link = StudentLinkField(
        label='Aluno',
        queryset=TeacherStudent.objects.none(),
        empty_label='Selecione',
    )

    class Meta(WorkoutForm.Meta):
        fields = ['link', *WorkoutForm.Meta.fields]

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, teacher=teacher, **kwargs)
        self.fields['link'].queryset = (
            TeacherStudent.objects.for_teacher(teacher)
            .filter(status=LinkStatus.APPROVED)
            .select_related('student__user')
            .order_by('student__user__name', 'pk')
        )


class WorkoutSheetForm(forms.ModelForm):
    class Meta:
        model = WorkoutSheet
        fields = ['name']


class SheetExerciseForm(forms.ModelForm):
    sets = forms.IntegerField(
        label='Séries',
        min_value=1,
        max_value=20,
        widget=forms.NumberInput(attrs={'inputmode': 'numeric'}),
    )

    class Meta:
        model = SheetExercise
        fields = ['rest_seconds', 'notes']
        labels = {
            'rest_seconds': 'Descanso em segundos (opcional)',
            'notes': 'Observação (opcional)',
        }
        widgets = {
            'rest_seconds': forms.NumberInput(attrs={'inputmode': 'numeric'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }


class StageForm(forms.Form):
    """Etapa da série. A série comum tem uma; o drop-set, várias."""

    target = forms.IntegerField(
        min_value=1,
        max_value=99999,
        widget=forms.NumberInput(attrs={'inputmode': 'numeric'}),
    )
    load = forms.DecimalField(
        label='Carga em kg (opcional)',
        required=False,
        min_value=0,
        max_digits=6,
        decimal_places=2,
        localize=True,
        widget=forms.TextInput(attrs={'inputmode': 'decimal'}),
    )

    def __init__(self, *args, measure_label, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['target'].label = measure_label


class BaseStageFormSet(forms.BaseFormSet):
    def get_stages(self):
        """Etapas preenchidas, como em `SheetExercise.get_sets()`."""
        return [
            (form.cleaned_data['target'], form.cleaned_data['load'])
            for form in self.forms
            if form.cleaned_data
        ]


StageFormSet = forms.formset_factory(
    StageForm,
    formset=BaseStageFormSet,
    extra=0,
    min_num=1,
    validate_min=True,
    max_num=10,
    validate_max=True,
)


def build_stage_formset(exercise, stages, prefix, data=None):
    return StageFormSet(
        data,
        prefix=prefix,
        initial=[{'target': target, 'load': load} for target, load in stages],
        form_kwargs={'measure_label': exercise.get_measure_display()},
    )
