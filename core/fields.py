"""Telefone, CREF e CEP: gravados sem máscara e mostrados formatados."""

import re

from django import forms
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from .enums import State
from .text import only_digits

STATES = '|'.join(State.values)

validate_phone = RegexValidator(
    r'^[1-9]{2}(9[0-9]{8}|[2-5][0-9]{7})\Z',
    _('Informe o telefone com DDD, como (11) 98765-4321.'),
)
validate_cref = RegexValidator(
    rf'^[0-9]{{6}}[GP]({STATES})\Z',
    _('Informe o CREF completo, como 012345-G/RO.'),
)

validate_zip_code = RegexValidator(
    r'^[0-9]{8}\Z', _('Informe o CEP com 8 números, como 76960-000.')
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


def format_zip_code(value):
    return re.sub(r'^([0-9]{5})([0-9]{3})\Z', r'\1-\2', value)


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


class ZipCodeFormField(forms.CharField):
    default_validators = [validate_zip_code]

    def to_python(self, value):
        return only_digits(super().to_python(value))

    def prepare_value(self, value):
        return format_zip_code(value) if value else value

    def widget_attrs(self, widget):
        # Lido também por static/js/zip-lookup.js.
        return super().widget_attrs(widget) | {
            'data-mask': 'zip',
            'inputmode': 'numeric',
            'autocomplete': 'postal-code',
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


class ZipCodeField(models.CharField):
    default_validators = [validate_zip_code]

    def to_python(self, value):
        value = super().to_python(value)
        return only_digits(value) if value else value

    def formfield(self, **kwargs):
        return super().formfield(**{'form_class': ZipCodeFormField, **kwargs})
