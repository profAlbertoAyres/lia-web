"""E-mail no terminal, só para o desenvolvimento."""

from django.core.mail.backends.base import BaseEmailBackend


class EmailBackend(BaseEmailBackend):
    """Mostra o texto como a pessoa o lê, com o link inteiro.

    O do Django mostra a mensagem codificada, que corta os links em duas linhas.
    """

    def __init__(self, *args, alias=None, **kwargs):
        # O settings envia também as opções de SMTP, que aqui não são usadas.
        super().__init__(alias=alias)

    def send_messages(self, email_messages):
        for message in email_messages:
            print('=' * 79)
            print('Para:', ', '.join(message.to))
            print('Assunto:', message.subject)
            print()
            print(message.body)
            print('=' * 79, flush=True)
        return len(email_messages)
