# -*- coding: utf-8 -*-
"""La matriz de las metas: una fila por meta con la meta, lo reportado y el avance de cada vigencia."""
import re
from datetime import date
from decimal import Decimal
from html import unescape
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection
from django.db.models import Count
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from openpyxl import load_workbook

from siifweb.matriz_metas import VIGENCIAS, columnas, porcentaje
from siifweb.models import (IndicadorMGA, MedidoATravesDe, MetaIndicador, PeriodoReporte, ProductoMGA, ProgramacionMeta,
                            SeguimientoMeta, VigenciaMeta)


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

    def test_de_cada_vigencia_solo_la_meta(self):
        """Lo que programan los proyectos no va sumado en la fila de la meta: va en el detalle de cada uno."""
        titulos = [c["titulo"] for c in self.client.get(self.url).context["columnas"]]
        self.assertLessEqual({f"Meta {a}" for a in VIGENCIAS}, set(titulos))
        self.assertFalse([x for x in titulos if x.startswith("Programado")])
        self.assertEqual(sum(f["proyectos"] for f in self.filas().values()),
                         ProgramacionMeta.objects.order_by().values("meta", "proyecto").distinct().count())
        self.assertContains(self.client.get(f"{self.url}{self.meta.pk}/proyectos/"), "Programado 2026")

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

    def test_una_vigencia_por_fuera_del_plan_sale_en_el_detalle(self):
        ProgramacionMeta.objects.create(proyecto=self.programacion.proyecto, meta=self.meta, vigencia=2029,
                                        meta_vigencia=Decimal("5"))
        respuesta = self.client.get(f"{self.url}{self.meta.pk}/proyectos/")
        self.assertEqual(list(respuesta.context["vigencias"]), [*VIGENCIAS, 2029])
        suyo = next(p for p in respuesta.context["proyectos"] if p["pk"] == self.programacion.proyecto_id)
        self.assertEqual(suyo["programado"][-1], "5")
        self.assertContains(respuesta, "Programado 2029")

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
        respuesta = self.client.get(self.url)
        columnas = {c["clave"]: c for c in respuesta.context["columnas"]}
        # Todas llevan la casilla para escribir y la lista de valores
        self.assertContains(respuesta, 'class="elegir"', count=len(columnas))
        self.assertTrue(columnas["avance_2026"]["numero"])
        # La dependencia y el indicador PDD, uno por linea: una meta puede tener varios y los nombres traen comas
        self.assertEqual({c for c in columnas if columnas[c]["varios"]}, {"dependencia", "indicadores_pdd"})
        filas = {f["codigo"]: f for f in respuesta.context["filas"]}
        varias = MetaIndicador.objects.annotate(n=Count("dependencias_responsables")).filter(n__gt=1).first()
        self.assertEqual(filas[varias.codigo]["dependencia_v"].split("\n"),
                         [d.nombre for d in varias.dependencias_responsables.all()])
        varios = MetaIndicador.objects.annotate(n=Count("indicadores_pdd")).filter(n__gt=1).first()
        self.assertEqual(len(filas[varios.codigo]["indicadores_pdd_v"].split("\n")), varios.n)

    def test_los_titulos_de_cada_vigencia_van_bajo_uno_comun(self):
        respuesta = self.client.get(self.url)
        columnas = {c["clave"]: c for c in respuesta.context["columnas"]}
        self.assertEqual([(columnas[c]["nombre"], columnas[c]["comun"]) for c in ("meta_2024", "meta_2026", "reportado_2026")],
                         [("2024", ("Meta", 4)), ("2026", None), ("Reportado", ("2026", 2))])
        # Las celdas de arriba suman las mismas columnas que los titulos
        agrupa = respuesta.content.decode().split('<tr class="agrupa">')[1].split("</tr>")[0]
        anchos = [int(x) for x in re.findall(r'comun" colspan="(\d+)"', agrupa)]
        self.assertEqual(agrupa.count("<th") - len(anchos) + sum(anchos), len(columnas))

    def test_el_orden_de_las_columnas_es_el_del_plan_indicativo_en_excel(self):
        self.assertEqual([c[0] for c in columnas()], [
            "codigo", "linea", "indicadores_pdd", "sector_pdd", "programa_pdd", "sector_mga", "programa_mga", "producto",
            "indicador", "producto_descripcion", "medido", "unidad", "cuatrienio", "dependencia",
            "meta_2024", "meta_2025", "meta_2026", "meta_2027", "proyectos",
            *(f"{c}_{a}" for a in VIGENCIAS for c in ("reportado", "avance"))])

    def test_el_codigo_del_producto_va_aparte_y_se_filtra_por_el_texto_entero(self):
        f = self.filas()["MT323"]
        codigo, nombre = f["producto"].split(" - ", 1)
        self.assertIn(f'data-v="{f["producto"]}"><div class="cod">{codigo}</div><div class="tx" title="{nombre}">{nombre}</div>',
                      f["celdas"])

    def test_la_vigencia_sin_meta_va_en_gris(self):
        VigenciaMeta.objects.filter(meta_indicador=self.meta, vigencia=2027).update(valor=0)
        celdas = self.filas()["MT323"]["celdas"]
        self.assertRegex(celdas, r'c-meta_2027 num cero" data-v="0')
        self.assertNotRegex(celdas, r"c-meta_2026 num cero")

    def test_el_indicador_hace_de_nombre_de_la_meta(self):
        """La columna Meta repetia el nombre del indicador, que va siempre a la vista."""
        columnas = {c["titulo"]: c for c in self.client.get(self.url).context["columnas"]}
        self.assertNotIn("g-", columnas["Indicador"]["clase"])
        self.assertNotIn("Meta", columnas)

    def test_el_texto_del_indicador_se_escapa(self):
        IndicadorMGA.objects.filter(pk=self.meta.indicador_mga_id).update(descripcion='Aulas "A" & <b')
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

    # -- El modal del proyecto, el mismo de la ficha de la meta --

    def enlace(self, html, proyecto):
        """Los data-* del enlace que abre el modal de ese proyecto."""
        for trozo in html.split("<a ")[1:]:
            if "data-detalle" in trozo and f'data-proyecto="{proyecto}"' in trozo:
                return dict(re.findall(r'data-([a-z-]+)="([^"]*)"', unescape(trozo.split(">", 1)[0]
                                                                          .replace("&quot;", "\x01"))))
        self.fail(f"No hay enlace del proyecto {proyecto}")

    def test_el_modal_trae_lo_mismo_que_en_la_ficha(self):
        proyecto = self.programacion.proyecto_id
        ficha = self.client.get(reverse("admin:siifweb_metaindicador_ficha", args=(self.meta.pk,))).content.decode()
        matriz = self.client.get(f"{self.url}{self.meta.pk}/proyectos/").content.decode()
        de_la_ficha, de_la_matriz = self.enlace(ficha, proyecto), self.enlace(matriz, proyecto)
        # En la matriz hay una fila por proyecto y no por vigencia
        self.assertEqual({**de_la_ficha, "vigencia": ""}, de_la_matriz)
        self.assertEqual(de_la_matriz["meta-id"], str(self.meta.pk))
        self.assertIn("1,5", de_la_matriz["seguimientos"])

    def test_los_formularios_del_modal_segun_los_permisos(self):
        PeriodoReporte.objects.update_or_create(vigencia=2026, defaults={"fecha_inicio": date(2026, 1, 1),
                                                                         "fecha_fin": date(2100, 1, 1)})
        completa = self.client.get(self.url)
        for marca in ('id="modal-detalle"', 'id="editar-plantilla"', 'id="seguimiento-plantilla"', "js/ficha_meta"):
            self.assertContains(completa, marca)
        lector = get_user_model().objects.create_user("lector", password="x", is_staff=True)
        lector.user_permissions.add(Permission.objects.get(codename="view_metaindicador"))
        self.client.force_login(lector)
        de_ver = self.client.get(self.url)
        self.assertContains(de_ver, 'id="modal-detalle"')
        for marca in ('id="editar-plantilla"', 'id="seguimiento-plantilla"'):
            self.assertNotContains(de_ver, marca)
        datos = self.enlace(self.client.get(f"{self.url}{self.meta.pk}/proyectos/").content.decode(),
                            self.programacion.proyecto_id)
        self.assertEqual((datos["editar-url"], datos["observacion-url"], datos["editar"]), ("", "", ""))

    def test_un_proyecto_que_reporto_sin_estar_programado_tambien_abre_el_modal(self):
        self.meta.programaciones_de_proyectos.filter(proyecto=self.programacion.proyecto).delete()
        datos = self.enlace(self.client.get(f"{self.url}{self.meta.pk}/proyectos/").content.decode(),
                            self.programacion.proyecto_id)
        self.assertEqual((datos["meta"], datos["reportables"]), ("MT323", "[]"))

    def test_despues_de_guardar_llega_la_fila_actualizada(self):
        """Lo que pide la matriz para actualizar una meta sin recargar la pagina."""
        SeguimientoMeta.objects.create(meta=self.meta, proyecto=self.programacion.proyecto, vigencia=2026, mes=4,
                                       valor=Decimal("2"))
        url = f"{self.url}{self.meta.pk}/proyectos/"
        self.assertNotContains(self.client.get(url), "<template>")
        respuesta = self.client.get(url, {"fila": "1"})
        self.assertRegex(respuesta.content.decode(), r'c-reportado_2026 g-seguimiento num" data-v="4\.?0*">4</td>')
        # La misma fila que la de la pagina completa
        suya = next(f for f in self.client.get(self.url).context["filas"] if f["id"] == self.meta.pk)
        self.assertEqual(respuesta.context["celdas"], suya["celdas"])
