from django import forms
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.forms import RejectionForm
from core.forms import require_address
from core.models import ADDRESS_FIELDS
from core.pickers import RecordPicker

from .models import Gym


class GymForm(forms.ModelForm):
    class Meta:
        model = Gym
        fields = [
            'name',
            'phone',
            'instagram',
            *ADDRESS_FIELDS,
            'latitude',
            'longitude',
        ]
        # Preenchidas pelo mapa (static/js/map-picker.js).
        widgets = {
            'latitude': forms.HiddenInput,
            'longitude': forms.HiddenInput,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        require_address(self)


class GymJoinForm(forms.Form):
    gyms = forms.ModelMultipleChoiceField(
        label=_('Academias'),
        queryset=Gym.objects.none(),
        widget=RecordPicker(
            'gym_search',
            _('Adicionar academias'),
            _('Nome, bairro ou cidade'),
            multiple=True,
        ),
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['gyms'].queryset = Gym.objects.joinable_by(teacher)


class GymRejectionForm(RejectionForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reason'].help_text = gettext(
            'O professor verá este motivo.'
        )
