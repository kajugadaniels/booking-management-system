from django.apps import AppConfig

class PartnerConfig(AppConfig):
    name = 'partner'
    verbose_name = 'Partner'

    def ready(self):
        # Import signal handlers to ensure they're registered
        import partner.signals  # noqa
