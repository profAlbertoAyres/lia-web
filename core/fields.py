"""Telefone e CREF: gravados sem máscara e mostrados formatados."""

import re

from django import forms
from django.core.validators import RegexValidator
from django.db import models

from .text import only_digits

STATES = (
    'AC|AL|AM|AP|BA|CE|DF|ES|GO|MA|MG|MS|MT|PA|PB|PE|PI|PR|RJ|RN|RO|RR|RS|'
    'SC|SE|SP|TO'
)

validate_phone = RegexValidator(
    r'^[1-9]{2}(9[0-9]{8}|[2-5][0-9]{7})\Z',
    'Informe o telefone com DDD, como (11) 98765-4321.',
)
validate_cref = RegexValidator(
    rf'^[0-9]{{6}}[GP]({STATES})\Z',
    'Informe o CREF completo, como 012345-G/SP.',
)


def clean_phone(value):
    digits = only_digits(value)
    # Código do Brasil, comum no preenchimento automático do celular.
    if len(digits) in (12, 13) and digits.startswith('55'):
        return digits[2:]
    return digits


def clean_cref(value):
    return re.sub(r'[\W_]', '', value).upper()


def format_phone(value):
    """Aplica a máscara; valor fora do padrão volta como está."""
    return re.sub(r'^([0-9]{2})([0-9]{4,5})([0-9]{4})\Z', r'(\1) \2-\3', value)


def format_cref(value):
    return re.sub(r'^([0-9]{6})([A-Z])([A-Z]{2})\Z', r'\1-\2/\3', value)


class PhoneFormField(forms.CharField):
    # No celular, abre o teclado de números.
    widget = forms.TelInput
    default_validators = [validate_phone]

    def to_python(self, value):
        return clean_phone(super().to_python(value))

    def prepare_value(self, value):
        return format_phone(value) if value else value

    def widget_attrs(self, widget):
        # Lido por static/js/input-mask.js.
        return super().widget_attrs(widget) | {'data-mask': 'phone'}


class CrefFormField(forms.CharField):
    default_validators = [validate_cref]

    def to_python(self, value):
        return clean_cref(super().to_python(value))

    def prepare_value(self, value):
        return format_cref(value) if value else value

    def widget_attrs(self, widget):
        return super().widget_attrs(widget) | {
            'data-mask': 'cref',
            'autocapitalize': 'characters',
            'autocomplete': 'off',
            'spellcheck': 'false',
        }


class PhoneField(models.CharField):
    default_validators = [validate_phone]

    def to_python(self, value):
        value = super().to_python(value)
        return clean_phone(value) if value else value

    def formfield(self, **kwargs):
        return super().formfield(**{'form_class': PhoneFormField, **kwargs})


class CrefField(models.CharField):
    default_validators = [validate_cref]

    def to_python(self, value):
        value = super().to_python(value)
        return clean_cref(value) if value else value

    def formfield(self, **kwargs):
        return super().formfield(**{'form_class': CrefFormField, **kwargs})
