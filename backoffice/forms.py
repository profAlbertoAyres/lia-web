from django import forms


class RejectionForm(forms.Form):
    reason = forms.CharField(
        label='Motivo da recusa',
        help_text='O motivo será enviado por e-mail à pessoa.',
        widget=forms.Textarea(attrs={'rows': 4}),
    )
