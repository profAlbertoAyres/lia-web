from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import (
    CreateView,
    ListView,
    TemplateView,
    UpdateView,
)

from accounts.page_views import PageSectionView
from accounts.views import TenantPageMixin
from core.captcha import CaptchaMixin
from core.mixins import TeacherRequiredMixin

from .colors import MIN_CONTRAST, PALETTES, TEXT_PAIRS
from .forms import (
    ContactForm,
    PageThemeForm,
    PhotoCaptionForm,
    PhotoForm,
    PlanForm,
    VideoCaptionForm,
    VideoForm,
    WhatsappForm,
)
from .models import PageTheme, Photo, Plan, Video
from .services import (
    count_message,
    delete_photo,
    receive_message,
    save_photo,
    save_theme,
)


class PhotoListView(TeacherRequiredMixin, ListView):
    template_name = 'showcase/photo_list.html'
    context_object_name = 'photos'
    extra_context = {'max_photos': Photo.MAX_PER_TEACHER}

    def get_queryset(self):
        return self.teacher.page_photos.all()


class VideoListView(TeacherRequiredMixin, ListView):
    template_name = 'showcase/video_list.html'
    context_object_name = 'videos'
    extra_context = {'max_videos': Video.MAX_PER_TEACHER}

    def get_queryset(self):
        return self.teacher.page_videos.all()


class LimitedCreateView(TeacherRequiredMixin, CreateView):
    """Inclusão com quantidade máxima por professor."""

    def dispatch(self, request, *args, **kwargs):
        if self.test_func():
            model = self.form_class._meta.model
            count = model.objects.filter(teacher=self.teacher).count()
            if count >= model.MAX_PER_TEACHER:
                messages.error(
                    request,
                    gettext('O limite é de %(max_per_teacher)s.')
                    % {'max_per_teacher': model.MAX_PER_TEACHER},
                )
                return redirect(self.success_url)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.teacher = self.teacher
        messages.success(self.request, gettext('Página atualizada.'))
        return super().form_valid(form)


class PhotoCreateView(LimitedCreateView):
    form_class = PhotoForm
    template_name = 'showcase/photo_form.html'
    success_url = reverse_lazy('my_page_photos')

    def form_valid(self, form):
        form.instance.teacher = self.teacher
        save_photo(form.save(commit=False))
        messages.success(self.request, gettext('Foto adicionada.'))
        return redirect(self.success_url)


class VideoCreateView(LimitedCreateView):
    form_class = VideoForm
    template_name = 'showcase/video_form.html'
    success_url = reverse_lazy('my_page_videos')


class PhotoUpdateView(SuccessMessageMixin, TeacherRequiredMixin, UpdateView):
    form_class = PhotoCaptionForm
    template_name = 'showcase/photo_caption.html'
    success_url = reverse_lazy('my_page_photos')
    success_message = _('Página atualizada.')

    def get_queryset(self):
        return self.teacher.page_photos.all()


class VideoUpdateView(SuccessMessageMixin, TeacherRequiredMixin, UpdateView):
    form_class = VideoCaptionForm
    template_name = 'showcase/video_caption.html'
    success_url = reverse_lazy('my_page_videos')
    success_message = _('Página atualizada.')

    def get_queryset(self):
        return self.teacher.page_videos.all()


class PhotoDeleteView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        delete_photo(get_object_or_404(self.teacher.page_photos, pk=pk))
        messages.success(request, gettext('Foto removida.'))
        return redirect('my_page_photos')


class VideoDeleteView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        get_object_or_404(self.teacher.page_videos, pk=pk).delete()
        messages.success(request, gettext('Vídeo removido.'))
        return redirect('my_page_videos')


class PlanListView(TeacherRequiredMixin, ListView):
    template_name = 'showcase/plan_list.html'
    context_object_name = 'plans'
    extra_context = {'max_plans': Plan.MAX_PER_TEACHER}

    def get_queryset(self):
        return self.teacher.plans.all()


class PlanCreateView(LimitedCreateView):
    form_class = PlanForm
    template_name = 'showcase/plan_form.html'
    success_url = reverse_lazy('my_page_plans')


class PlanUpdateView(TeacherRequiredMixin, UpdateView):
    form_class = PlanForm
    template_name = 'showcase/plan_form.html'
    success_url = reverse_lazy('my_page_plans')

    def get_queryset(self):
        return self.teacher.plans.all()

    def form_valid(self, form):
        messages.success(self.request, gettext('Página atualizada.'))
        return super().form_valid(form)


class PlanDeleteView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        get_object_or_404(self.teacher.plans, pk=pk).delete()
        messages.success(request, gettext('Plano removido.'))
        return redirect('my_page_plans')


class PageThemeView(TeacherRequiredMixin, UpdateView):
    """Cores, capa e logo da página."""

    form_class = PageThemeForm
    template_name = 'showcase/theme_form.html'
    success_url = reverse_lazy('my_page')
    extra_context = {
        'palettes': PALETTES,
        'pairs': TEXT_PAIRS,
        'min_contrast': MIN_CONTRAST,
    }

    def get_object(self):
        # Só passa a existir no banco ao salvar.
        return getattr(self.teacher, 'page_theme', None) or PageTheme()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        initial = context['form'].initial
        return {
            **context,
            'saved_cover': initial.get('cover'),
            'saved_logo': initial.get('logo'),
        }

    def form_valid(self, form):
        save_theme(form, self.teacher)
        messages.success(self.request, gettext('Página atualizada.'))
        return redirect(self.success_url)


class WhatsappView(PageSectionView):
    form_class = WhatsappForm
    template_name = 'showcase/whatsapp_form.html'


class ContactMessageListView(TeacherRequiredMixin, ListView):
    template_name = 'showcase/message_list.html'
    context_object_name = 'contact_messages'
    paginate_by = 20

    def get_queryset(self):
        return self.teacher.contact_messages.all()


class ContactMessageReadView(TeacherRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        message = get_object_or_404(self.teacher.contact_messages, pk=pk)
        message.read_at = timezone.now()
        message.save(update_fields=['read_at'])
        return redirect('contact_messages')


class ContactView(TenantPageMixin, CaptchaMixin, CreateView):
    """Formulário público, no endereço do professor."""

    form_class = ContactForm
    template_name = 'showcase/contact_form.html'

    def get_context_data(self, **kwargs):
        return super().get_context_data(teacher=self.teacher, **kwargs)

    def form_valid(self, form):
        if not count_message(self.request):
            form.add_error(
                None,
                gettext(
                    'Você já enviou várias mensagens. Tente daqui a uma hora.'
                ),
            )
            return self.form_invalid(form)
        form.instance.teacher = self.teacher
        receive_message(form.save(commit=False), self.request)
        return redirect('contact_done')


class ContactDoneView(TenantPageMixin, TemplateView):
    template_name = 'showcase/contact_done.html'

    def get_context_data(self, **kwargs):
        return super().get_context_data(teacher=self.teacher, **kwargs)
