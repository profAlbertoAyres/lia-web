"""Apoio aos formulários com endereço (includes/address_fields.html)."""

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
