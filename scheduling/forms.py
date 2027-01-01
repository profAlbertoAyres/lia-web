import datetime

from django import forms
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import LinkStatus, TeacherStudent

from .models import (
    ScheduleSettings,
    StudentDuration,
    TimeOff,
    Weekday,
    WorkingHours,
)
from .services import get_weekly_slots

WEEKDAY_CHOICES = Weekday.choices


def date_input():
    return forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})


def time_input():
    return forms.TimeInput(format='%H:%M', attrs={'type': 'time'})


def weekdays_field(label=_('Dias da semana')):
    return forms.TypedMultipleChoiceField(
        label=label,
        choices=WEEKDAY_CHOICES,
        coerce=int,
        widget=forms.CheckboxSelectMultiple,
    )


class ScheduleSettingsForm(forms.ModelForm):
    class Meta:
        model = ScheduleSettings
        fields = ['lesson_minutes', 'capacity', 'cancel_hours']


class WorkingHoursForm(forms.Form):
    """O mesmo período pode ser criado em vários dias de uma vez."""

    weekdays = weekdays_field()
    start_time = forms.TimeField(label=_('Das'), widget=time_input())
    end_time = forms.TimeField(label=_('Até'), widget=time_input())

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher

    def clean(self):
        data = super().clean()
        start, end = data.get('start_time'), data.get('end_time')
        if not (start and end and data.get('weekdays')):
            return data
        if end <= start:
            self.add_error(
                'end_time',
                gettext('O fim deve ser depois do início.'),
            )
        elif self.teacher.working_hours.filter(
            weekday__in=data['weekdays'],
            start_time__lt=end,
            end_time__gt=start,
        ).exists():
            raise forms.ValidationError(
                gettext('Um desses dias já tem atendimento neste período.')
            )
        return data

    def save(self):
        data = self.cleaned_data
        WorkingHours.objects.bulk_create(
            WorkingHours(
                teacher=self.teacher,
                weekday=weekday,
                start_time=data['start_time'],
                end_time=data['end_time'],
            )
            for weekday in data['weekdays']
        )


class TimeOffForm(forms.ModelForm):
    class Meta:
        model = TimeOff
        fields = ['start_date', 'end_date', 'reason']
        widgets = {'start_date': date_input(), 'end_date': date_input()}
        labels = {'reason': _('Motivo (opcional)')}


class TeacherLinkField(forms.ModelChoiceField):
    def label_from_instance(self, link):
        return str(link.student)


class LinkForm(forms.Form):
    """Base dos formulários em que o professor escolhe um aluno dele."""

    link = TeacherLinkField(
        label=_('Aluno'),
        queryset=TeacherStudent.objects.none(),
        empty_label=_('Selecione'),
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['link'].queryset = (
            TeacherStudent.objects.for_teacher(teacher)
            .filter(status=LinkStatus.APPROVED)
            .select_related('student__user', 'teacher__user')
            .order_by('student__user__name')
        )


class LessonForm(LinkForm):
    date = forms.DateField(label=_('Dia'), widget=date_input())
    time = forms.TimeField(label=_('Horário'), widget=time_input())


class FixedLessonForm(LinkForm):
    weekdays = weekdays_field()
    time = forms.TimeField(label=_('Horário'), widget=time_input())
    start_date = forms.DateField(label=_('A partir de'), widget=date_input())

    def get_slots(self):
        data = self.cleaned_data
        return [(weekday, data['time']) for weekday in data['weekdays']]


class FixedRequestForm(forms.Form):
    """O aluno escolhe entre os horários da semana padrão."""

    slots = forms.MultipleChoiceField(
        label=_('Escolha um ou mais horários'),
        widget=forms.CheckboxSelectMultiple,
    )
    start_date = forms.DateField(label=_('A partir de'), widget=date_input())

    def __init__(self, *args, link, **kwargs):
        super().__init__(*args, **kwargs)
        self.slots = {
            f'{weekday}-{time:%H:%M}': (weekday, time)
            for weekday, time in get_weekly_slots(link)
        }
        self.fields['slots'].choices = [
            (key, f'{Weekday(weekday).label}, {time:%H:%M}')
            for key, (weekday, time) in self.slots.items()
        ]

    def clean_start_date(self):
        date = self.cleaned_data['start_date']
        today = timezone.localdate()
        if date < today:
            raise forms.ValidationError(
                gettext('Informe hoje ou um dia futuro.')
            )
        if date > today + datetime.timedelta(days=90):
            raise forms.ValidationError(
                gettext('Informe um dia nos próximos 90 dias.')
            )
        return date

    def get_slots(self):
        return [self.slots[key] for key in self.cleaned_data['slots']]


class StudentDurationForm(forms.ModelForm):
    """Em branco, vale a duração padrão do professor."""

    class Meta:
        model = StudentDuration
        fields = ['lesson_minutes']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['lesson_minutes'].required = False
        self.fields['lesson_minutes'].help_text = gettext(
            'Em branco, vale a duração padrão da sua agenda.'
        )

    def save(self):
        if self.cleaned_data['lesson_minutes']:
            return super().save()
        if self.instance.pk:
            self.instance.delete()
        return None
