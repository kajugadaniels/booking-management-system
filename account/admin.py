from django import forms
from account.models import *
from django.contrib import admin
from django.utils.html import format_html
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField


class AdminUserCreationForm(forms.ModelForm):
    """Form for creating new users in the admin, with password confirmation."""
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("name", "email", "role", "phone_number", "gender", "image", "is_active", "is_staff")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Enforce required fields for a healthy auth setup
        self.fields["email"].required = True
        self.fields["name"].required = True
        self.fields["role"].required = True

    def clean_password2(self):
        p1 = self.cleaned_data.get("password1")
        p2 = self.cleaned_data.get("password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Passwords don't match.")
        return p2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class AdminUserChangeForm(forms.ModelForm):
    """Form for updating users in the admin. Password is read-only here."""
    password = ReadOnlyPasswordHashField(
        label="Password",
        help_text='You can change the password using the "Change password" form on the user detail page.',
    )

    class Meta:
        model = User
        fields = (
            "email",
            "password",
            "name",
            "role",
            "phone_number",
            "gender",
            "image",
            "is_active",
            "is_staff",
            "is_superuser",
            "groups",
            "user_permissions",
        )


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Professional admin for the custom User model."""
    form = AdminUserChangeForm
    add_form = AdminUserCreationForm
    model = User

    # List page
    def avatar(self, obj):
        if obj.image and hasattr(obj.image, "url"):
            return format_html(
                '<img src="{}" width="36" height="36" style="border-radius:50%;object-fit:cover;" />',
                obj.image.url,
            )
        return "—"
    avatar.short_description = "Avatar"

    list_display = (
        "id",
        "avatar",
        "name",
        "email",
        "phone_number",
        "role",
        "gender",
        "is_active",
        "is_staff",
        "created_at",
    )
    list_filter = ("role", "gender", "is_active", "is_staff", "is_superuser", "groups")
    search_fields = ("name", "email", "phone_number", "slug")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    list_per_page = 50

    # Detail page
    readonly_fields = ("last_login", "created_at", "updated_at", "otp_created_at", "slug")

    fieldsets = (
        ("Credentials", {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("name", "phone_number", "gender", "image", "role", "slug")}),
        ("OTP & security", {"classes": ("collapse",), "fields": ("reset_otp", "otp_created_at")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "email",
                "name",
                "role",
                "phone_number",
                "gender",
                "image",
                "password1",
                "password2",
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            ),
        }),
    )

    filter_horizontal = ("groups", "user_permissions")
