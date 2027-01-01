"""Envio de e-mail em texto e em HTML, com o visual do sistema."""

import re

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string


def send_email(to, subject, template_name, context, button='', reply_to=None):
    """O texto do e-mail fica só no modelo `.txt`; o HTML é montado dele.

    O parágrafo que só tem o endereço de `context['url']` vira o botão.
    """
    text = render_to_string(template_name, context).strip()
    paragraphs = re.split(r'\n\s*\n', text)
    html = render_to_string(
        'includes/email.html',
        {
            'subject': subject,
            # O último é a assinatura, que no HTML já está no topo.
            'paragraphs': paragraphs[:-1],
            'url': context.get('url'),
            'button': button,
        },
    )
    message = EmailMultiAlternatives(
        subject, text, to=[to], reply_to=reply_to
    )
    message.attach_alternative(html, 'text/html')
    message.send()
