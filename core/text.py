import unicodedata


def fold_text(text):
    """Texto para comparar nomes sem diferenciar acento nem maiúscula."""
    decomposed = unicodedata.normalize('NFKD', text)
    return ''.join(
        char for char in decomposed if not unicodedata.combining(char)
    ).casefold()
