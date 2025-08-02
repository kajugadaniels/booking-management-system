from django.contrib.auth.base_user import BaseUserManager

class PartnerManager(BaseUserManager):
    """
    Custom manager for Partner model.
    Handles creation of regular and superuser partners.
    """
    def create_user(self, email, name, phone_number, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")
        email = self.normalize_email(email)
        partner = self.model(email=email, name=name, phone_number=phone_number, **extra_fields)
        partner.set_password(password)
        partner.save(using=self._db)
        return partner

    def create_superuser(self, email, name, phone_number, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if extra_fields.get('is_staff') is not True or extra_fields.get('is_superuser') is not True:
            raise ValueError("Superuser must have is_staff=True and is_superuser=True.")
        return self.create_user(email, name, phone_number, password, **extra_fields)
