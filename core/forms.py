"""Apoio aos formulários: endereço (includes/address_fields.html) e opções."""

from django import forms

from .models import ADDRESS_FIELDS


def address_formfields(model):
    """Campos do endereço para um formulário de outra tabela."""
    return {
        name: model._meta.get_field(name).formfield()
        for name in ADDRESS_FIELDS
    }


def require_address(form):
    """Só o complemento continua opcional: nem todo endereço tem."""
    for name in ADDRESS_FIELDS:
        form.fields[name].required = name != 'complement'


class ChoiceButtons(forms.CheckboxSelectMultiple):
    """Opções como botões só com o texto (includes/choice_grid.html)."""

    def __init__(self, attrs=None, choices=()):
        # Classe do Bootstrap que esconde a caixa e deixa só o botão.
        super().__init__({'class': 'btn-check', **(attrs or {})}, choices)

    def longest_label(self):
        """Letras do maior nome, que define a largura dos botões."""
        return max((len(str(label)) for _, label in self.choices), default=0)
