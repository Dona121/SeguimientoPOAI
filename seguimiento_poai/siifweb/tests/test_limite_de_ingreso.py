"""El limite de intentos de ingreso al admin (siifweb/ingreso.py, revision de codigo 5/12/2026): con cinco
intentos fallidos del mismo usuario en quince minutos, ese usuario no ingresa aunque escriba bien la clave."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from siifweb import ingreso
from siifweb.models import IntentoFallidoDeIngreso

URL = reverse("admin:login")


class ElLimiteDeIntentos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user("analista", "a@sucre.gov.co", "clave-buena", is_staff=True)

    def ingresar(self, clave, usuario="analista"):
        return self.client.post(URL, {"username": usuario, "password": clave, "next": "/admin/"}, secure=True)

    def fallar(self, veces, usuario="analista"):
        for _ in range(veces):
            self.assertEqual(self.ingresar("clave-mala", usuario).status_code, 200)

    def test_con_cuatro_fallidos_todavia_ingresa_y_se_borran(self):
        self.fallar(4)
        self.assertEqual(self.ingresar("clave-buena").status_code, 302)
        self.assertFalse(IntentoFallidoDeIngreso.objects.exists())

    def test_con_cinco_fallidos_no_ingresa_ni_con_la_clave_buena(self):
        self.fallar(5)
        respuesta = self.ingresar("clave-buena")
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Demasiados intentos fallidos con este usuario. Espere 15 minutos")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_bloqueado_no_suma_intentos(self):
        self.fallar(5)
        self.fallar(3)
        self.assertEqual(IntentoFallidoDeIngreso.objects.count(), ingreso.INTENTOS)

    def test_pasados_quince_minutos_vuelve_a_ingresar(self):
        self.fallar(5)
        IntentoFallidoDeIngreso.objects.update(fecha=timezone.now() - timedelta(minutes=ingreso.MINUTOS + 1))
        self.assertEqual(self.ingresar("clave-buena").status_code, 302)

    def test_cuenta_por_usuario_sin_importar_mayusculas(self):
        self.fallar(5, "ANALISTA")
        self.assertContains(self.ingresar("clave-buena"), "Demasiados intentos fallidos")
        otro = get_user_model().objects.create_user("otro", "o@sucre.gov.co", "otra-clave", is_staff=True)
        self.assertEqual(self.ingresar("otra-clave", otro.username).status_code, 302)
