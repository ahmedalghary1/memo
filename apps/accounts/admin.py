from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.html import format_html

from .forms import UserPhoneForm


class UserEditWithPhone(UserChangeForm, UserPhoneForm):
    pass


class UserAddWithPhone(AdminUserCreationForm, UserPhoneForm):
    pass


class MemoUserAdmin(UserAdmin):
    def get_queryset(self, request):
        users = super().get_queryset(request)
        return users.select_related("admin_whatsapp") if request.user.is_superuser else users

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        return (*columns, "phone_link") if request.user.is_superuser else columns

    @admin.display(description="رقم الهاتف")
    def phone_link(self, obj):
        contact = getattr(obj, "admin_whatsapp", None)
        label = f"•••• {contact.number[-4:]}" if contact else "إضافة رقم الهاتف"
        url = reverse("admin:auth_user_change", args=[obj.pk])
        return format_html('<a href="{}#id_whatsapp_number">{}</a>', url, label)

    def get_form(self, request, obj=None, **kwargs):
        if request.user.is_superuser:
            kwargs["form"] = UserEditWithPhone if obj else UserAddWithPhone
        return super().get_form(request, obj, **kwargs)

    def get_fieldsets(self, request, obj=None):
        sections = super().get_fieldsets(request, obj)
        if not request.user.is_superuser:
            return sections
        phone = (("إشعارات الطلبات", {"fields": ("whatsapp_number",)}),)
        return sections[:2] + phone + sections[2:]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if request.user.is_superuser:
            form.save_phone()


admin.site.unregister(User)
admin.site.register(User, MemoUserAdmin)
