from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from core.mixins import TeacherRequiredMixin

from .forms import ExerciseFilterForm, ExerciseForm
from .models import Exercise


class ExerciseFilterMixin:
    """Lista de exercícios com busca por nome e filtro por grupo."""

    context_object_name = 'exercises'
    paginate_by = 20

    def get_queryset(self):
        self.filter_form = ExerciseFilterForm(self.request.GET)
        return self.filter_form.filter(
            super().get_queryset().select_related('muscle_group')
        )

    def get_context_data(self, **kwargs):
        params = self.request.GET.copy()
        params.pop('page', None)
        return super().get_context_data(
            filter_form=self.filter_form,
            is_filtered=any(self.filter_form.cleaned_data.values()),
            search_extra=params.urlencode(),
            **kwargs,
        )


class TeacherExerciseMixin(TeacherRequiredMixin):
    """Biblioteca comum e exercícios do professor logado."""

    def get_queryset(self):
        return Exercise.objects.visible_to(self.teacher)


class ExerciseListView(ExerciseFilterMixin, TeacherExerciseMixin, ListView):
    template_name = 'workouts/exercise_list.html'


class ExerciseDetailView(TeacherExerciseMixin, DetailView):
    template_name = 'workouts/exercise_detail.html'
    context_object_name = 'exercise'


class ExerciseFormMixin(TeacherRequiredMixin, SuccessMessageMixin):
    form_class = ExerciseForm
    template_name = 'workouts/exercise_form.html'
    success_message = 'Exercício salvo.'

    def get_queryset(self):
        # Os da biblioteca comum só a administração altera.
        return Exercise.objects.filter(teacher=self.teacher)

    def get_success_url(self):
        return reverse('exercise_detail', args=[self.object.pk])


class ExerciseCreateView(ExerciseFormMixin, CreateView):
    def form_valid(self, form):
        form.instance.teacher = self.teacher
        return super().form_valid(form)


class ExerciseUpdateView(ExerciseFormMixin, UpdateView):
    pass
