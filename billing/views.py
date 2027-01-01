from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)

from accounts.models import LinkStatus, TeacherStudent
from core.mixins import StudentRequiredMixin, TeacherRequiredMixin
from core.text import matches

from .forms import (
    BillingPlanForm,
    BillingSettingsForm,
    ChargeForm,
    PackageCreateForm,
    PackageForm,
    PaymentForm,
    ReleaseForm,
)
from .models import (
    BillingKind,
    BillingPlan,
    BillingRelease,
    Charge,
    Package,
    get_plan,
    get_settings,
)
from .services import (
    create_package,
    get_access,
    get_balance,
    get_suggested_plan,
    is_released,
    notify_plan,
    pay_charge,
    set_plan,
    undo_payment,
    update_per_lesson_charges,
    use_packages,
)


class TeacherBillingMixin(TeacherRequiredMixin):
    def get_charges(self):
        return Charge.objects.for_teacher(self.teacher).select_related(
            'link__student__user', 'link__teacher__user'
        )

    def get_links(self):
        """As cobranças continuam visíveis depois do fim do vínculo."""
        return (
            TeacherStudent.objects.for_teacher(self.teacher)
            .filter(status__in=[LinkStatus.APPROVED, LinkStatus.ENDED])
            .select_related('student__user', 'teacher__user')
        )

    def get_link(self):
        return get_object_or_404(self.get_links(), pk=self.kwargs['pk'])


class ChargeListView(TeacherBillingMixin, ListView):
    template_name = 'billing/charge_list.html'
    context_object_name = 'charges'
    paginate_by = 20
    tabs = {
        'overdue': _('Em atraso'),
        'open': _('A vencer'),
        'paid': _('Pagas'),
    }

    def get_queryset(self):
        for link in self.get_links().filter(
            status=LinkStatus.APPROVED,
            billing_plan__kind=BillingKind.PER_LESSON,
        ):
            update_per_lesson_charges(link)
        self.tab = self.request.GET.get('tab')
        if self.tab not in self.tabs:
            self.tab = 'overdue'
        self.query = self.request.GET.get('q', '').strip()
        self.results = {
            tab: [
                charge
                for charge in getattr(self.get_charges(), tab)().order_by(
                    '-paid_on' if tab == 'paid' else 'due_date', 'pk'
                )
                if matches(
                    self.query,
                    str(charge.link.student),
                    charge.description,
                )
            ]
            for tab in self.tabs
        }
        return self.results[self.tab]

    def get_query_string(self, tab):
        params = {'tab': tab}
        if self.query:
            params['q'] = self.query
        return urlencode(params)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            tab=self.tab,
            query=self.query,
            page_extra=self.get_query_string(self.tab),
            total=sum(charge.amount for charge in self.results[self.tab]),
            tabs=[
                {
                    'value': tab,
                    'label': label,
                    'count': len(self.results[tab]),
                    'query': self.get_query_string(tab),
                }
                for tab, label in self.tabs.items()
            ],
            **kwargs,
        )


class BillingSettingsView(
    TeacherRequiredMixin, SuccessMessageMixin, UpdateView
):
    form_class = BillingSettingsForm
    template_name = 'billing/form.html'
    success_url = reverse_lazy('payments')
    success_message = _('Regras de cobrança salvas.')

    def get_object(self):
        return get_settings(self.teacher)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=gettext('Regras de cobrança'),
            text=gettext(
                'Passada a tolerância, o aluno com mensalidade em atraso não '
                'marca aula nem treina com você. Nas outras cobranças, ele só '
                'não marca aula.'
            ),
            cancel_url=reverse('payments'),
            **kwargs,
        )


class StudentBillingView(TeacherBillingMixin, TemplateView):
    """Tudo sobre a cobrança de um aluno."""

    template_name = 'billing/student_billing.html'

    def get_context_data(self, **kwargs):
        link = self.get_link()
        is_active = link.status == LinkStatus.APPROVED
        access = get_access(link) if is_active else None
        packages = list(link.packages.all())
        for package in packages:
            package.left = package.lessons - package.uses.count()
        return super().get_context_data(
            link=link,
            is_active=is_active,
            access=access,
            release=BillingRelease.objects.filter(link=link).first()
            if is_released(link)
            else None,
            plan=get_plan(link),
            packages=packages,
            balance=get_balance(link),
            charges=self.get_charges().filter(link=link).order_by(
                '-due_date', '-pk'
            ),
            **kwargs,
        )


class LinkFormMixin(TeacherBillingMixin, SuccessMessageMixin):
    """Formulário sobre um aluno com vínculo ativo."""

    template_name = 'billing/form.html'
    title = ''
    text = ''

    def get_links(self):
        return super().get_links().filter(status=LinkStatus.APPROVED)

    def dispatch(self, request, *args, **kwargs):
        if self.test_func():
            self.link = self.get_link()
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=self.title,
            text=self.text,
            subtitle=str(self.link.student),
            cancel_url=self.get_success_url(),
            **kwargs,
        )

    def get_success_url(self):
        return reverse('student_billing', args=[self.link.pk])


class PlanUpdateView(LinkFormMixin, UpdateView):
    form_class = BillingPlanForm
    title = _('Forma de cobrança')
    text = _(
        'O novo valor vale para as próximas cobranças. As que já existem podem '
        'ser editadas uma a uma.'
    )

    def get_object(self):
        return get_plan(self.link) or BillingPlan(link=self.link)

    def get_initial(self):
        return {} if self.object.pk else get_suggested_plan(self.link)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.object.pk is None:
            context.update(
                text=gettext(
                    'Registre o que vocês combinaram. Enquanto não definir, '
                    'o aluno treina e marca aula normalmente.'
                ),
                interest=self.link.interest_plan,
                later_url=reverse('student_detail', args=[self.link.pk]),
            )
        return context

    def form_valid(self, form):
        # Regra e dia de vencimento não mudam o que o aluno paga.
        is_news = form.previous_kind is None or {'kind', 'amount'} & set(
            form.changed_data
        )
        plan = form.save(commit=False)
        set_plan(
            plan,
            form.previous_kind,
            form.cleaned_data.get('first_due_date'),
        )
        if is_news:
            notify_plan(plan)
        messages.success(self.request, gettext('Forma de cobrança salva.'))
        if (
            plan.kind == BillingKind.PACKAGE
            and not self.link.packages.exists()
        ):
            return redirect('package_create', pk=self.link.pk)
        return redirect(self.get_success_url())


class ReleaseUpdateView(LinkFormMixin, UpdateView):
    form_class = ReleaseForm
    title = _('Liberar aluno até uma data')
    text = _('Até esse dia, o atraso não bloqueia o aluno.')
    success_message = _('Aluno liberado.')

    def get_object(self):
        return BillingRelease.objects.filter(
            link=self.link
        ).first() or BillingRelease(link=self.link)


class PackageCreateView(LinkFormMixin, CreateView):
    form_class = PackageCreateForm
    title = _('Novo pacote')

    def get_initial(self):
        interest = self.link.interest_plan
        if (
            interest is None
            or interest.period != interest.Period.PACKAGE
            or self.link.packages.exists()
        ):
            return {}
        return {'amount': interest.amount}

    def form_valid(self, form):
        package = form.save(commit=False)
        package.link = self.link
        data = form.cleaned_data
        create_package(package, data['amount'], data['due_date'])
        messages.success(self.request, gettext('Pacote criado.'))
        return redirect(self.get_success_url())


class ChargeCreateView(LinkFormMixin, CreateView):
    """Cobrança isolada, com valor e vencimento próprios."""

    form_class = ChargeForm
    title = _('Nova cobrança avulsa')

    def form_valid(self, form):
        form.instance.link = self.link
        form.instance.kind = BillingKind.SINGLE
        form.save()
        messages.success(self.request, gettext('Cobrança criada.'))
        return redirect(self.get_success_url())


class PackageUpdateView(
    TeacherRequiredMixin, SuccessMessageMixin, UpdateView
):
    form_class = PackageForm
    template_name = 'billing/form.html'
    success_message = _('Pacote salvo.')

    def get_queryset(self):
        return Package.objects.for_teacher(self.teacher).filter(
            link__status=LinkStatus.APPROVED
        )

    def form_valid(self, form):
        response = super().form_valid(form)
        use_packages(self.object.link)
        return response

    def get_success_url(self):
        return reverse('student_billing', args=[self.object.link_id])

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=gettext('Editar pacote'),
            subtitle=str(self.object.link.student),
            text=gettext('Para prorrogar, mude a validade.'),
            cancel_url=self.get_success_url(),
            **kwargs,
        )


class UnpaidChargeMixin(TeacherBillingMixin):
    """A cobrança paga só muda depois de desfeito o pagamento."""

    def get_queryset(self):
        return self.get_charges().unpaid()

    def get_success_url(self):
        return reverse('student_billing', args=[self.object.link_id])


class ChargeUpdateView(UnpaidChargeMixin, SuccessMessageMixin, UpdateView):
    form_class = ChargeForm
    template_name = 'billing/form.html'
    success_message = _('Cobrança salva.')

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=gettext('Editar cobrança'),
            subtitle=str(self.object.link.student),
            cancel_url=self.get_success_url(),
            delete_url=reverse('charge_delete', args=[self.object.pk]),
            **kwargs,
        )


class ChargeDeleteView(UnpaidChargeMixin, SuccessMessageMixin, DeleteView):
    template_name = 'billing/charge_delete.html'
    context_object_name = 'charge'
    success_message = _('Cobrança excluída.')

    def get_queryset(self):
        # A soma do mês voltaria a ser criada: muda-se o valor dela.
        return super().get_queryset().filter(period_start=None)


class ChargePayView(TeacherBillingMixin, View):
    """Marca ou desfaz o pagamento e volta para a tela de origem."""

    http_method_names = ['post']

    def post(self, request, pk, action):
        charge = get_object_or_404(self.get_charges(), pk=pk)
        try:
            text = self.run(charge, action)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, text)
        if 'from_list' in request.POST:
            return redirect('payments')
        return redirect('student_billing', pk=charge.link_id)

    def run(self, charge, action):
        if action == 'pay':
            form = PaymentForm(self.request.POST)
            if not form.is_valid():
                raise ValidationError(form.errors['paid_on'].as_data())
            pay_charge(
                charge, form.cleaned_data['paid_on'], self.request.user
            )
            return (
                gettext('%(description)s de %(student)s: paga.')
                % {
                    'description': charge.description,
                    'student': charge.link.student,
                }
            )
        if action == 'undo':
            undo_payment(charge)
            return gettext('Pagamento desfeito.')
        raise Http404


class MyPaymentsView(StudentRequiredMixin, TemplateView):
    template_name = 'billing/my_payments.html'

    def get_context_data(self, **kwargs):
        links = list(
            TeacherStudent.objects.for_student(self.student)
            .filter(status__in=[LinkStatus.APPROVED, LinkStatus.ENDED])
            .select_related('teacher__user')
            .order_by('teacher__user__name', 'pk')
        )
        for link in links:
            if link.status == LinkStatus.APPROVED:
                link.access = get_access(link)
                link.plan = get_plan(link)
                if link.plan and link.plan.kind == BillingKind.PACKAGE:
                    link.balance = get_balance(link)
            link.unpaid = link.charges.unpaid()
            link.paid = link.charges.paid().order_by('-paid_on', '-pk')[:12]
        return super().get_context_data(
            links=links, today=timezone.localdate(), **kwargs
        )
