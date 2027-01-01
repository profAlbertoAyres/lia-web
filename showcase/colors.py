"""Cores da página do professor e a conta de contraste (WCAG 2).

A mesma conta está em static/js/page-theme.js, que mostra a prévia.
"""
from django.utils.translation import gettext_lazy as _

MIN_CONTRAST = 4.5

COLOR_FIELDS = ['background', 'surface', 'text', 'primary', 'accent']

PALETTES = [
    (_('Roxo'), ['#faf6ee', '#ffffff', '#2b2433', '#35204a', '#c9a45c']),
    (_('Azul'), ['#f3f6fa', '#ffffff', '#14294a', '#2a5c9a', '#e0a03c']),
    (_('Grafite'), ['#f5f5f4', '#ffffff', '#22262b', '#4a5560', '#e08a2e']),
    (_('Verde'), ['#f4f7f2', '#ffffff', '#16352b', '#2c6b54', '#d3a84c']),
    (_('Vinho'), ['#faf5f2', '#ffffff', '#46141f', '#8a2f41', '#cfa35a']),
    (_('Petróleo'), ['#f1f7f8', '#ffffff', '#0f3540', '#1f6b7c', '#e59a55']),
]

# Letra e fundo que aparecem juntos. Nos botões e nas etiquetas, a letra é
# escolhida pelo sistema.
TEXT_PAIRS = [
    ('text', 'background', _('Texto no fundo da página')),
    ('text', 'surface', _('Texto nos cartões')),
    ('primary', 'background', _('Links no fundo da página')),
    ('primary', 'surface', _('Links e preços nos cartões')),
]


def get_luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def get_contrast(first, second):
    lighter, darker = sorted(
        [get_luminance(first), get_luminance(second)], reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def get_text_color(background):
    """Branco ou preto, o que der mais contraste."""
    return max(
        ['#ffffff', '#000000'],
        key=lambda color: get_contrast(color, background),
    )
