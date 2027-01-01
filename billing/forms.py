from django import forms
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from scheduling.forms import date_input

from .models import (
    BillingKind,
    BillingPlan,
    BillingRelease,
    BillingSettings,
    Charge,
    Package,
)
from .services import has_open_monthly_charge


def money_widget():
    return forms.TextInput(attrs={'inputmode': 'decimal'})


class LocalizedAmountMixin:
    """Aceita o valor com vírgula."""

    def localize_amount(self):
        field = self.fields['amount']
        field.localize = True
        field.widget = money_widget()
        field.widget.is_localized = True


class BillingSettingsForm(forms.ModelForm):
    class Meta:
        model = BillingSettings
        fields = ['tolerance_days', 'due_rule', 'due_day']


class BillingPlanForm(LocalizedAmountMixin, forms.ModelForm):
    # Em que formas de cobrança cada campo é usado.
    kinds_by_field = {
        'amount': [
            BillingKind.MONTHLY,
            BillingKind.SINGLE,
            BillingKind.PER_LESSON,
        ],
        'first_due_date': [BillingKind.MONTHLY],
        'due_rule': [BillingKind.MONTHLY],
        'due_day': [BillingKind.MONTHLY, BillingKind.PER_LESSON],
    }

    first_due_date = forms.DateField(
        label=_('Vencimento da primeira mensalidade'),
        required=False,
        widget=date_input(),
    )

    class Meta:
        model = BillingPlan
        fields = ['kind', 'amount', 'due_rule', 'due_day']
        help_texts = {
            'amount': _(
                'Da mensalidade, da aula avulsa ou de cada aula atendida.'
            ),
            'due_day': _('Em branco, vale o dia padrão.'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.localize_amount()
        self.fields['due_rule'].choices = [
            ('', gettext('Minha regra padrão')),
            *[c for c in self.fields['due_rule'].choices if c[0]],
        ]
        self.previous_kind = self.instance.kind if self.instance.pk else None
        self.needs_due_date = not has_open_monthly_charge(self.instance.link)
        if not self.needs_due_date:
            del self.fields['first_due_date']
        # Lido por static/js/billing-kind.js.
        for name, kinds in self.kinds_by_field.items():
            if name in self.fields:
                self.fields[name].widget.attrs['data-kinds'] = ' '.join(kinds)

    def clean(self):
        data = super().clean()
        kind = data.get('kind')
        if kind in (BillingKind.FREE, BillingKind.PACKAGE):
            # O valor pode ter vindo do plano que o aluno escolheu ou da
            # forma anterior; no pacote, ele é informado em cada um.
            return {**data, 'amount': None, 'due_rule': '', 'due_day': None}
        if (
            kind
            and 'amount' not in self.errors
            and not data.get('amount')
        ):
            self.add_error('amount', gettext('Informe o valor.'))
        if (
            kind == BillingKind.MONTHLY
            and self.needs_due_date
            and 'first_due_date' not in self.errors
            and not data.get('first_due_date')
        ):
            self.add_error(
                'first_due_date',
                gettext('Informe o primeiro vencimento.'),
            )
        return data


class ChargeForm(LocalizedAmountMixin, forms.ModelForm):
    class Meta:
        model = Charge
        fields = ['description', 'amount', 'due_date']
        widgets = {'due_date': date_input()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.localize_amount()

    def save(self, commit=True):
        if 'due_date' in self.changed_data:
            self.instance.due_day = self.cleaned_data['due_date'].day
        return super().save(commit)


class PackageForm(forms.ModelForm):
    """Prorrogar é mudar a validade."""

    class Meta:
        model = Package
        fields = ['lessons', 'expires_on']
        widgets = {'expires_on': date_input()}

    def clean_lessons(self):
        lessons = self.cleaned_data['lessons']
        used = self.instance.uses.count() if self.instance.pk else 0
        if lessons < used:
            raise forms.ValidationError(
                gettext('Já foram usadas %(used)s aulas.')
                % {'used': used}
            )
        return lessons


class PackageCreateForm(LocalizedAmountMixin, PackageForm):
    amount = Charge._meta.get_field('amount').formfield()
    due_date = forms.DateField(
        label=_('Vencimento do pagamento'), widget=date_input()
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.localize_amount()


class ReleaseForm(forms.ModelForm):
    class Meta:
        model = BillingRelease
        fields = ['until']
        widgets = {'until': date_input()}

    def clean_until(self):
        until = self.cleaned_data['until']
        if until < timezone.localdate():
            raise forms.ValidationError(
                gettext('Informe hoje ou um dia futuro.')
            )
        return until


class PaymentForm(forms.Form):
    """Sem data informada, o pagamento é de hoje."""

    paid_on = forms.DateField(
        label=_('Paga em'), required=False, widget=date_input()
    )

    def clean_paid_on(self):
        paid_on = self.cleaned_data['paid_on'] or timezone.localdate()
        if paid_on > timezone.localdate():
            raise forms.ValidationError(gettext('A data não pode ser futura.'))
        return paid_on
