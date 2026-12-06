"""Limite de intentos de ingreso al admin (revision de codigo, 5/12/2026).

El admin esta publicado en internet y no limitaba los intentos: se podia probar claves sin fin. Con
INTENTOS fallidos del mismo usuario en MINUTOS minutos, el formulario de ingreso rechaza ese usuario (aun con
la clave correcta) hasta que el mas antiguo de esos intentos sale de la ventana. Cuenta por usuario y no por
IP: detras del proxy de Railway la IP no es confiable; se guarda solo para consulta.

- El formulario (FormularioDeIngreso, en UNFOLD["LOGIN"]["form"]) revisa el bloqueo antes de autenticar.
- La senal user_login_failed guarda cada intento fallido; mientras el usuario esta bloqueado no se guardan
  mas, para que el bloqueo no se alargue solo.
- La senal user_logged_in borra los intentos del usuario que ingreso bien.
"""
from datetime import timedelta

from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.exceptions import ValidationError
from django.dispatch import receiver
from django.utils import timezone
from unfold.forms import AuthenticationForm

from .models import IntentoFallidoDeIngreso

INTENTOS = 5
MINUTOS = 15
DIAS_DE_HISTORIAL = 30


def _normalizar(usuario):
    return (usuario or "").strip().lower()[:150]


def bloqueado(usuario):
    desde = timezone.now() - timedelta(minutes=MINUTOS)
    return IntentoFallidoDeIngreso.objects.filter(usuario=_normalizar(usuario), fecha__gte=desde).count() >= INTENTOS


def _ip(request):
    if request is None:
        return ""
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (reenviada.split(",")[0].strip() or request.META.get("REMOTE_ADDR", ""))[:64]


class FormularioDeIngreso(AuthenticationForm):
    def clean(self):
        if bloqueado(self.data.get("username")):
            raise ValidationError(f"Demasiados intentos fallidos con este usuario. Espere {MINUTOS} minutos y "
                                  f"vuelva a intentarlo.", code="bloqueado")
        return super().clean()


@receiver(user_login_failed)
def guardar_intento_fallido(sender, credentials, request=None, **kwargs):
    usuario = _normalizar(credentials.get("username"))
    if not usuario or bloqueado(usuario):
        return
    IntentoFallidoDeIngreso.objects.create(usuario=usuario, ip=_ip(request))
    IntentoFallidoDeIngreso.objects.filter(fecha__lt=timezone.now() - timedelta(days=DIAS_DE_HISTORIAL)).delete()


@receiver(user_logged_in)
def borrar_intentos(sender, request, user, **kwargs):
    IntentoFallidoDeIngreso.objects.filter(usuario=_normalizar(user.get_username())).delete()
