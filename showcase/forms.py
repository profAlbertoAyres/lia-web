from django import forms
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.forms import UserPhotoForm
from accounts.models import TeacherProfile
from billing.forms import LocalizedAmountMixin

from .colors import COLOR_FIELDS, MIN_CONTRAST, TEXT_PAIRS, get_contrast
from .models import ContactMessage, PageTheme, Photo, Plan, Video


class AuthorizationMixin(forms.Form):
    authorization = forms.BooleanField(
        label=_(
            'Declaro que tenho autorização de todas as pessoas que aparecem.'
        )
    )

    def save(self, commit=True):
        self.instance.authorized_at = timezone.now()
        return super().save(commit)


class PhotoForm(AuthorizationMixin, UserPhotoForm):
    class Meta:
        model = Photo
        fields = ['photo', 'title', 'text']
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}


class VideoForm(AuthorizationMixin, forms.ModelForm):
    class Meta:
        model = Video
        fields = ['title', 'text', 'url']
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}


class PhotoCaptionForm(forms.ModelForm):
    class Meta(PhotoForm.Meta):
        fields = ['title', 'text']


class VideoCaptionForm(forms.ModelForm):
    class Meta(VideoForm.Meta):
        fields = ['title', 'text']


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
            raise forms.ValidationError(
                gettext('Informe um valor maior que zero.')
            )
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


class PageThemeForm(forms.ModelForm):
    # Folga para foto de celular: o sistema reduz ao salvar.
    MAX_IMAGE_BYTES = 10 * 1024 * 1024
    IMAGE_HINTS = {
        'cover': _(
            'Tamanho sugerido: 1920 × 640 px, com a pessoa ou o assunto no '
            'centro. No celular, aparece só a parte central.'
        ),
        'logo': _(
            'Tamanho sugerido: 600 × 200 px (horizontal) ou 512 × 512 px '
            '(quadrada), em PNG com fundo transparente.'
        ),
    }

    class Meta:
        model = PageTheme
        fields = [*COLOR_FIELDS, 'cover', 'logo']
        widgets = {
            **{
                name: forms.TextInput(
                    attrs={
                        'type': 'color',
                        'class': 'form-control form-control-color',
                    }
                )
                for name in COLOR_FIELDS
            },
            # Largura mínima para ficar nítida, lida por page-theme.js.
            'cover': forms.FileInput(
                attrs={
                    'class': 'form-control',
                    'accept': 'image/*',
                    'data-min-width': 1296,
                }
            ),
            'logo': forms.FileInput(
                attrs={
                    'class': 'form-control',
                    'accept': 'image/*',
                    'data-min-width': 300,
                }
            ),
        }

    def color_fields(self):
        return [self[name] for name in COLOR_FIELDS]

    def image_fields(self):
        """Campo, imagem já salva e tamanho sugerido."""
        return [
            (self[name], self.initial.get(name), hint)
            for name, hint in self.IMAGE_HINTS.items()
        ]

    def is_removed(self, name):
        """Marcou “Remover” e não enviou outra imagem."""
        return f'{name}-clear' in self.data and name not in self.changed_data

    def clean_image_size(self, name):
        image = self.cleaned_data[name]
        if (
            image
            and name in self.changed_data
            and image.size > self.MAX_IMAGE_BYTES
        ):
            raise forms.ValidationError(
                gettext('A imagem deve ter no máximo 10 MB.')
            )
        return image

    def clean_cover(self):
        return self.clean_image_size('cover')

    def clean_logo(self):
        return self.clean_image_size('logo')

    def clean(self):
        data = super().clean()
        for letter, back, label in TEXT_PAIRS:
            if (
                letter in data
                and back in data
                and get_contrast(data[letter], data[back]) < MIN_CONTRAST
            ):
                self.add_error(
                    None,
                    gettext(
                        '%(label)s: difícil de ler. Mude uma das duas '
                        'cores.'
                    )
                    % {'label': label},
                )
        return data
