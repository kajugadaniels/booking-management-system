from django.dispatch import receiver
from django.db.models.signals import post_delete, pre_save
from .models import Partner

@receiver(post_delete, sender=Partner)
def delete_partner_logo_file(sender, instance, **kwargs):
    """
    Remove logo file from storage when a Partner is deleted.
    """
    if instance.logo and instance.logo.storage.exists(instance.logo.name):
        instance.logo.delete(save=False)

@receiver(pre_save, sender=Partner)
def auto_delete_old_partner_logo(sender, instance, **kwargs):
    """
    Delete old logo file when a Partner updates their logo.
    """
    if not instance.pk:
        return
    try:
        old = Partner.objects.get(pk=instance.pk)
    except Partner.DoesNotExist:
        return
    if old.logo and old.logo != instance.logo:
        if old.logo.storage.exists(old.logo.name):
            old.logo.delete(save=False)
