from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.models import Modality, ServiceMode, TeacherProfile
from core.forms import ChoiceButtons


class TeacherFilterForm(forms.Form):
    """Filtros da vitrine: só as opções que algum professor atende."""

    service_modes = forms.ModelMultipleChoiceField(
        label=_('Atendimento'),
        queryset=ServiceMode.objects.none(),
        widget=ChoiceButtons,
        required=False,
    )
    modalities = forms.ModelMultipleChoiceField(
        label=_('Modalidades'),
        queryset=Modality.objects.none(),
        widget=ChoiceButtons,
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        teachers = TeacherProfile.objects.open_to_students()
        for name, model in [
            ('service_modes', ServiceMode),
            ('modalities', Modality),
        ]:
            self.fields[name].queryset = model.objects.filter(
                is_active=True, teachers__in=teachers
            ).distinct()

    def filter(self, teachers):
        """Cada opção marcada restringe: o professor atende a todas."""
        self.is_valid()
        for name in self.fields:
            for option in self.cleaned_data.get(name, []):
                teachers = teachers.filter(**{name: option})
        return teachers
