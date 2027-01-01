""""Minha página": o professor edita a página pública por seções."""

from django.conf import settings
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import TemplateView, UpdateView

from core.mixins import TeacherRequiredMixin
from core.subdomains import build_tenant_url

from .page_forms import (
    AboutForm,
    EducationFormSet,
    ExperienceForm,
    LocationsForm,
    ServicesForm,
    SocialForm,
    WorkStepFormSet,
)


class MyPageView(TeacherRequiredMixin, TemplateView):
    template_name = 'accounts/page/my_page.html'

    def get_context_data(self, **kwargs):
        teacher = self.teacher
        # Título, ícone, tela, o que entra e se já há algo preenchido.
        sections = [
            (
                gettext('Modalidades e atendimento'),
                'tags',
                'my_page_services',
                gettext('O que você ensina, seu diferencial e como atende.'),
                teacher.accepts_students,
            ),
            (
                gettext('Aparência'),
                'palette',
                'my_page_theme',
                gettext('Cores, capa e logo da sua página.'),
                hasattr(teacher, 'page_theme'),
            ),
            (
                gettext('Sobre você'),
                'person-lines-fill',
                'my_page_about',
                gettext('Frase curta e apresentação.'),
                teacher.headline or teacher.bio,
            ),
            (
                gettext('Experiência e formação'),
                'mortarboard',
                'my_page_experience',
                gettext('Desde quando atende e seus cursos.'),
                teacher.since_year
                or teacher.extra_info
                or teacher.educations.exists(),
            ),
            (
                gettext('Como trabalho'),
                'list-ol',
                'my_page_steps',
                gettext('Até 4 passos do seu método.'),
                teacher.work_steps.exists(),
            ),
            (
                gettext('Fotos'),
                'images',
                'my_page_photos',
                gettext('Até 8 fotos, com título e texto opcionais.'),
                teacher.page_photos.exists(),
            ),
            (
                gettext('Vídeos'),
                'play-btn',
                'my_page_videos',
                gettext('Até 3 vídeos do YouTube.'),
                teacher.page_videos.exists(),
            ),
            (
                gettext('Onde atendo'),
                'geo-alt',
                'my_gyms',
                gettext('Academias e outros locais.'),
                teacher.other_locations or teacher.gyms.exists(),
            ),
            (
                gettext('Horários'),
                'clock',
                'schedule_settings',
                gettext('Vêm da semana padrão da sua agenda.'),
                teacher.working_hours.exists(),
            ),
            (
                gettext('Planos'),
                'card-checklist',
                'my_page_plans',
                gettext('Até 4 planos, com preço opcional.'),
                teacher.plans.exists(),
            ),
            (
                'WhatsApp',
                'whatsapp',
                'my_page_whatsapp',
                gettext('Botão opcional para falar com você.'),
                teacher.show_whatsapp,
            ),
            (
                gettext('Redes sociais'),
                'share',
                'my_page_social',
                gettext('Instagram, YouTube, TikTok e Facebook.'),
                teacher.instagram
                or teacher.youtube
                or teacher.tiktok
                or teacher.facebook,
            ),
        ]
        return super().get_context_data(
            teacher=teacher,
            accepts_students=teacher.accepts_students,
            domain_suffix=f'.{settings.SITE_DOMAIN}',
            page_url=build_tenant_url(self.request, teacher.subdomain),
            sections=[
                {
                    'title': title,
                    'icon': icon,
                    'url': reverse(url_name),
                    'text': text,
                    'is_filled': bool(is_filled),
                }
                for title, icon, url_name, text, is_filled in sections
            ],
            **kwargs,
        )


class PageSectionView(TeacherRequiredMixin, SuccessMessageMixin, UpdateView):
    """Seção com um formulário só."""

    template_name = 'accounts/page/section_form.html'
    success_url = reverse_lazy('my_page')
    success_message = _('Página atualizada.')

    def get_object(self):
        return self.teacher


class AboutView(PageSectionView):
    form_class = AboutForm
    extra_context = {'title': _('Sobre você')}


class SocialView(PageSectionView):
    form_class = SocialForm
    extra_context = {'title': _('Redes sociais')}


class ServicesView(PageSectionView):
    form_class = ServicesForm
    template_name = 'accounts/page/services_form.html'


class LocationsView(PageSectionView):
    form_class = LocationsForm
    success_url = reverse_lazy('my_gyms')
    extra_context = {'title': _('Outros locais'), 'cancel_url': success_url}


class RowsSectionView(TeacherRequiredMixin, View):
    """Seção com uma lista de linhas e, se houver, campos do professor."""

    form_class = None

    def get(self, request):
        rows = list(self.get_rows().values(*self.formset_class.form._meta.fields))
        return self.render_forms(
            self.form_class and self.form_class(instance=self.teacher),
            self.formset_class(initial=rows),
        )

    def post(self, request):
        form = self.form_class and self.form_class(
            request.POST, instance=self.teacher
        )
        formset = self.formset_class(request.POST)
        forms_ = [item for item in [form, formset] if item is not None]
        # Valida os dois para mostrar todos os erros de uma vez.
        if not all([item.is_valid() for item in forms_]):
            return self.render_forms(form, formset)
        if form is not None:
            form.save()
        formset.save(self.teacher)
        messages.success(request, gettext('Página atualizada.'))
        return redirect('my_page')

    def render_forms(self, form, formset):
        return render(
            self.request,
            self.template_name,
            {'form': form, 'formset': formset},
        )


class ExperienceView(RowsSectionView):
    form_class = ExperienceForm
    formset_class = EducationFormSet
    template_name = 'accounts/page/experience_form.html'

    def get_rows(self):
        return self.teacher.educations.all()


class WorkStepsView(RowsSectionView):
    formset_class = WorkStepFormSet
    template_name = 'accounts/page/steps_form.html'

    def get_rows(self):
        return self.teacher.work_steps.all()
