from django import forms
from django.utils import timezone

from accounts.forms import UserPhotoForm
from accounts.models import TeacherProfile
from billing.forms import LocalizedAmountMixin

from .models import ContactMessage, Photo, Plan, Video


class AuthorizationMixin(forms.Form):
    authorization = forms.BooleanField(
        label='Declaro que tenho autorização de todas as pessoas que aparecem.'
    )

    def save(self, commit=True):
        self.instance.authorized_at = timezone.now()
        return super().save(commit)


class PhotoForm(AuthorizationMixin, UserPhotoForm):
    class Meta:
        model = Photo
        fields = ['photo']


class VideoForm(AuthorizationMixin, forms.ModelForm):
    class Meta:
        model = Video
        fields = ['title', 'url']


class PlanForm(LocalizedAmountMixin, forms.ModelForm):
    class Meta:
        model = Plan
        fields = ['name', 'description', 'amount', 'period', 'included']
        widgets = {'included': forms.Textarea(attrs={'rows': 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.localize_amount()
        self.fields['amount'].min_value = 0

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount is not None and amount <= 0:
            raise forms.ValidationError('Informe um valor maior que zero.')
        return amount


class WhatsappForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['show_whatsapp']


class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ['name', 'phone', 'email', 'text']
        widgets = {'text': forms.Textarea(attrs={'rows': 5})}
