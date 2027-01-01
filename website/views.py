from django.shortcuts import redirect
from django.views.generic import ListView

from accounts.models import TeacherProfile
from core.subdomains import build_tenant_url


class HomeView(ListView):
    """Vitrine dos professores. Quem já entrou vai para a área interna."""

    template_name = 'website/home.html'
    context_object_name = 'teachers'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            TeacherProfile.objects.open_to_students()
            .prefetch_related('modalities')
            .order_by('user__name', 'pk')[:6]
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for teacher in context['teachers']:
            teacher.page_url = build_tenant_url(
                self.request, teacher.subdomain
            )
        return context
