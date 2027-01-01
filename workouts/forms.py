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
    describe_stage,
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


class SheetExerciseForm(forms.ModelForm):
    sets = sets_field()

    class Meta:
        model = SheetExercise
        fields = ['rest_seconds', 'transition_seconds', 'notes']
        labels = {
            'rest_seconds': _('Descanso entre as séries (segundos)'),
            'transition_seconds': _(
                'Descanso até o próximo exercício (segundos)'
            ),
            'notes': _('Observação (opcional)'),
        }
        widgets = {
            'rest_seconds': forms.NumberInput(attrs={'inputmode': 'numeric'}),
            'transition_seconds': forms.NumberInput(
                attrs={'inputmode': 'numeric'}
            ),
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


def build_stage_formset(measure_label, stages, prefix, data=None):
    return StageFormSet(
        data,
        prefix=prefix,
        initial=[{'target': target, 'load': load} for target, load in stages],
        form_kwargs={'measure_label': measure_label},
    )


class SetCountForm(forms.Form):
    sets = sets_field()


class ExerciseSetup:
    """Séries e etapas de um exercício que está entrando na ficha."""

    def __init__(self, key, measure_label, data=None):
        prefix = f'exercise{key}'
        self.form = SetCountForm(data, prefix=prefix)
        self.stages = build_stage_formset(
            measure_label, [], f'{prefix}-stages', data
        )

    def is_valid(self):
        # Valida os dois para mostrar todos os erros de uma vez.
        return all([self.form.is_valid(), self.stages.is_valid()])


class ExercisePicker(RecordPicker):
    """Cada exercício escolhido já pede as séries, as repetições e a carga."""

    option_template = 'workouts/includes/exercise_setup.html'
    css_class = 'exercise-picker'
    # O formulário troca pelos dados enviados.
    get_setup = ExerciseSetup

    def get_mold(self):
        # O record-picker.js troca pelo número e pela medida do exercício.
        return {'setup': ExerciseSetup('__record__', '__kind__')}

    def get_chosen(self, value):
        return [
            {**option, 'setup': self.get_setup(option['pk'], option['kind_label'])}
            for option in super().get_chosen(value)
        ]


class SheetExercisesAddForm(forms.Form):
    """Vários exercícios de uma vez, cada um com as suas séries e cargas."""

    exercises = forms.ModelMultipleChoiceField(
        label=_('Exercícios'),
        queryset=Exercise.objects.none(),
        widget=ExercisePicker(
            'exercise_search',
            _('Escolher exercícios'),
            _('Nome ou grupo muscular'),
            multiple=True,
        ),
    )

    def __init__(self, *args, teacher, search_url=None, **kwargs):
        """Sem professor, só a biblioteca comum."""
        super().__init__(*args, **kwargs)
        self.setups = {}
        field = self.fields['exercises']
        field.queryset = Exercise.objects.available_to(teacher).select_related(
            'muscle_group'
        )
        field.widget.get_setup = self.get_setup
        if search_url:
            field.widget.url_name = search_url

    def get_setup(self, key, measure_label):
        if key not in self.setups:
            self.setups[key] = ExerciseSetup(
                key, measure_label, self.data if self.is_bound else None
            )
        return self.setups[key]

    def clean(self):
        data = super().clean()
        setups = [
            self.get_setup(item.pk, item.get_measure_display())
            for item in data.get('exercises', [])
        ]
        if not all([setup.is_valid() for setup in setups]):
            raise forms.ValidationError(
                gettext('Confira as séries e as cargas dos exercícios.')
            )
        return data

    def get_items(self):
        """Exercício, quantidade de séries e etapas, na ordem da escolha."""
        by_key = {item.pk: item for item in self.cleaned_data['exercises']}
        keys = dict.fromkeys(map(int, self.data.getlist('exercises')))
        return [
            (
                by_key[key],
                self.setups[key].form.cleaned_data['sets'],
                self.setups[key].stages.get_stages(),
            )
            for key in keys
        ]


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
            for planned in self.get_planned(item):
                key = (planned.set_number, planned.stage)
                performed, load = rows.get(key) or self.get_expected(
                    planned, rows
                )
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

    def get_planned(self, item):
        return item.prescribed_sets.all()

    def get_expected(self, planned, rows):
        """Repetições e carga que já vêm no campo."""
        return planned.target, planned.load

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
                    for planned in self.get_planned(item)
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
                    for planned in self.get_planned(item)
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


class GuidedSetForm(PerformedForm):
    """Uma série só, com os botões de mais e menos."""

    # Quanto cada toque muda, conforme a medida do exercício.
    steps = {Measure.REPS: 1, Measure.TIME: 5, Measure.DISTANCE: 50}

    def __init__(self, *args, item, set_number, **kwargs):
        self.set_number = set_number
        super().__init__(*args, items=[item], **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs['data-step'] = (
                1 if name.startswith('load') else self.steps[item.exercise.measure]
            )

    def get_planned(self, item):
        return [
            planned
            for planned in super().get_planned(item)
            if planned.set_number == self.set_number
        ]

    def get_expected(self, planned, rows):
        """A carga mudada na série anterior vale também para esta."""
        target, load = super().get_expected(planned, rows)
        item = self.items[0]
        previous = next(
            (
                row
                for row in item.rows or []
                if (row.set_number, row.stage)
                == (self.set_number - 1, planned.stage)
            ),
            None,
        )
        if previous and previous.performed and (
            previous.load != previous.target_load
        ):
            load = previous.load
        # Carga inteira aparece sem as casas decimais.
        if load is not None and load == int(load):
            load = int(load)
        return target, load

    def describe(self):
        """O que vem nesta série, em uma linha."""
        item = self.items[0]
        rows = {(row.set_number, row.stage): row for row in item.rows or []}
        return ' + '.join(
            describe_stage(
                item.exercise.measure, *self.get_expected(planned, rows)
            )
            for planned in self.get_planned(item)
        )
