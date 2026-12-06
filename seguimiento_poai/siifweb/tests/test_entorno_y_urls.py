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


class LaConfirmacionAntesDeBorrar(TestCase):
    """La ventana del sistema y no el confirm() del navegador (static/js/confirmar.js, revision de codigo
    5/12/2026)."""

    def test_ninguna_plantilla_usa_el_confirm_del_navegador(self):
        from pathlib import Path
        plantillas = list(Path(settings.BASE_DIR).glob("*/templates/**/*.html"))
        self.assertTrue(plantillas)
        for ruta in plantillas:
            with self.subTest(ruta.name):
                self.assertNotIn("confirm(", ruta.read_text(encoding="utf-8"))

    def test_el_script_esta_en_las_paginas_del_admin(self):
        from django.contrib.auth import get_user_model
        from django.contrib.staticfiles import finders
        self.assertIsNotNone(finders.find("js/confirmar.js"))
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@b.co", "clave"))
        self.assertContains(self.client.get(reverse("admin:index"), secure=True), "js/confirmar.js")


class HstsYCsp(TestCase):
    """Revision de codigo (5/12/2026): HSTS de un dia por defecto y la CSP en modo solo reporte."""

    def test_hsts_de_un_dia_sin_subdominios(self):
        """Solo sin DEBUG (produccion); las pruebas corren con DEBUG, asi que se lee de settings.py."""
        import inspect

        import config.settings as modulo
        fuente = inspect.getsource(modulo)
        self.assertIn('SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "86400"))', fuente)
        self.assertNotIn("SECURE_HSTS_INCLUDE_SUBDOMAINS", fuente)
        self.assertNotIn("SECURE_HSTS_PRELOAD", fuente)

    def test_la_csp_solo_reporta(self):
        respuesta = self.client.get(reverse("admin:login"), secure=True)
        self.assertNotIn("Content-Security-Policy", respuesta)
        politica = respuesta["Content-Security-Policy-Report-Only"]
        self.assertIn("script-src 'self'", politica)
        self.assertIn("report-uri /csp-reporte/", politica)

    def test_el_aviso_queda_en_el_registro(self):
        import json
        aviso = {"csp-report": {"document-uri": "https://sitio/admin/", "effective-directive": "script-src-elem",
                                "blocked-uri": "inline", "source-file": "https://sitio/admin/", "line-number": 12}}
        with self.assertLogs("siifweb.csp", "WARNING") as registro:
            respuesta = self.client.post("/csp-reporte/", json.dumps(aviso), content_type="application/csp-report",
                                         secure=True)
        self.assertEqual(respuesta.status_code, 204)
        self.assertIn("script-src-elem bloquearia inline en https://sitio/admin/", registro.output[0])

    def test_un_aviso_que_no_es_json_no_rompe(self):
        respuesta = self.client.post("/csp-reporte/", "no es json", content_type="text/plain", secure=True)
        self.assertEqual(respuesta.status_code, 204)
        self.assertEqual(self.client.get("/csp-reporte/", secure=True).status_code, 405)
