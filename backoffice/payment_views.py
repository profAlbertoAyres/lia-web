"""Controle do que os professores pagam à plataforma."""
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import ListView, TemplateView, UpdateView, View

from accounts.models import ApprovalStatus, TeacherProfile
from billing.forms import PaymentForm
from core.mixins import TeacherRequiredMixin
from core.text import matches

from .forms import PlatformChargeForm, SubscriptionForm
from .models import PlatformCharge, Subscription
from .services import (
    pay_platform_charge,
    save_subscription,
    undo_platform_payment,
)


class PlatformChargeListView(PermissionRequiredMixin, ListView):
    permission_required = 'accounts.view_teacherprofile'
    template_name = 'backoffice/payment_list.html'
    context_object_name = 'charges'
    paginate_by = 20
    tabs = {
        'overdue': _('Em atraso'),
        'open': _('A vencer'),
        'paid': _('Pagas'),
    }

    def get_queryset(self):
        self.tab = self.request.GET.get('tab')
        if self.tab not in self.tabs:
            self.tab = 'overdue'
        self.query = self.request.GET.get('q', '').strip()
        self.results = {
            tab: [
                charge
                for charge in getattr(PlatformCharge.objects, tab)()
                .select_related('teacher__user', 'teacher__subscription')
                .order_by('-paid_on' if tab == 'paid' else 'due_date', 'pk')
                if matches(self.query, str(charge.teacher))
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
            without_subscription=TeacherProfile.objects.filter(
                status=ApprovalStatus.APPROVED, subscription=None
            ).count(),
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


class SubscriptionUpdateView(PermissionRequiredMixin, UpdateView):
    permission_required = 'accounts.change_teacherprofile'
    form_class = SubscriptionForm
    template_name = 'billing/form.html'

    def get_object(self):
        teacher = get_object_or_404(
            TeacherProfile.objects.select_related('user'),
            pk=self.kwargs['pk'],
            status=ApprovalStatus.APPROVED,
        )
        return Subscription.objects.filter(
            teacher=teacher
        ).first() or Subscription(teacher=teacher)

    def get_success_url(self):
        return reverse(
            'backoffice:teacher_detail', args=[self.kwargs['pk']]
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=gettext('Assinatura do professor'),
            subtitle=str(self.object.teacher),
            text=gettext('O novo valor vale a partir da próxima cobrança.'),
            cancel_url=self.get_success_url(),
            **kwargs,
        )

    def form_valid(self, form):
        save_subscription(
            form.save(commit=False), form.cleaned_data.get('first_due_date')
        )
        messages.success(self.request, gettext('Assinatura salva.'))
        return redirect(self.get_success_url())


class PlatformChargeUpdateView(
    PermissionRequiredMixin, SuccessMessageMixin, UpdateView
):
    permission_required = 'accounts.change_teacherprofile'
    form_class = PlatformChargeForm
    template_name = 'billing/form.html'
    success_message = _('Cobrança salva.')

    def get_queryset(self):
        return PlatformCharge.objects.unpaid()

    def get_success_url(self):
        return reverse(
            'backoffice:teacher_detail', args=[self.object.teacher_id]
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            title=gettext('Editar cobrança'),
            subtitle=str(self.object.teacher),
            cancel_url=self.get_success_url(),
            **kwargs,
        )


class PlatformChargeActionView(PermissionRequiredMixin, View):
    permission_required = 'accounts.change_teacherprofile'
    http_method_names = ['post']

    def post(self, request, pk, action):
        charge = get_object_or_404(
            PlatformCharge.objects.select_related('teacher__user'), pk=pk
        )
        form = PaymentForm(request.POST)
        try:
            if action == 'pay':
                if not form.is_valid():
                    raise ValidationError(form.errors['paid_on'].as_data())
                pay_platform_charge(
                    charge, form.cleaned_data['paid_on'], request.user
                )
                text = (
                    gettext('Pagamento de %(teacher)s anotado.')
                    % {'teacher': charge.teacher}
                )
            elif action == 'undo':
                undo_platform_payment(charge)
                text = gettext('Pagamento desfeito.')
            else:
                raise Http404
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, text)
        if 'from_list' in request.POST:
            return redirect('backoffice:payment_list')
        return redirect('backoffice:teacher_detail', pk=charge.teacher_id)


class MySubscriptionView(TeacherRequiredMixin, TemplateView):
    """O professor só acompanha o que paga à plataforma."""

    template_name = 'backoffice/my_subscription.html'

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            subscription=Subscription.objects.filter(
                teacher=self.teacher, is_active=True
            ).first(),
            charges=self.teacher.platform_charges.order_by('-due_date'),
            is_read_only=self.teacher.is_read_only,
            **kwargs,
        )
