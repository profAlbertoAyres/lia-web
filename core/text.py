import unicodedata


def fold_text(text):
    """Texto para comparar nomes sem diferenciar acento nem maiúscula."""
    decomposed = unicodedata.normalize('NFKD', text)
    return ''.join(
        char for char in decomposed if not unicodedata.combining(char)
    ).casefold()


def matches(query, *values):
    """Diz se algum dos valores contém o texto pesquisado.

    Feito no Python porque o SQLite não trata bem nomes com acento.
    """
    return fold_text(query) in fold_text('\n'.join(values))


def only_digits(text):
    return ''.join(filter(str.isdigit, text))
