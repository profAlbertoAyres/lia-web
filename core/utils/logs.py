import logging
import re

EMAIL = re.compile(r'[^\s@\'"<>(){}\[\],;:=]+@[^\s@\'"<>(){}\[\],;:=]+')


class PrivateFormatter(logging.Formatter):
    """Tira os e-mails do registro, inclusive os que vêm na mensagem de erro."""

    def format(self, record):
        return EMAIL.sub('[e-mail]', super().format(record))
