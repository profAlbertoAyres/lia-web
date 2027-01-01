from django import forms
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.forms import limit_student_link, student_link_field
from core.pickers import RecordPicker
from core.text import fold_text

from .models import (
    Exercise,
    Measure,
    MuscleGroup,
    SheetExercise,
    Workout,
    WorkoutSheet,
)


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
            'instructions': _('Instruções (opcional)'),
            'video_url': _('Link do YouTube (opcional)'),
        }
        help_texts = {
            'is_active': _('Desativado, não aparece ao montar novos treinos.'),
        }
        widgets = {'instructions': forms.Textarea(attrs={'rows': 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Grupo desativado só aparece no exercício que já o usa.
        self.fields['muscle_group'].queryset = MuscleGroup.objects.filter(
            Q(is_active=True) | Q(pk=self.instance.muscle_group_id)
        )
        self.fields['muscle_group'].empty_label = gettext('Selecione')
        if self.instance.pk is None:
            del self.fields['is_active']


class ExerciseFilterForm(forms.Form):
    q = forms.CharField(
        label=_('Buscar por nome'),
        required=False,
        widget=forms.SearchInput(
            attrs={
                'autocomplete': 'off',
                'enterkeyhint': 'search',
                'placeholder': _('Nome do exercício'),
            }
        ),
    )
    muscle_group = forms.ModelChoiceField(
        label=_('Grupo muscular'),
        queryset=MuscleGroup.objects.filter(is_active=True),
        required=False,
        empty_label=_('Todos os grupos'),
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


class OwnWorkoutForm(forms.ModelForm):
    """Treino que o próprio aluno monta: só tem nome e começa em branco."""

    class Meta:
        model = Workout
        fields = ['name']

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None:
            self.instance.student = student
            self.instance.start_date = timezone.localdate()


class WorkoutSourceMixin(forms.Form):
    """Na criação, o treino pode partir de um modelo ou de outro treino."""

    source = forms.ModelChoiceField(
        label=_('Começar a partir de (opcional)'),
        queryset=Workout.objects.none(),
        required=False,
        help_text=_('Sem escolha, o treino começa em branco.'),
        widget=RecordPicker(
            'workout_search',
            _('Escolher treino'),
            _('Nome do treino ou do aluno'),
        ),
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, teacher=teacher, **kwargs)
        self.fields['source'].queryset = Workout.objects.for_teacher(
            teacher
        ).select_related('link__student__user')


class WorkoutTemplateCreateForm(WorkoutSourceMixin, WorkoutTemplateForm):
    pass


class WorkoutCreateForm(WorkoutSourceMixin, WorkoutForm):
    link = student_link_field()

    class Meta(WorkoutForm.Meta):
        fields = ['link', *WorkoutForm.Meta.fields]

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, teacher=teacher, **kwargs)
        limit_student_link(self, teacher)


class WorkoutSheetForm(forms.ModelForm):
    class Meta:
        model = WorkoutSheet
        fields = ['name']


def sets_field():
    return forms.IntegerField(
        label=_('Séries'),
        min_value=1,
        max_value=20,
        widget=forms.NumberInput(attrs={'inputmode': 'numeric'}),
    )


class SheetExercisesAddForm(forms.Form):
    """Vários exercícios de uma vez, com as mesmas séries e a mesma meta.

    Há uma meta para cada medida: só vale a dos exercícios escolhidos.
    """

    exercises = forms.ModelMultipleChoiceField(
        label=_('Exercícios'),
        queryset=Exercise.objects.none(),
        widget=RecordPicker(
            'exercise_search',
            _('Escolher exercícios'),
            _('Nome ou grupo muscular'),
            multiple=True,
        ),
    )
    sets = sets_field()

    def __init__(self, *args, teacher, search_url=None, **kwargs):
        """Sem professor, só a biblioteca comum."""
        super().__init__(*args, **kwargs)
        if search_url:
            self.fields['exercises'].widget.url_name = search_url
        self.fields['exercises'].queryset = Exercise.objects.available_to(
            teacher
        ).select_related('muscle_group')
        for measure in Measure:
            self.fields[measure.value] = forms.IntegerField(
                label=measure.label,
                min_value=1,
                max_value=99999,
                required=False,
                widget=forms.NumberInput(attrs={'inputmode': 'numeric'}),
            )

    @property
    def targets(self):
        return [(measure.value, self[measure.value]) for measure in Measure]

    def clean(self):
        data = super().clean()
        for measure in {item.measure for item in data.get('exercises', [])}:
            if measure not in self.errors and data.get(measure) is None:
                self.add_error(
                    measure, self.fields[measure].error_messages['required']
                )
        return data

    def get_exercises(self):
        """Na ordem em que foram escolhidos."""
        by_key = {str(item.pk): item for item in self.cleaned_data['exercises']}
        return [
            by_key[key]
            for key in dict.fromkeys(self.data.getlist('exercises'))
        ]


class SheetExerciseForm(forms.ModelForm):
    sets = sets_field()

    class Meta:
        model = SheetExercise
        fields = ['rest_seconds', 'notes']
        labels = {
            'rest_seconds': _('Descanso em segundos (opcional)'),
            'notes': _('Observação (opcional)'),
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
        label=_('Carga em kg (opcional)'),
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


class PerformedForm(forms.Form):
    """O que o aluno fez em cada etapa de cada série do bloco.

    Já vem com o planejado ou, na correção, com o que foi anotado.
    """

    def __init__(self, *args, items, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = items
        for item in items:
            rows = {
                (row.set_number, row.stage): (row.performed, row.load)
                for row in item.rows or []
            }
            for planned in item.prescribed_sets.all():
                key = (planned.set_number, planned.stage)
                performed, load = rows.get(key, (planned.target, planned.load))
                where = (
                    gettext('%(exercise)s, série %(set_number)s')
                    % {
                        'exercise': item.exercise,
                        'set_number': planned.set_number,
                    }
                )
                name = self.get_name(item, *key)
                self.fields[f'performed{name}'] = forms.IntegerField(
                    label=f'{item.exercise.get_measure_display()}: {where}',
                    initial=performed,
                    min_value=0,
                    max_value=99999,
                    widget=forms.NumberInput(
                        attrs={
                            'inputmode': 'numeric',
                            'class': 'form-control',
                        }
                    ),
                )
                self.fields[f'load{name}'] = forms.DecimalField(
                    label=gettext('Carga em kg: %(where)s') % {'where': where},
                    initial=load,
                    required=False,
                    min_value=0,
                    max_digits=6,
                    decimal_places=2,
                    localize=True,
                    widget=forms.TextInput(
                        attrs={
                            'inputmode': 'decimal',
                            'class': 'form-control',
                        }
                    ),
                )

    @staticmethod
    def get_name(item, set_number, stage):
        return f'_{item.pk}_{set_number}_{stage}'

    def get_sections(self):
        """Campos agrupados por exercício, para a tela."""
        for item in self.items:
            yield {
                'item': item,
                'rows': [
                    {
                        'set_number': planned.set_number,
                        'stage': planned.stage,
                        'performed': self[
                            'performed'
                            + self.get_name(
                                item, planned.set_number, planned.stage
                            )
                        ],
                        'load': self[
                            'load'
                            + self.get_name(
                                item, planned.set_number, planned.stage
                            )
                        ],
                    }
                    for planned in item.prescribed_sets.all()
                ],
            }

    def get_results(self):
        """Pares de exercício e {(série, etapa): (realizado, carga)}."""
        return [
            (
                item,
                {
                    (planned.set_number, planned.stage): tuple(
                        self.cleaned_data[
                            field
                            + self.get_name(
                                item, planned.set_number, planned.stage
                            )
                        ]
                        for field in ['performed', 'load']
                    )
                    for planned in item.prescribed_sets.all()
                },
            )
            for item in self.items
        ]

    def clean(self):
        cleaned_data = super().clean()
        if self.errors:
            return cleaned_data
        for item, values in self.get_results():
            if not any(performed for performed, _ in values.values()):
                raise forms.ValidationError(
                    gettext('Anote pelo menos uma série de %(exercise)s.')
                    % {'exercise': item.exercise}
                )
        return cleaned_data
