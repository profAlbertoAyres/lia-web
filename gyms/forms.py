from django import forms
from django.utils.translation import gettext

from accounts.forms import RejectionForm
from core.forms import require_address
from core.models import ADDRESS_FIELDS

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


class GymRejectionForm(RejectionForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reason'].help_text = gettext(
            'O professor verá este motivo.'
        )
