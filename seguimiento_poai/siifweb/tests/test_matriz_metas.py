# -*- coding: utf-8 -*-
"""La matriz de las metas: una fila por meta con lo programado, lo reportado y el avance de cada vigencia."""
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection
from django.db.models import Sum
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from openpyxl import load_workbook

from siifweb.matriz_metas import VIGENCIAS, porcentaje
from siifweb.models import (MedidoATravesDe, MetaIndicador, ProductoMGA, ProgramacionMeta, SeguimientoMeta,
                            VigenciaMeta)


class Matriz(TestCase):
    url = "/admin/siifweb/metaindicador/matriz/"

    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        cls.meta = MetaIndicador.objects.get(codigo="MT323")
        cls.programacion = cls.meta.programaciones_de_proyectos.filter(vigencia=2026).first()
        VigenciaMeta.objects.filter(meta_indicador=cls.meta, vigencia=2026).update(valor=Decimal("8"))
        for mes, valor in ((1, "1.5"), (3, "0.5")):
            SeguimientoMeta.objects.create(meta=cls.meta, proyecto=cls.programacion.proyecto, vigencia=2026, mes=mes,
                                           valor=Decimal(valor))

    def setUp(self):
        self.client.force_login(self.usuario)

    def filas(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        return {f["codigo"]: f for f in respuesta.context["filas"]}

    def test_una_fila_por_meta_todas_en_la_pagina(self):
        self.assertEqual(len(self.filas()), MetaIndicador.objects.count())

    def test_el_reportado_y_el_avance_de_cada_vigencia(self):
        f = self.filas()["MT323"]
        self.assertEqual((f["meta_2026"], f["reportado_2026"], f["avance_2026"]), (8, 2, 25))
        self.assertEqual((f["reportado_2025"], f["avance_2025"]), (None, None))

    def test_la_descripcion_del_producto_y_como_se_mide(self):
        producto = self.meta.indicador_mga.producto_mga
        ProductoMGA.objects.filter(pk=producto.pk).update(
            descripcion_producto="Incluye las obras", medido_a_traves_de=MedidoATravesDe.objects.first())
        f = self.filas()["MT323"]
        self.assertEqual((f["producto_descripcion"], f["medido"]),
                         ("Incluye las obras", MedidoATravesDe.objects.first().nombre))

    def test_lo_programado_de_todas_las_vigencias(self):
        """Todas las programaciones estan en alguna columna, tambien las que no tienen vigencia."""
        filas = self.filas().values()
        for clave, vigencia in [(f"programado_{a}", a) for a in VIGENCIAS] + [("programado_sin", None)]:
            with self.subTest(clave):
                esperado = ProgramacionMeta.objects.filter(vigencia=vigencia).aggregate(s=Sum("meta_vigencia"))["s"]
                self.assertEqual(sum(f[clave] or 0 for f in filas), esperado or 0)
        self.assertEqual(sum(f["proyectos"] for f in filas),
                         ProgramacionMeta.objects.order_by().values("meta", "proyecto").distinct().count())

    def test_sin_reporte_o_sin_meta_el_avance_queda_vacio(self):
        self.assertIsNone(porcentaje(None, Decimal(5)))
        self.assertIsNone(porcentaje(Decimal(5), Decimal(0)))
        self.assertEqual(porcentaje(Decimal(0), Decimal(5)), 0)

    def test_sin_la_busqueda_ni_los_filtros_de_unfold(self):
        respuesta = self.client.get(self.url)
        self.assertNotContains(respuesta, 'id="searchbar"')
        self.assertNotContains(respuesta, 'id="filter-form"')

    def test_el_detalle_de_los_proyectos(self):
        respuesta = self.client.get(f"{self.url}{self.meta.pk}/proyectos/")
        proyectos = {p["pk"]: p for p in respuesta.context["proyectos"]}
        self.assertEqual(set(proyectos), set(self.meta.programaciones_de_proyectos.values_list("proyecto", flat=True)))
        suyo = proyectos[self.programacion.proyecto_id]
        self.assertEqual((suyo["reportado"], [r[:2] for r in suyo["reportes"]]), ("2", [("Ene 2026", "1,5"), ("Mar 2026", "0,5")]))
        self.assertContains(respuesta, self.programacion.proyecto.nombre)
        self.assertEqual(self.client.get(f"{self.url}999999/proyectos/").status_code, 404)

    def test_una_programacion_sin_valor_lo_dice(self):
        self.programacion.meta.programaciones_de_proyectos.filter(
            proyecto=self.programacion.proyecto, vigencia=2026).update(meta_vigencia=None)
        respuesta = self.client.get(f"{self.url}{self.meta.pk}/proyectos/")
        suyo = next(p for p in respuesta.context["proyectos"] if p["pk"] == self.programacion.proyecto_id)
        self.assertEqual(suyo["programado"][VIGENCIAS.index(2026)], "Sin valor")

    def test_el_excel_sale_con_las_columnas_a_la_vista(self):
        respuesta = self.client.get(self.url, {"metas": self.meta.pk, "descargar": "xlsx", "grupos": "seguimiento"})
        hoja = load_workbook(BytesIO(respuesta.content)).active
        titulos, valores = ([c.value for c in fila] for fila in hoja.iter_rows())
        fila = dict(zip(titulos, valores))
        self.assertEqual((fila["Código"], fila["Meta 2026"], fila["Reportado 2026"], fila["Avance % 2026"]),
                         ("MT323", 8, 2, 25))
        self.assertNotIn("Programa PDD", titulos)
        self.assertNotIn("Dependencia", titulos)

    def test_el_excel_sale_con_las_metas_filtradas_en_la_pantalla(self):
        def codigos(metas):
            respuesta = self.client.get(self.url, {"descargar": "xlsx", "metas": metas})
            return [f[0].value for f in load_workbook(BytesIO(respuesta.content)).active.iter_rows(min_row=2)]
        self.assertEqual(codigos(self.meta.pk), ["MT323"])
        self.assertEqual(codigos(""), [])

    def test_los_filtros_de_las_columnas(self):
        columnas = {c["clave"]: c for c in self.client.get(self.url).context["columnas"]}
        # Una dependencia por opcion, aunque la meta tenga varias y sus nombres traigan comas
        self.assertEqual(set(columnas["dependencia"]["opciones"]),
                         set(MetaIndicador.objects.exclude(dependencias_responsables=None)
                             .values_list("dependencias_responsables__nombre", flat=True)))
        self.assertIsNone(columnas["meta"]["opciones"])
        self.assertTrue(columnas["avance_2026"]["numero"])

    def test_el_texto_de_las_metas_se_escapa(self):
        MetaIndicador.objects.filter(pk=self.meta.pk).update(descripcion='Aulas "A" & <b')
        self.assertContains(self.client.get(self.url), "Aulas &quot;A&quot; &amp; &lt;b")

    def test_no_hace_una_consulta_por_meta(self):
        with CaptureQueriesContext(connection) as consultas:
            self.client.get(self.url)
        self.assertLess(len(consultas), 40)

    def test_pide_permiso_de_ver_las_metas(self):
        otro = get_user_model().objects.create_user("otro", password="x", is_staff=True)
        self.client.force_login(otro)
        direcciones = (self.url, f"{self.url}{self.meta.pk}/proyectos/")
        for url in direcciones:
            self.assertEqual(self.client.get(url).status_code, 403)
        otro.user_permissions.add(Permission.objects.get(codename="view_metaindicador"))
        for url in direcciones:
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_la_lista_lleva_a_la_matriz(self):
        self.assertContains(self.client.get(reverse("admin:siifweb_metaindicador_changelist")), f'href="{self.url}"')
