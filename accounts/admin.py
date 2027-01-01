from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import Modality, ServiceMode, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ['email', 'name', 'is_active', 'is_staff']
    search_fields = ['email', 'name']
    ordering = ['email']
    fieldsets = [
        (None, {'fields': ['email', 'password']}),
        (_('Dados pessoais'), {'fields': ['name', 'phone']}),
        (
            _('Permissões'),
            {
                'fields': [
                    'is_active',
                    'is_staff',
                    'is_superuser',
                    'groups',
                    'user_permissions',
                ],
            },
        ),
        (_('Datas'), {'fields': ['last_login', 'date_joined']}),
    ]
    add_fieldsets = [
        (
            None,
            {
                'classes': ['wide'],
                'fields': [
                    'email',
                    'name',
                    'phone',
                    'usable_password',
                    'password1',
                    'password2',
                ],
            },
        ),
    ]


@admin.register(Modality, ServiceMode)
class ModalityAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active']
