# -*- coding: utf-8 -*-
"""El admin y lo que el cambio pudo romper de rebote.

Las paginas nuevas de SECOP, pero tambien las que ya existian: el registro de tres
modelos, un inline mas en Proyecto y una entrada nueva en el menu lateral tocan el
admin entero, y una sola clase mal escrita tumba el arranque del servidor.
"""
from io import StringIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.urls import reverse

from siifweb.models import BpinProceso, ContratoSecop, ProcesoSecop, Proyecto

from .fabricas import carga_secop, contrato_siifweb, fila, procesar_con_la_accion, proyecto, sin_contrato


class AdminBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")

    def setUp(self):
        self.client.force_login(self.usuario)
        self.proy = proyecto()
        carga_secop([fila(), sin_contrato(**{"ID Proceso": "CO1.REQ.3"})])


class PaginasDeSecop(AdminBase):
    def test_listados(self):
        for modelo in ("procesosecop", "contratosecop", "bpinproceso"):
            with self.subTest(modelo=modelo):
                url = reverse(f"admin:siifweb_{modelo}_changelist")
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_detalles(self):
        objetos = {"procesosecop": ProcesoSecop.objects.first(),
                   "contratosecop": ContratoSecop.objects.first(),
                   "bpinproceso": BpinProceso.objects.first()}
        for modelo, objeto in objetos.items():
            with self.subTest(modelo=modelo):
                url = reverse(f"admin:siifweb_{modelo}_change", args=(objeto.pk,))
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_los_filtros_no_revientan(self):
        casos = [
            ("procesosecop", {"estado_procedimiento": "Seleccionado"}),
            ("contratosecop", {"estado": "En ejecución"}),
            ("bpinproceso", {"anio": "2025"}),
        ]
        for modelo, parametros in casos:
            with self.subTest(modelo=modelo):
                url = reverse(f"admin:siifweb_{modelo}_changelist")
                self.assertEqual(self.client.get(url, parametros).status_code, 200)

    def test_la_busqueda_funciona(self):
        url = reverse("admin:siifweb_contratosecop_changelist")
        respuesta = self.client.get(url, {"q": "CPS-001-2025"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "CPS-001-2025")

    def test_son_de_solo_lectura(self):
        for modelo in ("procesosecop", "contratosecop", "bpinproceso"):
            with self.subTest(modelo=modelo):
                registro = admin.site._registry[
                    {"procesosecop": ProcesoSecop, "contratosecop": ContratoSecop,
                     "bpinproceso": BpinProceso}[modelo]]
                self.assertFalse(registro.has_add_permission(None))
                self.assertFalse(registro.has_change_permission(None))

    def test_el_menu_lateral_apunta_a_paginas_que_existen(self):
        from django.conf import settings
        enlaces = [item["link"] for grupo in settings.UNFOLD["SIDEBAR"]["navigation"]
                   for item in grupo["items"]]
        self.assertIn(reverse("admin:siifweb_contratosecop_changelist"), [str(e) for e in enlaces])
        self.assertIn(reverse("admin:siifweb_procesosecop_changelist"), [str(e) for e in enlaces])
        self.assertIn(reverse("admin:siifweb_bpinproceso_changelist"), [str(e) for e in enlaces])

    def test_los_grupos_del_menu_lateral_sin_mayusculas_forzadas(self):
        """Solo la primera letra en mayuscula, salvo las siglas (pedido del usuario, 2/12/2026)."""
        from pathlib import Path

        from django.conf import settings
        css = (Path(settings.BASE_DIR) / "static" / "css" / "admin_styles.css").read_text(encoding="utf-8")
        self.assertNotIn("uppercase", css.split("#nav-sidebar h2 {", 1)[1].split("}")[0])
        for grupo in settings.UNFOLD["SIDEBAR"]["navigation"]:
            primera, *resto = grupo["title"].split()
            with self.subTest(grupo=grupo["title"]):
                self.assertTrue(primera[0].isupper())
                for palabra in resto:
                    self.assertTrue(palabra.islower() or palabra.isupper(), palabra)   # PIIP, CHIP


class PaginasQueYaExistian(AdminBase):
    """Regresion: el admin es un solo modulo y ya se rompio una vez al editarlo."""

    def test_todos_los_listados_registrados_cargan(self):
        for modelo, registro in admin.site._registry.items():
            if modelo._meta.app_label != "siifweb":
                continue
            with self.subTest(modelo=modelo.__name__):
                url = reverse(f"admin:siifweb_{modelo._meta.model_name}_changelist")
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_el_detalle_del_proyecto_es_solo_el_proyecto(self):
        """Una sola pestana: la ejecucion se revisa en la ficha, no en inlines.

        El detalle tenia seis inlines (CDP, RP, obligaciones, contratos, reservas y
        SECOP II) que repetian -recortados a 20 filas- lo que la ficha muestra
        completo y agregado.
        """
        contrato_siifweb(self.proy)
        url = reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,))
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(list(admin.site._registry[Proyecto].inlines), [])
        self.assertNotContains(respuesta, "Contratacion (SECOP II)")
        self.assertContains(respuesta,
                            reverse("admin:siifweb_proyecto_ficha_ejecucion", args=(self.proy.pk,)))

    def test_la_ayuda_del_proyecto_nuevo_va_en_el_globo_del_bpin(self):
        """Sin textos de relleno en las secciones: la nota del proyecto nuevo va al lado del BPIN."""
        for url in (reverse("admin:siifweb_proyecto_add"),
                    reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,))):
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertEqual(html.count("la proxima carga buscara su BPIN"), 1)
                self.assertIn('aria-label="Ayuda del BPIN"', html)
                self.assertNotIn("Aqui solo se editan", html)
                self.assertNotIn("la responsable es la del POAI", html)

    def test_la_pagina_de_cargas_muestra_el_tipo_secop(self):
        url = reverse("admin:siifweb_cargareporte_changelist")
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "SECOP II")

    def test_el_formulario_de_carga_ofrece_el_tipo_secop(self):
        url = reverse("admin:siifweb_cargareporte_add")
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'value="secop"')

    def test_el_reporte_financiero_sigue_en_pie(self):
        url = reverse("admin:siifweb_proyecto_reporte_financiero")
        self.assertEqual(self.client.get(url).status_code, 200)


class FormularioDeCarga(AdminBase):
    def subir(self, tipo, vigencia=""):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from siifweb.admin import CargaReporteForm
        return CargaReporteForm(
            data={"tipo_reporte": tipo, "vigencia": vigencia, "fecha_descarga": "2026-10-17"},
            files={"archivo": SimpleUploadedFile(f"{tipo}.xlsx", tipo.encode())})

    def test_los_de_rango_completo_no_piden_vigencia(self):
        for tipo in ("historial", "secop"):
            formulario = self.subir(tipo)
            self.assertTrue(formulario.is_valid(), f"{tipo}: {formulario.errors}")

    def test_el_cruce_poai_ya_no_se_ofrece(self):
        """Se dejo de usar en octubre de 2026: no aparece ni se acepta en una carga nueva."""
        from siifweb.admin import CargaReporteForm
        self.assertNotIn("poai", [v for v, _ in CargaReporteForm().fields["tipo_reporte"].choices])
        formulario = self.subir("poai")
        self.assertFalse(formulario.is_valid())
        self.assertIn("tipo_reporte", formulario.errors)

    def test_la_carga_poai_de_antes_se_sigue_leyendo_con_su_tipo(self):
        from siifweb.admin import CargaReporteForm
        from siifweb.models import CargaReporte
        vieja = CargaReporte.objects.create(tipo_reporte="poai", hash="p" * 64)
        self.assertIn("poai", [v for v, _ in CargaReporteForm(instance=vieja).fields["tipo_reporte"].choices])
        self.assertEqual(vieja.get_tipo_reporte_display()[:21], "Cruce proyectos POAI ")

    def test_los_consolidados_si_la_piden(self):
        for tipo in ("cdp", "compromisos", "obligaciones", "reservas"):
            self.assertFalse(self.subir(tipo).is_valid(), tipo)
            self.assertTrue(self.subir(tipo, vigencia=2025).is_valid(), tipo)


class MenuDelUsuario(TestCase):
    """El menu del usuario va en el encabezado y no al pie de la barra lateral (16/12/2026): lo ponen las dos
    plantillas de templates/unfold/helpers/."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        cls.proy = proyecto()

    def setUp(self):
        self.client.force_login(self.usuario)

    def _partes(self, url):
        """La pagina completa, su barra lateral y su encabezado."""
        html = self.client.get(url).content.decode()
        barra = html.split('id="nav-sidebar-inner"', 1)[1].split('id="main"', 1)[0]
        encabezado = html.split('id="header-inner"', 1)[1].split('id="content"', 1)[0]
        return html, barra, encabezado

    def test_sale_en_el_encabezado_y_no_en_la_barra_lateral(self):
        paginas = {
            "inicio": reverse("admin:index"),
            "listado": reverse("admin:siifweb_proyecto_changelist"),
            "formulario": reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,)),
        }
        for nombre, url in paginas.items():
            with self.subTest(pagina=nombre):
                html, barra, encabezado = self._partes(url)
                self.assertIn('<span class="material-symbols-outlined">person</span>', encabezado)
                self.assertIn(reverse("admin:password_change"), encabezado)
                self.assertIn('id="logout-form"', encabezado)
                self.assertNotIn("openUserLinks", barra)
                self.assertEqual(html.count('id="logout-form"'), 1)
                self.assertNotIn("Ver el sitio", encabezado)
                if nombre != "inicio":       # el boton de agregar, a la izquierda del icono
                    self.assertIn('class="addlink', encabezado)
                    self.assertLess(encabezado.index('class="addlink'), encabezado.index("openUserLinks"))

    def test_las_listas_en_espanol(self):
        """Los textos que unfold no trae en español salen de locale/."""
        respuesta = self.client.get(reverse("admin:siifweb_proyecto_changelist"))
        self.assertContains(respuesta, 'placeholder="Buscar"')
        self.assertContains(respuesta, "Filtros")
        self.assertNotContains(respuesta, "Type to search")

    def test_la_barra_de_las_listas_sin_el_conteo_de_resultados(self):
        """Con un filtro activo unfold agregaba "0 resultados (1 total)" junto a la ruta."""
        encabezado = self._partes(reverse("admin:siifweb_proyecto_changelist") + "?q=no-existe")[2]
        self.assertIn("Proyectos", encabezado)
        self.assertNotIn("resultado", encabezado)
        self.assertNotIn("total)", encabezado)

    def test_no_sale_en_las_ventanas_emergentes(self):
        for pagina in ("changelist", "add"):
            with self.subTest(pagina=pagina):
                respuesta = self.client.get(reverse(f"admin:siifweb_tercero_{pagina}"), {"_popup": "1"})
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'id="header-inner"')
                self.assertNotContains(respuesta, "openUserLinks")
                self.assertNotContains(respuesta, 'id="logout-form"')


class TituloDelProyecto(TestCase):
    """El formulario del proyecto se titula solo con el BPIN, o con el id si no tiene (pedido del usuario,
    16/12/2026)."""

    def test_la_ruta_y_la_pestana_sin_el_nombre(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@b.co", "clave"))
        for bpin in ("202500000000001", None):
            with self.subTest(bpin=bpin):
                proy = proyecto(bpin, "Nombre del proyecto")
                html = self.client.get(reverse("admin:siifweb_proyecto_change", args=(proy.pk,))).content.decode()
                ruta = html.split('id="header-inner"', 1)[1].split("</h1>", 1)[0]
                pestana = html.split("<title>", 1)[1].split("</title>", 1)[0]
                esperado = bpin or str(proy.pk)
                self.assertRegex(ruta, rf">\s*{esperado}\s*</a")
                self.assertTrue(pestana.strip().startswith(f"{esperado} |"), pestana)
                self.assertNotIn("Nombre del proyecto", ruta + pestana)


class ListasDobles(TestCase):
    """Los campos de filter_horizontal, sin textos de ayuda (pedido del usuario, 16/12/2026)."""

    def test_ningun_campo_trae_texto_de_ayuda(self):
        peticion = RequestFactory().get("/")
        peticion.user = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        revisados = 0
        for modelo, registro in admin.site._registry.items():
            for nombre in registro.filter_horizontal:
                with self.subTest(modelo=modelo.__name__, campo=nombre):
                    campo = registro.formfield_for_dbfield(modelo._meta.get_field(nombre), peticion)
                    self.assertEqual(str(campo.help_text), "")
                    revisados += 1
        self.assertGreaterEqual(revisados, 7)


class DestinoDelIngreso(TestCase):
    """El formulario de unfold no manda "next": sin LOGIN_REDIRECT_URL, quien entraba por /admin/login/ llegaba a una
    pagina que no existe (16/12/2026)."""

    @classmethod
    def setUpTestData(cls):
        get_user_model().objects.create_superuser("admin", "a@b.co", "clave")

    def ingresar(self, url):
        return self.client.post(url, {"username": "admin", "password": "clave"})

    def test_directo_por_la_pagina_de_ingreso_llega_al_inicio(self):
        self.assertRedirects(self.ingresar(reverse("admin:login")), reverse("admin:index"))

    def test_al_salir_el_mensaje_va_en_espanol(self):
        self.ingresar(reverse("admin:login"))
        respuesta = self.client.post(reverse("admin:logout"))
        self.assertContains(respuesta, "Ha cerrado la sesión correctamente")
        self.assertNotContains(respuesta, "logged out")
        self.assertNotContains(respuesta, "Gracias por")
        self.assertNotContains(respuesta, "Return to site")

    def test_la_pagina_de_ingreso_en_espanol_y_sin_el_boton_de_volver(self):
        respuesta = self.client.get(reverse("admin:login"))
        self.assertContains(respuesta, "Bienvenido de nuevo a")
        self.assertNotContains(respuesta, "Welcome back")
        self.assertNotContains(respuesta, "Return to site")

    def test_con_una_pagina_pedida_llega_a_esa_pagina(self):
        lista = reverse("admin:siifweb_proyecto_changelist")
        self.assertRedirects(self.ingresar(f"{reverse('admin:login')}?next={lista}"), lista)


class OrdenDeProceso(TestCase):
    """La accion del admin procesa en el orden que exigen los FK, no en el de seleccion."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin2", "b@b.co", "clave")

    def crear(self, tipo, vigencia):
        from siifweb.models import CargaReporte
        return CargaReporte.objects.create(tipo_reporte=tipo, vigencia=vigencia,
                                           hash=f"{tipo}-{vigencia}".ljust(64, "0"))

    def procesar_todo(self):
        return procesar_con_la_accion(self.usuario, simulado=True)

    def test_los_de_rango_completo_van_despues_de_los_consolidados(self):
        # Se crean a proposito en el orden equivocado
        self.crear("historial", None)
        self.crear("secop", None)
        self.crear("obligaciones", 2025)
        self.crear("cdp", 2024)

        procesadas = self.procesar_todo()
        vigencias = [v for _, v in procesadas]
        self.assertEqual(vigencias[:2], [2024, 2025])           # consolidados, ascendente
        self.assertTrue(all(v is None for v in vigencias[2:]))  # rango completo al final
        self.assertEqual([t for t, _ in procesadas[2:]], ["historial", "secop"])

    def test_dentro_de_una_vigencia_manda_la_cadena_y_no_el_orden_de_creacion(self):
        """Da igual como se suban: el CDP se procesa antes que el RP y este antes
        que la obligacion."""
        for tipo in ("reservas", "obligaciones", "compromisos", "cdp"):   # al reves
            self.crear(tipo, 2025)

        procesadas = self.procesar_todo()
        self.assertEqual([t for t, _ in procesadas],
                         ["cdp", "compromisos", "obligaciones", "reservas"])

    def test_el_lote_completo_de_varias_vigencias_sale_en_orden(self):
        import random

        cargas_creadas = [(tipo, vigencia)
                          for vigencia in (2024, 2025)
                          for tipo in ("cdp", "compromisos", "obligaciones", "reservas")]
        cargas_creadas += [("historial", None), ("secop", None), ("piip", None)]
        random.shuffle(cargas_creadas)
        for tipo, vigencia in cargas_creadas:
            self.crear(tipo, vigencia)

        procesadas = self.procesar_todo()
        self.assertEqual(procesadas, [
            ("cdp", 2024), ("compromisos", 2024), ("obligaciones", 2024), ("reservas", 2024),
            ("cdp", 2025), ("compromisos", 2025), ("obligaciones", 2025), ("reservas", 2025),
            ("historial", None), ("secop", None), ("piip", None),     # la ficha del PIIP, de ultima
        ])

    def test_el_orden_declarado_cubre_todos_los_tipos(self):
        from siifweb import cargas
        self.assertEqual(set(cargas.ORDEN_DE_CARGA), set(cargas.PROCESADORES))

    def test_una_carga_poai_de_antes_ya_no_se_procesa(self):
        from siifweb import cargas
        from siifweb.models import CargaReporte
        vieja = self.crear("poai", None)
        self.assertNotIn("poai", cargas.PROCESADORES)
        self.assertFalse(cargas.procesar(vieja))
        vieja.refresh_from_db()
        self.assertEqual(vieja.estado, CargaReporte.Estado.ERROR)


class Sistema(TestCase):
    def test_el_check_de_django_no_reporta_errores(self):
        salida = StringIO()
        call_command("check", stdout=salida, stderr=salida)
        self.assertNotIn("ERRORS", salida.getvalue())

    def test_no_quedan_migraciones_pendientes_de_crear(self):
        """Los modelos y las migraciones tienen que estar sincronizados."""
        salida = StringIO()
        try:
            call_command("makemigrations", "siifweb", check=True, dry_run=True,
                         stdout=salida, stderr=salida)
        except SystemExit:
            self.fail(f"faltan migraciones por crear:\n{salida.getvalue()}")

    def test_las_pruebas_no_corren_contra_produccion(self):
        from django.conf import settings
        self.assertEqual(settings.DATABASES["default"]["ENGINE"],
                         "django.db.backends.sqlite3")
        from django.core.files.storage import FileSystemStorage, default_storage
        self.assertIsInstance(default_storage, FileSystemStorage)
        # Y los archivos que suben las pruebas van a una carpeta temporal, no a media/
        self.assertNotEqual(settings.MEDIA_ROOT, settings.BASE_DIR / "media")
        self.assertIn("siifweb-pruebas-", str(settings.MEDIA_ROOT))
