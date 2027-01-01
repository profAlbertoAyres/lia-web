"""Campo que escolhe registros em uma janela de pesquisa."""

from django import forms
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe


class RecordPicker(forms.Widget):
    """Botão que abre a janela (includes/record_picker.html, record-picker.js).

    Usar em `ModelChoiceField` ou, com `multiple`, `ModelMultipleChoiceField`.
    O modelo precisa de `as_option()`, e a pesquisa vem de uma
    `RecordSearchView` com os mesmos registros do `queryset` do campo.
    """

    template_name = 'includes/record_picker.html'

    def __init__(
        self, url_name, button, placeholder, multiple=False, attrs=None
    ):
        super().__init__(attrs)
        self.url_name = url_name
        self.button = button
        self.placeholder = placeholder
        self.multiple = multiple

    def value_from_datadict(self, data, files, name):
        return data.getlist(name) if self.multiple else data.get(name)

    def use_required_attribute(self, initial):
        # O campo enviado é escondido: o servidor confere.
        return False

    def get_chosen(self, value):
        """Os registros escolhidos, na ordem da escolha."""
        values = value if isinstance(value, list | tuple) else [value]
        keys = [str(item) for item in values if str(item).isdecimal()]
        if not keys:
            return []
        records = {
            str(record.pk): record
            for record in self.choices.queryset.filter(pk__in=keys)
        }
        return [records[key].as_option() for key in keys if key in records]

    def render(self, name, value, attrs=None, renderer=None):
        attrs = self.build_attrs(self.attrs, attrs)
        context = {
            'name': name,
            'id': attrs.get('id', f'id_{name}'),
            'is_invalid': 'is-invalid' in attrs.get('class', ''),
            'described_by': attrs.get('aria-describedby'),
            'chosen': self.get_chosen(value),
            'url_name': self.url_name,
            'button': self.button,
            'placeholder': self.placeholder,
            'multiple': self.multiple,
        }
        return mark_safe(render_to_string(self.template_name, context))
