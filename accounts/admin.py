from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Modality, ServiceMode, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ['email', 'name', 'is_active', 'is_staff']
    search_fields = ['email', 'name']
    ordering = ['email']
    fieldsets = [
        (None, {'fields': ['email', 'password']}),
        ('Dados pessoais', {'fields': ['name', 'phone']}),
        (
            'Permissões',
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
        ('Datas', {'fields': ['last_login', 'date_joined']}),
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
