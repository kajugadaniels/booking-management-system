import os
import random
from django.db import models
from partner.managers import *
from django.utils import timezone
from django.utils.text import slugify
from imagekit.processors import ResizeToFill
from imagekit.models import ProcessedImageField
from django.contrib.auth.models import Group, Permission
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin

def partner_logo_upload_path(instance, filename):
    """
    Build a unique path for partner logos:
    media/partners/logo_<slug>_<timestamp>.<ext>
    """
    base, ext = os.path.splitext(filename)
    timestamp = timezone.now().strftime("%Y%m%d%H%M%S")
    return f"partners/logo_{instance.slug or slugify(instance.name)}_{timestamp}{ext}"

class Partner(AbstractBaseUser, PermissionsMixin):
    ROLE_CHOICES = [
        ('hotel', 'Hotel'),
        ('car_owner', 'Car Owner'),
    ]
    """
    Custom Partner model for 100% separate authentication.
    Fields:
      - name, email, phone_number: core identification
      - logo: company logo image
      - reset_otp, otp_created_at: for password resets
      - slug: URL-friendly unique identifier
    """
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        verbose_name='Partner Role',
        null=True,
        blank=True,
        help_text='Select Hotel or Car Owner'
    )
    name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=15, unique=True)
    logo = ProcessedImageField(
        upload_to=partner_logo_upload_path,
        processors=[ResizeToFill(300, 300)],
        format='JPEG',
        options={'quality': 80},
        null=True,
        blank=True,
    )
    reset_otp = models.CharField(max_length=7, null=True, blank=True)
    otp_created_at = models.DateTimeField(null=True, blank=True)
    slug = models.SlugField(max_length=255, unique=True, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = PartnerManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'phone_number']

    def save(self, *args, **kwargs):
        # Generate or update slug when first saving or when name changes
        regenerate = False
        if not self.slug:
            regenerate = True
        else:
            try:
                orig = Partner.objects.get(pk=self.pk)
                if orig.name != self.name:
                    regenerate = True
            except Partner.DoesNotExist:
                regenerate = True

        if regenerate:
            base = slugify(self.name)
            slug_candidate = base
            # Ensure uniqueness by appending random numbers if needed
            while Partner.objects.filter(slug=slug_candidate).exclude(pk=self.pk).exists():
                slug_candidate = f"{base}-{random.randint(1000, 9999)}"
            self.slug = slug_candidate

        super().save(*args, **kwargs)

    # Override PermissionsMixin defaults so we don't clash with account.User
    groups = models.ManyToManyField(
        Group,
        verbose_name="groups",
        blank=True,
        related_name="partner_set",
        related_query_name="partner",
        help_text=(
            "The groups this partner belongs to. "
            "A partner will get all permissions granted to each of their groups."
        ),
    )
    user_permissions = models.ManyToManyField(
        Permission,
        verbose_name="user permissions",
        blank=True,
        related_name="partner_permissions_set",
        related_query_name="partner_permission",
        help_text="Specific permissions for this partner.",
    )

    def __str__(self):
        return self.name
