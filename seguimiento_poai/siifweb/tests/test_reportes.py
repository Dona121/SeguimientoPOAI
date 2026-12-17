# -*- coding: utf-8 -*-
"""Los reportes: el indice y los tres reportes (Financiero, Plan indicativo y Proyectos
programados), cada uno con su pagina y su Excel.

La base de pruebas ya trae el catalogo de metas y la programacion: las migraciones 0012 y
0014 los cargan al crearla.
"""
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import RequestFactory, TestCase
from django.urls import reverse
from openpyxl import load_workbook

from siifweb import registro_reportes, reportes
from siifweb.models import LineaEstrategica, MetaIndicador, ProgramacionMeta


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")

    def setUp(self):
        self.client.force_login(self.usuario)

    def excel(self, nombre_url, **filtros):
        respuesta = self.client.get(reverse(nombre_url), {"descargar": "xlsx", **filtros})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("attachment;", respuesta["Content-Disposition"])
        hoja = load_workbook(BytesIO(respuesta.content)).active
        # Sin formato (28/11/2026): los encabezados en la fila 1 y los datos desde la 2
        encabezados = [c.value for c in hoja[1]]
        filas = [dict(zip(encabezados, [c.value for c in f])) for f in hoja.iter_rows(min_row=2)]
        return hoja, encabezados, filas


class SinFormato(Base):
    """Los tres reportes salen como Tabla de Excel y nada mas (pedido del usuario, 28/11/2026)."""

    def test_tabla_de_excel_sin_colores_bordes_ni_fila_de_grupos(self):
        for nombre in ("reporte_financiero", "reporte_plan", "reporte_proyectos"):
            with self.subTest(reporte=nombre):
                hoja, encabezados, _ = self.excel(f"admin:siifweb_proyecto_{nombre}")
                self.assertEqual(hoja.merged_cells.ranges, set())
                tabla = next(iter(hoja.tables.values()))
                self.assertTrue(tabla.ref.startswith("A1:"))
                self.assertEqual(tabla.tableStyleInfo.name, "TableStyleMedium2")
                for celda in (c for fila in hoja.iter_rows() for c in fila):
                    self.assertIsNone(celda.fill.fgColor.rgb if celda.fill.fill_type else None)
                    self.assertFalse(celda.font.bold)
                    self.assertIsNone(celda.border.left.style)
                    if not celda.is_date:
                        self.assertEqual(celda.number_format, "General")


class VigenciasQueNoSeOfrecen(Base):
    """Una vigencia que el selector no ofrece (un enlace viejo) no filtra: antes el selector decia "Todas" y
    el reporte salia filtrado y vacio (revision de codigo, 5/12/2026)."""

    def test_no_filtran_el_reporte(self):
        _, _, todas = self.excel("admin:siifweb_proyecto_reporte_proyectos")
        _, _, con_1999 = self.excel("admin:siifweb_proyecto_reporte_proyectos", vigencia=1999)
        self.assertTrue(todas)
        self.assertEqual(len(con_1999), len(todas))
        pagina = self.client.get(reverse("admin:siifweb_proyecto_reporte_proyectos"), {"vigencia": 1999})
        selector = next(f for f in pagina.context["filtros"] if f["tipo"] == "vigencias")
        self.assertEqual(selector["valor"], [])


class ElRegistro(Base):
    """Desde el 5/12/2026 cada reporte es una clase en el modulo de su app (siifweb/registro_reportes.py)."""

    def test_las_direcciones_de_siempre(self):
        esperadas = {
            "financiero": "/admin/siifweb/proyecto/reporte-financiero/",
            "plan": "/admin/siifweb/proyecto/reporte-plan-indicativo/",
            "proyectos": "/admin/siifweb/proyecto/reporte-proyectos-programados/",
            "regalias_fisico": "/admin/siifweb/proyecto/reporte-seguimiento-fisico-regalias/",
            "regalias_indicadores": "/admin/siifweb/proyecto/reporte-indicadores-proyectos-regalias/",
        }
        self.assertEqual([c.clave for c in registro_reportes.clases()], list(esperadas))
        for clave, url in esperadas.items():
            with self.subTest(clave):
                self.assertEqual(reverse(f"admin:siifweb_proyecto_reporte_{clave}"), url)

    def test_un_reporte_se_prueba_sin_el_admin(self):
        solicitud = RequestFactory().get("/", {"vigencia": ["1999", "x"], "bpin": "123, 456 789"})
        solicitud.user = self.usuario
        reporte = registro_reportes.ReporteFinanciero(solicitud)
        self.assertTrue(reporte.permiso())
        self.assertEqual(reporte.lista("bpin"), ["123", "456", "789"])
        self.assertEqual(reporte.vigencias([2025, 2026]), [])
        self.assertEqual(reporte.vigencias([1999]), [1999])


class ElIndice(Base):
    def test_trae_los_tres_reportes(self):
        respuesta = self.client.get(reverse("admin:siifweb_proyecto_reportes"))
        self.assertEqual(respuesta.status_code, 200)
        for nombre in ("reporte_financiero", "reporte_plan", "reporte_proyectos"):
            with self.subTest(reporte=nombre):
                self.assertContains(respuesta, reverse(f"admin:siifweb_proyecto_{nombre}"))
        self.assertNotContains(respuesta, "columnas - Excel")   # sin columnas ni formato (2/12/2026)

    def test_el_menu_apunta_al_indice(self):
        from django.conf import settings
        enlaces = [str(i["link"]) for g in settings.UNFOLD["SIDEBAR"]["navigation"] for i in g["items"]]
        self.assertIn(reverse("admin:siifweb_proyecto_reportes"), enlaces)

    def test_las_vigencias_del_filtro_no_se_repiten(self):
        for nombre in ("reporte_financiero", "reporte_proyectos"):
            with self.subTest(reporte=nombre):
                filtros = self.client.get(reverse(f"admin:siifweb_proyecto_{nombre}")).context["filtros"]
                vigencias = next(f for f in filtros if f["tipo"] == "vigencias")["opciones"]
                self.assertEqual(len(vigencias), len(set(vigencias)))
                self.assertEqual(vigencias, sorted(vigencias))

    def test_la_vigencia_es_un_desplegable_con_casillas(self):
        """Para elegir varias a la vez (pedido del usuario, 2/12/2026)."""
        from .fabricas import cadena, proyecto
        cadena(proyecto(), vigencia=2024)
        cadena(proyecto("202500000000002"), vigencia=2025, nro="2")
        for nombre in ("reporte_financiero", "reporte_proyectos", "reporte_regalias_fisico"):
            with self.subTest(reporte=nombre):
                url = reverse(f"admin:siifweb_proyecto_{nombre}")
                sin_elegir = self.client.get(url)
                opciones = next(f for f in sin_elegir.context["filtros"] if f["tipo"] == "vigencias")["opciones"]
                self.assertGreaterEqual(len(opciones), 2)
                self.assertContains(sin_elegir, '<span class="resumen">Todas</span>')
                elegidas = opciones[-2:]
                html = self.client.get(url, {"vigencia": elegidas}).content.decode()
                self.assertEqual(html.count('<details class="multi">'), 1)
                self.assertIn(f'<span class="resumen">{elegidas[0]}, {elegidas[1]}</span>', html)
                for v in opciones:
                    self.assertIn(f'type="checkbox" name="vigencia" value="{v}"', html)
                    self.assertEqual(f'value="{v}" checked' in html, v in elegidas)

    def test_cada_reporte_tiene_su_pagina(self):
        for nombre in ("reporte_financiero", "reporte_plan", "reporte_proyectos"):
            with self.subTest(reporte=nombre):
                respuesta = self.client.get(reverse(f"admin:siifweb_proyecto_{nombre}"))
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'name="descargar" value="xlsx"')
                # Sin la seccion de columnas (28/11/2026)
                self.assertNotContains(respuesta, "Columnas del reporte")
                self.assertContains(respuesta, reverse("admin:siifweb_proyecto_reportes"))


class LosPermisos(Base):
    def entrar_como(self, rol):
        usuario = get_user_model().objects.create_user(f"u_{rol}", "x@b.co", "clave", is_staff=True)
        if rol:
            usuario.groups.add(Group.objects.get(name=rol))
        self.client.force_login(usuario)

    def test_los_roles_solo_ven_el_financiero(self):
        for rol in ("Consulta", "Seguimiento"):
            with self.subTest(rol=rol):
                self.entrar_como(rol)
                respuesta = self.client.get(reverse("admin:siifweb_proyecto_reportes"))
                self.assertContains(respuesta, reverse("admin:siifweb_proyecto_reporte_financiero"))
                self.assertNotContains(respuesta, reverse("admin:siifweb_proyecto_reporte_plan"))
                self.assertEqual(self.client.get(reverse("admin:siifweb_proyecto_reporte_plan")).status_code, 403)
                self.assertEqual(self.client.get(reverse("admin:siifweb_proyecto_reporte_proyectos")).status_code, 403)

    def test_sin_ningun_reporte_el_indice_da_403(self):
        self.entrar_como(None)
        self.assertEqual(self.client.get(reverse("admin:siifweb_proyecto_reportes")).status_code, 403)


class PlanIndicativo(Base):
    URL = "admin:siifweb_proyecto_reporte_plan"

    def test_una_fila_por_meta_en_orden(self):
        hoja, encabezados, filas = self.excel(self.URL)
        self.assertEqual(len(filas), MetaIndicador.objects.count())
        codigos = [f["Código Meta"] for f in filas]
        self.assertEqual(codigos, sorted(codigos))
        self.assertEqual(encabezados, [c[1] for c in reportes.columnas_plan()])
        self.assertEqual(hoja.title, "Plan indicativo")

    def test_las_columnas_de_qrypi_que_hay_en_los_modelos(self):
        _, encabezados, _ = self.excel(self.URL)
        for columna in ("Línea Estratégica", "Indicador de resultado", "ODS", "Sector PDD",
                        "Número Programa PDD", "Programa PDD", "Sector de inversión",
                        "Programa Presupuestal", "Producto", "Indicador de producto principal",
                        "Meta de cuatrienio", "Responsable", "Meta Física Esperada 2024",
                        "Meta Física Esperada 2027"):
            with self.subTest(columna=columna):
                self.assertIn(columna, encabezados)

    def test_los_datos_de_una_meta(self):
        meta = MetaIndicador.objects.get(codigo="MT323")
        _, _, filas = self.excel(self.URL, mt="MT323")
        self.assertEqual(len(filas), 1)
        fila = filas[0]
        self.assertEqual(fila["Código del indicador principal"], meta.indicador_mga.codigo)
        self.assertEqual(Decimal(str(fila["Meta de cuatrienio"])), meta.meta_cuatrenio)
        for v in meta.vigencias.all():
            self.assertEqual(Decimal(str(fila[f"Meta Física Esperada {v.vigencia}"])), v.valor)

    def test_el_filtro_de_linea(self):
        linea = LineaEstrategica.objects.first()
        _, _, filas = self.excel(self.URL, linea=linea.pk)
        esperadas = MetaIndicador.objects.filter(programa_pdd__sector_pdd__linea_estrategica=linea).count()
        self.assertEqual(len(filas), esperadas)


class ProyectosProgramados(Base):
    URL = "admin:siifweb_proyecto_reporte_proyectos"

    def test_una_fila_por_programacion(self):
        hoja, encabezados, filas = self.excel(self.URL)
        self.assertEqual(len(filas), ProgramacionMeta.objects.count())
        self.assertEqual(encabezados, [c[1] for c in reportes.columnas_proyectos()])
        for columna in ("BPIN", "Vigencia PI", "Nombre del proyecto", "Tipo de banco",
                        "Meta del proyecto", "Municipio", "Código Meta", "Programa PDD"):
            with self.subTest(columna=columna):
                self.assertIn(columna, encabezados)

    def test_los_filtros_de_vigencia_y_mt(self):
        _, _, filas = self.excel(self.URL, vigencia="2025", mt="MT323")
        esperadas = ProgramacionMeta.objects.filter(vigencia=2025, meta__codigo="MT323").count()
        self.assertEqual(len(filas), esperadas)
        self.assertTrue(all(f["Vigencia PI"] == 2025 and f["Código Meta"] == "MT323" for f in filas))

    def test_la_meta_del_proyecto_va_exacta(self):
        _, _, filas = self.excel(self.URL, mt="MT323")
        self.assertIn(Decimal("3.0976"), [Decimal(str(f["Meta del proyecto"])) for f in filas
                                          if f["Meta del proyecto"] is not None])

    def test_no_hace_una_consulta_por_fila(self):
        """Con 1.609 filas, armar la meta de cada una por separado eran 3.226 consultas."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as consultas:
            self.excel(self.URL)
        self.assertLess(len(consultas), 30)


class FinancieroConTodosLosProyectos(Base):
    """Pedido del usuario (12/12/2026): el reporte parte de los proyectos. Sin filtro de vigencia, el que no
    tiene documentos de la cadena sale en una fila con sus datos, sin vigencia y con los valores en cero; con
    vigencias elegidas solo salen los documentos de esas vigencias."""
    URL = "admin:siifweb_proyecto_reporte_financiero"

    def setUp(self):
        super().setUp()
        from .fabricas import cadena, proyecto
        self.con_cadena = proyecto("202500000000001", "Con cadena")
        cadena(self.con_cadena, vigencia=2025)
        cadena(self.con_cadena, vigencia=2024, nro="2")
        self.sin_documentos = proyecto("202500000000002", "Sin documentos")

    def filas(self, **filtros):
        _, _, filas = self.excel(self.URL, **filtros)
        return {(f["BPIN"], f["Vigencia"]): f for f in filas}

    def test_el_proyecto_sin_documentos_sale_sin_vigencia_y_en_cero(self):
        filas = self.filas()
        self.assertEqual(sorted(filas, key=lambda k: (k[0], k[1] or 0)),
                         [("202500000000001", 2024), ("202500000000001", 2025), ("202500000000002", None)])
        fila = filas[("202500000000002", None)]
        self.assertEqual(fila["Nombre del proyecto"], "Sin documentos")
        self.assertEqual(fila["ValorCertificado"], 0)
        self.assertIsNone(fila["FechaPrimerCDP"])
        self.assertEqual(filas[("202500000000001", 2025)]["ValorCertificado"], 10000000)

    def test_una_reserva_sin_cdp_de_origen_sale_sin_vigencia(self):
        """Pasa cuando no se ha cargado el consolidado de CDP de la vigencia anterior."""
        from datetime import date

        from siifweb.models import Reserva, ReservaImputacion

        from .fabricas import catalogos, tercero
        rubro, fuente, _ = catalogos()
        reserva = Reserva.objects.create(vigencia=2024, nro_reserva="1", fecha_reserva=date(2024, 1, 2),
                                         beneficiario=tercero())
        ReservaImputacion.objects.create(reserva=reserva, rubro=rubro, fuente=fuente, proyecto=self.con_cadena,
                                         valor_reserva=300, valor_reserva_def=300, obligaciones_reserva=0,
                                         pagos_reserva=0, saldo_reserva=300)
        filas = self.filas(bpin="202500000000001")
        self.assertEqual([v for _, v in filas], [None, 2024, 2025])
        self.assertEqual(filas[("202500000000001", None)]["ValorSaldoReservas"], 300)

    def test_salen_todos_los_proyectos_del_aplicativo(self):
        from siifweb.models import Proyecto
        self.assertEqual({b for b, _ in self.filas()}, set(Proyecto.objects.values_list("bpin", flat=True)))

    def test_con_vigencia_solo_salen_los_documentos_de_esa_vigencia(self):
        self.assertEqual(set(self.filas(vigencia=2024)), {("202500000000001", 2024)})
        self.assertEqual(set(self.filas(vigencia=[2024, 2025])),
                         {("202500000000001", 2024), ("202500000000001", 2025)})

    def test_el_filtro_de_bpin_y_de_nombre(self):
        self.assertEqual(set(self.filas(bpin="202500000000002")), {("202500000000002", None)})
        self.assertEqual({b for b, _ in self.filas(nombre="con cadena")}, {"202500000000001"})
