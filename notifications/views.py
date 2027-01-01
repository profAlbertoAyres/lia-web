from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.generic import ListView, View


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = 'notifications/notification_list.html'
    context_object_name = 'notifications'
    paginate_by = 20

    def get_queryset(self):
        return self.request.user.notifications.all()


class NotificationOpenView(LoginRequiredMixin, View):
    """Marca como lida e abre a tela do assunto."""

    http_method_names = ['post']

    def post(self, request, pk):
        notification = get_object_or_404(request.user.notifications, pk=pk)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save()
        return redirect(notification.url or 'notifications')


class NotificationReadAllView(LoginRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request):
        request.user.notifications.filter(read_at=None).update(
            read_at=timezone.now()
        )
        return redirect('notifications')
