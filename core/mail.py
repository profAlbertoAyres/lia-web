"""E-mail no terminal, só para o desenvolvimento."""

from django.core.mail.backends.console import EmailBackend


class ReadableConsoleBackend(EmailBackend):
    """Mostra o texto como a pessoa o lê.

    O do Django mostra a mensagem codificada, que corta os links em duas linhas.
    """

    def write_message(self, message):
        self.stream.write(
            f'Assunto: {message.subject}\n'
            f'Para: {", ".join(message.to)}\n\n'
            f'{message.body}\n{"-" * 79}\n'
        )
