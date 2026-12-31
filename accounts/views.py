from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordResetConfirmView
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, View

from core.mixins import TeacherRequiredMixin

from .forms import (
    TeacherProfileForm,
    TeacherRequestForm,
    TeacherSignupForm,
    UserPhotoForm,
)


class TeacherSignupView(CreateView):
    """Link geral de cadastro do professor."""

    form_class = TeacherSignupForm
    template_name = 'accounts/teacher_signup.html'
    success_url = reverse_lazy('teacher_signup_done')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('teacher_request')
        return super().dispatch(request, *args, **kwargs)


class TeacherRequestView(LoginRequiredMixin, CreateView):
    """Quem já tem conta pede para ser professor."""

    form_class = TeacherRequestForm
    template_name = 'accounts/teacher_request.html'
    success_url = reverse_lazy('home')

    def dispatch(self, request, *args, **kwargs):
        if hasattr(request.user, 'teacher_profile'):
            return redirect('home')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Pedido enviado para aprovação.')
        return super().form_valid(form)


class PasswordCreateView(PasswordResetConfirmView):
    """Primeira senha, criada pelo link enviado na aprovação."""

    template_name = 'accounts/password_create.html'
    success_url = reverse_lazy('profile_edit')
    post_reset_login = True


class ProfileEditView(TeacherRequiredMixin, View):
    def get(self, request):
        return self.render_forms(
            UserPhotoForm(instance=request.user),
            TeacherProfileForm(instance=self.teacher),
        )

    def post(self, request):
        photo_form = UserPhotoForm(
            request.POST, request.FILES, instance=request.user
        )
        profile_form = TeacherProfileForm(request.POST, instance=self.teacher)
        # Valida os dois para mostrar todos os erros de uma vez.
        if not all([photo_form.is_valid(), profile_form.is_valid()]):
            return self.render_forms(photo_form, profile_form)
        with transaction.atomic():
            photo_form.save()
            profile_form.save()
        messages.success(request, 'Perfil salvo.')
        return redirect('profile_edit')

    def render_forms(self, photo_form, profile_form):
        return render(
            self.request,
            'accounts/profile_edit.html',
            {'photo_form': photo_form, 'profile_form': profile_form},
        )
