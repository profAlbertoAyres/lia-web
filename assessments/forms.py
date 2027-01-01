from django import forms
from django.utils import timezone
from django.utils.translation import gettext

from accounts.forms import UserPhotoForm
from scheduling.forms import date_input

from .models import Assessment, AssessmentPhoto, Interview


class InterviewForm(forms.ModelForm):
    class Meta:
        model = Interview
        fields = [*Interview.TEXT_FIELDS, *Interview.PARQ_FIELDS]
        widgets = {
            name: forms.Textarea(attrs={'rows': 2})
            for name in Interview.TEXT_FIELDS
        }

    def get_text_fields(self):
        return [self[name] for name in Interview.TEXT_FIELDS]

    def get_parq_fields(self):
        return [self[name] for name in Interview.PARQ_FIELDS]


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ['date', 'weight', 'height', *Assessment.MEASURES, 'notes']
        widgets = {
            'date': date_input(),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ['weight', 'height', *Assessment.MEASURES]:
            field = self.fields[name]
            field.localize = True
            field.widget = forms.TextInput(attrs={'inputmode': 'decimal'})
            field.widget.is_localized = True
        for position, label in AssessmentPhoto.Position.choices:
            self.fields[f'photo_{position}'] = forms.ImageField(
                label=gettext('Foto: %(label)s') % {'label': label.lower()},
                required=False,
                widget=forms.FileInput(attrs={'accept': 'image/*'}),
            )

    def clean_date(self):
        date = self.cleaned_data['date']
        if date > timezone.localdate():
            raise forms.ValidationError(gettext('A data não pode ser futura.'))
        return date

    def clean(self):
        data = super().clean()
        for name, upload in self.get_photos().items():
            if upload and upload.size > UserPhotoForm.MAX_PHOTO_BYTES:
                self.add_error(
                    f'photo_{name}', gettext('A foto deve ter no máximo 5 MB.')
                )
        return data

    def get_photos(self):
        return {
            position: self.cleaned_data.get(f'photo_{position}')
            for position in AssessmentPhoto.Position.values
        }

    def get_main_fields(self):
        return [self[name] for name in ['date', 'weight', 'height']]

    def get_measure_fields(self):
        return [self[name] for name in Assessment.MEASURES]

    def get_photo_fields(self):
        return [
            self[f'photo_{name}'] for name in AssessmentPhoto.Position.values
        ]
