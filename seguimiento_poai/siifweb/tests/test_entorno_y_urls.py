"""Revision de codigo (5/12/2026): que se toma del .env local, el admin montado una sola vez y la hoja de
estilos sin el ?v= que sobraba."""
from django.conf import settings
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from config.entorno import CREDENCIALES_DE_PRODUCCION, a_cargar

DEL_ARCHIVO = {"SECRET_KEY": "local", "DEBUG": "True", "DATABASE_URL": "postgres://produccion",
               "SUPABASE_S3_ACCESS_KEY": "llave", "SUPABASE_S3_SECRET_KEY": "secreto", "VACIA": None}


class LoQueSeTomaDelEnv(SimpleTestCase):
    def test_sin_pedirlo_no_toma_las_credenciales_de_produccion(self):
        self.assertEqual(a_cargar(DEL_ARCHIVO, {}), {"SECRET_KEY": "local", "DEBUG": "True"})

    def test_con_usar_produccion_si_las_toma(self):
        cargado = a_cargar(DEL_ARCHIVO, {"USAR_PRODUCCION": "si"})
        self.assertTrue(set(CREDENCIALES_DE_PRODUCCION) <= set(cargado))

    def test_lo_que_ya_esta_en_el_entorno_manda(self):
        """Railway y los scripts de respaldo ponen DATABASE_URL en el entorno: el .env no la pisa."""
        cargado = a_cargar(DEL_ARCHIVO, {"DATABASE_URL": "sqlite:///local", "DEBUG": "False"})
        self.assertNotIn("DATABASE_URL", cargado)
        self.assertNotIn("DEBUG", cargado)


class ElAdminEnUnSoloLugar(TestCase):
    def test_los_enlaces_van_a_admin(self):
        self.assertEqual(reverse("admin:index"), "/admin/")

    def test_la_raiz_lleva_al_admin(self):
        self.assertRedirects(self.client.get("/", secure=True), "/admin/", target_status_code=302,
                             fetch_redirect_response=False)

    def test_una_direccion_vieja_lleva_a_la_misma_pagina_en_admin(self):
        respuesta = self.client.get("/siifweb/proyecto/", {"q": "vía"}, secure=True)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta["Location"], "/admin/siifweb/proyecto/?q=v%C3%ADa")

    def test_admin_sin_barra_no_se_redirige_dos_veces(self):
        respuesta = self.client.get("/admin", secure=True)
        self.assertEqual(respuesta["Location"], "/admin/")


class LaHojaDeEstilos(SimpleTestCase):
    def test_sin_version_en_la_url(self):
        url = settings.UNFOLD["STYLES"][0](RequestFactory().get("/"))
        self.assertTrue(url.endswith("css/admin_styles.css"))
        self.assertNotIn("?v=", url)
