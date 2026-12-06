from django.apps import AppConfig


class SiifwebConfig(AppConfig):
    name = 'siifweb'

    def ready(self):
        # Las senales del limite de intentos de ingreso (revision de codigo, 5/12/2026)
        from . import ingreso  # noqa: F401
