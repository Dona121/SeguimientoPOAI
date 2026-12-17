"""La lista propia de los proyectos de regalias (28/11/2026, a prueba).

Es la de Unfold (busqueda, filtros, paginas, acciones) con una tabla que agrupa los datos de cada
proyecto y, arriba, los conteos por estado. Ver ProyectoRegaliasAdmin.datos_de_la_lista y siifweb.lista_propia.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.admin.views.main import ORDER_VAR, SEARCH_VAR
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils import timezone

from regalias.admin import IndicadorFilter, MetaPDDFilter
from regalias.models import ContratoRegalias, EstadoProyectoRegalias, ProyectoRegalias
from siifweb.models import IndicadorCatalogo, MetaIndicador, ProductoCatalogo, UnidadMedida

from .fabricas import DEPARTAMENTO, DESCENTRALIZADA, MUNICIPIO, catalogos, estado, proyecto, usuario_de

LISTA = reverse("admin:regalias_proyectodepartamento_changelist")
MUNICIPIOS = reverse("admin:regalias_proyectomunicipio_changelist")


def con_valores(p, **valores):
    ProyectoRegalias.objects.filter(pk=p.pk).update(**valores)


class LaTabla(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de("Regalías", "regalias")
        cat = catalogos()
        cls.via = proyecto("2025000050001", DEPARTAMENTO, nombre="Construcción de la vía Sincelejo - Corozal",
                           estado=estado(EstadoProyectoRegalias.CONTRATADO_EN_EJECUCION), sector=cat["sector"],
                           dependencia=cat["dependencia"], avance_fisico=Decimal("78.5"),
                           avance_financiero=Decimal("63"), fecha_aprobacion=date(2025, 1, 12),
                           fecha_acta_inicio=date(2025, 4, 9), horizonte=timezone.localdate() - timedelta(days=10), fecha_corte=date(2026, 10, 31))
        con_valores(cls.via, valor_total=Decimal("19692001937"), valor_sgr=Decimal("18100000000"),
                    valor_pagos=Decimal("12400000000"))
        ContratoRegalias.objects.create(proyecto=cls.via, numero="LP-002-2025", nombre_contratista="Consorcio Vías",
                                        es_principal=True)
        ContratoRegalias.objects.create(proyecto=cls.via, numero="CPS-001-2025")
        cls.terminado = proyecto("2025000050002", DEPARTAMENTO, estado=estado(EstadoProyectoRegalias.TERMINADO),
                                 horizonte=date(2024, 6, 30))
        producto = ProductoCatalogo.objects.create(codigo="9999901", nombre="Producto de prueba")
        kilometros = UnidadMedida.objects.get_or_create(nombre="Kilómetros")[0]
        via_urbana = IndicadorCatalogo.objects.create(codigo="999990100", producto=producto, nombre="Vía urbana mejorada",
                                                      unidad_medida=kilometros)
        programado = cls.via.indicadores_programados.create(indicador=via_urbana, acumula=True, formulado=True,
                                                            meta_total=Decimal("4.0976"))
        # 2027 en cero: sale como las demas (5/12/2026)
        for vigencia, valor in ((2026, "3.0976"), (2025, "1"), (2027, "0")):
            programado.vigencias.create(vigencia=vigencia, valor=Decimal(valor))

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_cada_proyecto_muestra_sus_datos_agrupados(self):
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, '<table class="lp result-list">')
        for texto in ("Construcción de la vía Sincelejo - Corozal", "Secretaría de Infraestructura - Transporte",
                      "CONTRATADO EN EJECUCIÓN", "Contrato LP-002-2025", "Consorcio Vías", "2 contratos",
                      "$ 19.692.001.937", "$ 18.100.000.000", "78,50 %", "63,00 %", "Sin contratos",
                      '<dt title="Fecha del acta de inicio">Acta de inicio</dt>', "09/04/2025", "31/10/2026"):
            self.assertContains(respuesta, texto)
        # Sin lo pagado ni la calificacion (decision del usuario, 28/11/2026)
        self.assertNotContains(respuesta, "$ 12.400.000.000")
        self.assertNotContains(respuesta, "Pagado")
        self.assertNotContains(respuesta, "Calificación")

    def test_los_valores_por_clasificacion_solo_los_que_tiene(self):
        """30/11/2026: todas las clasificaciones, para ver que proyectos tienen cuales."""
        con_valores(self.terminado, valor_total=Decimal("700"), valor_sgr=Decimal(0), valor_nacion=Decimal("400"),
                    valor_otros=Decimal("200"), valor_otras_no_suifp=Decimal("100"))
        respuesta = self.client.get(LISTA, {"estado": "todos"})
        filas = {p.pk: p for p in respuesta.context["proyectos"]}
        self.assertEqual([corto for corto, *_ in filas[self.terminado.pk].valores],
                         ["Total", "Nación", "Otros", "Otras no SUIFP"])            # sin el SGR en cero
        self.assertEqual([corto for corto, *_ in filas[self.via.pk].valores], ["Total", "SGR"])
        self.assertContains(respuesta, '<dt title="Valor otras fuentes no SUIFP">Otras no SUIFP</dt><dd>$ 100</dd>',
                            html=True)

    def test_los_encabezados_van_sin_subtitulos(self):
        """Los campos que iban debajo de cada titulo se quitaron (pedido del usuario, 16/12/2026): el titulo
        ordena por un campo y el detalle queda en la fila."""
        html = self.client.get(LISTA).content.decode()
        tabla = html.split('<table class="lp result-list">', 1)[1].split("</thead>", 1)[0]
        titulos = [" ".join(strip_tags(th.split("<span", 1)[0]).split()) for th in tabla.split("<th>")[1:]]
        self.assertEqual(titulos[:5], ["Proyecto", "Estado y contrato", "Valores", "Avance", "Fechas"])
        self.assertIn('title="Ordenar por total"', tabla)

    def test_las_fechas_van_en_dos_columnas_y_solo_las_que_hay(self):
        respuesta = self.client.get(LISTA)
        via = next(p for p in respuesta.context["proyectos"] if p.pk == self.via.pk)
        self.assertEqual([[corto for corto, *_ in mitad] for mitad in via.fechas],
                         [["Aprobación", "Acta de inicio"], ["Horizonte", "Corte"]])

    def test_los_indicadores_con_lo_programado_por_vigencia(self):
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, "Indicadores y programación")
        self.assertContains(respuesta, 'title="999990100 - Vía urbana mejorada"')
        self.assertContains(respuesta, "999990100 - Vía urbana mejorada</div>")
        # Con todos sus decimales, sin redondear (pedido del usuario, 6/12/2026: antes salia 3,098)
        self.assertContains(respuesta, "<div>2025 - 1 Kilómetros</div><div>2026 - 3,0976 Kilómetros</div>"
                                       "<div>2027 - 0 Kilómetros</div>")

    def test_el_codigo_de_la_meta_pdd_va_antes_del_indicador(self):
        """Pedido del usuario (7/12/2026): "MT047 - 999990100 - Vía urbana mejorada"; sin meta, como antes. Con
        varias (10/12/2026), "MT047, MT050 - 999990100"."""
        meta, otra = MetaIndicador.objects.exclude(codigo=None).order_by("codigo", "pk")[:2]
        for programado in self.via.indicadores_programados.all():
            programado.metas_pdd.set([meta])
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, f'title="{meta.codigo} - 999990100 - Vía urbana mejorada"')
        self.assertContains(respuesta, f"{meta.codigo} - 999990100 - Vía urbana mejorada</div>")
        for programado in self.via.indicadores_programados.all():
            programado.metas_pdd.set([otra, meta])
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, f"{meta.codigo}, {otra.codigo} - 999990100 - Vía urbana mejorada</div>")

    def test_sin_ver_la_programacion_fisica_no_hay_indicadores(self):
        consulta = get_user_model().objects.create_user("consulta", "consulta@sucre.gov.co", "clave", is_staff=True)
        consulta.user_permissions.add(Permission.objects.get(content_type__app_label="regalias",
                                                             codename="view_proyectodepartamento"))
        self.client.force_login(consulta)
        respuesta = self.client.get(LISTA)
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, "Indicadores y programación")
        self.assertNotContains(respuesta, "Vía urbana mejorada")

    def test_el_horizonte_pasado_es_vencido_solo_sin_terminar(self):
        respuesta = self.client.get(LISTA)
        filas = {p.bpin: p for p in respuesta.context["proyectos"]}
        self.assertTrue(filas["2025000050001"].vencido)
        self.assertFalse(filas["2025000050002"].vencido)
        self.assertContains(respuesta, "Horizonte vencido", count=1)

    def test_el_enlace_al_proyecto_conserva_los_filtros(self):
        respuesta = self.client.get(LISTA, {SEARCH_VAR: "2025000050001"})
        cambio = reverse("admin:regalias_proyectodepartamento_change", args=[self.via.pk])
        self.assertContains(respuesta, f'href="{cambio}?_changelist_filters=q%3D2025000050001"', count=2)

    def test_las_acciones_siguen_con_su_casilla(self):
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, f'name="_selected_action" value="{self.via.pk}"')
        self.assertContains(respuesta, 'id="action-toggle"')

    def test_ordena_desde_los_encabezados(self):
        respuesta = self.client.get(LISTA)
        columnas = respuesta.context["cl"].list_display
        total = columnas.index("valor_total")
        self.assertIn(f"{ORDER_VAR}={total}", respuesta.context["orden"]["valores"]["url"])
        # Al entrar, los BPIN mas nuevos primero
        self.assertEqual(respuesta.context["orden"]["proyecto"]["sentido"], "desc")
        self.assertEqual([p.bpin for p in self.client.get(LISTA, {"estado": "todos"}).context["proyectos"]],
                         ["2025000050002", "2025000050001"])
        bajando = self.client.get(LISTA, {ORDER_VAR: f"-{total}", "estado": "todos"})
        self.assertEqual([p.bpin for p in bajando.context["proyectos"]], ["2025000050001", "2025000050002"])
        self.assertEqual(bajando.context["orden"]["valores"]["sentido"], "desc")
        # El BPIN queda de desempate: sin flecha, y su enlace lo vuelve el orden principal
        self.assertEqual(bajando.context["orden"]["proyecto"]["sentido"], "")
        self.assertIn(f"{ORDER_VAR}=1.-{total}", bajando.context["orden"]["proyecto"]["url"])

    def test_la_ventana_emergente_usa_la_tabla_de_unfold(self):
        respuesta = self.client.get(LISTA, {"_popup": "1"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, '<table class="lp result-list">')
        self.assertNotContains(respuesta, "lp-estados")


class ElTituloDelFormulario(TestCase):
    def test_solo_el_bpin_en_la_ruta_y_en_la_pestana(self):
        """Sin el nombre del proyecto, en las tres hojas (pedido del usuario, 16/12/2026)."""
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@b.co", "clave"))
        for n, (hoja, clasificacion) in enumerate((("departamento", DEPARTAMENTO), ("descentralizada", DESCENTRALIZADA),
                                                   ("municipio", MUNICIPIO))):
            with self.subTest(hoja=hoja):
                p = proyecto(f"202500005010{n}", clasificacion, nombre="Nombre del proyecto")
                html = self.client.get(reverse(f"admin:regalias_proyecto{hoja}_change", args=(p.pk,))).content.decode()
                ruta = html.split('id="header-inner"', 1)[1].split("</h1>", 1)[0]
                pestana = html.split("<title>", 1)[1].split("</title>", 1)[0]
                self.assertRegex(ruta, rf">\s*{p.bpin}\s*</a")
                self.assertTrue(pestana.strip().startswith(f"{p.bpin} |"), pestana)
                self.assertNotIn("Nombre del proyecto", ruta + pestana)


class LosConteosPorEstado(TestCase):
    """Arriba de la lista solo van los conteos por estado: las tarjetas de proyectos, valor total y
    valor SGR se quitaron (28/11/2026)."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de("Regalías", "regalias")
        en_ejecucion = estado(EstadoProyectoRegalias.CONTRATADO_EN_EJECUCION)
        cls.a = proyecto("2025000060001", DEPARTAMENTO, nombre="Vía uno", estado=en_ejecucion)
        cls.b = proyecto("2025000060002", DEPARTAMENTO, nombre="Vía dos", estado=en_ejecucion)
        cls.c = proyecto("2025000060003", DEPARTAMENTO, nombre="Colegio")
        cls.cerrado = proyecto("2025000060004", DEPARTAMENTO, nombre="Vía cerrada",
                               estado=estado(EstadoProyectoRegalias.CERRADO))

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_cuenta_lo_que_queda_con_los_filtros(self):
        # Al entrar no cuentan los cerrados, como la lista
        respuesta = self.client.get(LISTA)
        self.assertEqual(respuesta.context["conteos"], [("SIN CONTRATAR", 1), ("CONTRATADO EN EJECUCIÓN", 2)])
        self.assertContains(respuesta, "<span>CONTRATADO EN EJECUCIÓN<b>2</b></span>")
        self.assertNotContains(respuesta, "Valor total")

    def test_con_una_busqueda_cuenta_solo_lo_encontrado(self):
        conteos = self.client.get(LISTA, {SEARCH_VAR: "vía"}).context["conteos"]
        self.assertEqual(conteos, [("CONTRATADO EN EJECUCIÓN", 2), ("CERRADO", 1)])

    def test_sin_estado_va_al_final(self):
        ProyectoRegalias.objects.filter(pk=self.c.pk).update(estado=None)
        conteos = self.client.get(LISTA).context["conteos"]
        self.assertEqual(conteos[-1], ("Sin estado", 1))


class HojaDeMunicipios(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de("Regalías", "regalias")
        cls.proyecto = proyecto("2025000070001", MUNICIPIO)
        cat = catalogos()
        cls.proyecto.municipios.add(cat["sincelejo"], cat["corozal"])

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_muestra_los_municipios(self):
        respuesta = self.client.get(MUNICIPIOS)
        # En el orden del catalogo de municipios, alfabetico
        self.assertEqual(respuesta.context["proyectos"][0].municipios_texto, "Corozal, Sincelejo")
        self.assertContains(respuesta, "Corozal, Sincelejo")

    def test_con_mas_de_tres_dice_cuantos_faltan(self):
        from siifweb.models import Municipio
        for nombre in ("Tolú", "Sampués", "Morroa"):
            self.proyecto.municipios.add(Municipio.objects.get_or_create(nombre=nombre)[0])
        texto = self.client.get(MUNICIPIOS).context["proyectos"][0].municipios_texto
        self.assertTrue(texto.endswith(" y 2 más"), texto)


class LaMatrizEnReportes(TestCase):
    """La descarga de la matriz paso de las listas de proyectos a Reportes (28/11/2026)."""
    REPORTES = reverse("admin:siifweb_proyecto_reportes")
    DESCARGA = reverse("admin:regalias_proyectodepartamento_descargar_matriz")

    def entrar_como(self, rol):
        self.client.force_login(usuario_de(rol, f"u_{rol}"))

    def test_las_listas_ya_no_tienen_el_boton(self):
        self.entrar_como("Regalías")
        self.assertNotContains(self.client.get(LISTA), "Descargar matriz")

    def test_el_rol_regalias_la_descarga_desde_reportes(self):
        self.entrar_como("Regalías")
        respuesta = self.client.get(self.REPORTES)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Matriz de seguimiento de regalías")
        self.assertNotContains(respuesta, "Tres hojas con fórmulas")   # sin hojas ni formato (2/12/2026)
        self.assertContains(respuesta, f'href="{self.DESCARGA}"')
        descarga = self.client.get(self.DESCARGA)
        self.assertEqual(descarga.status_code, 200)
        self.assertIn("attachment;", descarga["Content-Disposition"])

    def test_sin_ver_los_proyectos_de_regalias_no_hay_matriz(self):
        self.entrar_como("Seguimiento")
        self.assertNotContains(self.client.get(self.REPORTES), "Matriz de seguimiento de regalías")
        self.assertEqual(self.client.get(self.DESCARGA).status_code, 403)


class ElFormularioDelProyecto(TestCase):
    def test_la_entidad_y_la_entidad_ejecutora_van_en_lineas_distintas(self):
        """Lado a lado, la lista de una tapaba la otra (pedido del usuario, 6/12/2026)."""
        self.client.force_login(usuario_de("Regalías", "regalias"))
        via = proyecto("2025000050003", DEPARTAMENTO)
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_change", args=[via.pk]))
        lineas = [list(linea.fields) for conjunto in respuesta.context["adminform"]
                  for linea in conjunto]
        self.assertIn(["dependencia"], lineas)
        self.assertIn(["entidad_ejecutora"], lineas)


class FiltroDeIndicadores(TestCase):
    """Pedido del usuario (8/12/2026): un filtro de varios indicadores a la vez, como el de metas PDD, con solo los que
    tienen los proyectos de la hoja; y sin los de fecha de corte GESPROY y revisar ejecucion."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de("Regalías", "regalias")
        producto = ProductoCatalogo.objects.create(codigo="9999901", nombre="Producto de prueba")
        cls.via = IndicadorCatalogo.objects.create(codigo="999990100", producto=producto, nombre="Vía mejorada")
        cls.puente = IndicadorCatalogo.objects.create(codigo="999990200", producto=producto, nombre="Puente construido")
        cls.placa = IndicadorCatalogo.objects.create(codigo="999990300", producto=producto, nombre="Placa huella")
        IndicadorCatalogo.objects.create(codigo="999990400", producto=producto, nombre="En ningun proyecto")
        en_ejecucion = estado(EstadoProyectoRegalias.CONTRATADO_EN_EJECUCION)
        cls.a, cls.b, cls.c = (proyecto(f"202500005000{n}", DEPARTAMENTO, estado=en_ejecucion) for n in (1, 2, 3))
        cls.m = proyecto("2025000050009", MUNICIPIO, estado=en_ejecucion)
        for p, indicador in ((cls.a, cls.via), (cls.a, cls.puente), (cls.b, cls.puente), (cls.m, cls.placa)):
            p.indicadores_programados.create(indicador=indicador, acumula=True, formulado=True, meta_total=Decimal(1))

    def setUp(self):
        self.client.force_login(self.usuario)

    def filtro(self, respuesta):
        return next(f for f in respuesta.context["cl"].filter_specs if isinstance(f, IndicadorFilter))

    def test_ofrece_solo_los_indicadores_de_la_hoja(self):
        filtro = self.filtro(self.client.get(LISTA))
        self.assertEqual(filtro.lookup_choices, [(self.via.pk, "999990100 - Vía mejorada"),
                                                 (self.puente.pk, "999990200 - Puente construido")])
        self.assertEqual(self.filtro(self.client.get(MUNICIPIOS)).lookup_choices, [(self.placa.pk, "999990300 - Placa huella")])

    def test_varios_a_la_vez_y_sin_repetir_el_proyecto(self):
        filtro = self.filtro(self.client.get(LISTA))
        respuesta = self.client.get(LISTA, {filtro.lookup_kwarg: [self.via.pk, self.puente.pk]})
        self.assertEqual(sorted(p.bpin for p in respuesta.context["cl"].result_list), [self.a.bpin, self.b.bpin])
        respuesta = self.client.get(LISTA, {filtro.lookup_kwarg: [self.via.pk]})
        self.assertEqual([p.bpin for p in respuesta.context["cl"].result_list], [self.a.bpin])

    def test_sin_fecha_de_corte_ni_revisar_ejecucion(self):
        respuesta = self.client.get(LISTA)
        filtros = [f[0] if isinstance(f, tuple) else f
                   for f in respuesta.context["cl"].model_admin.get_list_filter(respuesta.wsgi_request)]
        self.assertNotIn("fecha_corte", filtros)
        self.assertNotIn("ejecucion_revisar", filtros)
        self.assertEqual(filtros[-2:], ["indicadores_programados__indicador", "indicadores_programados__metas_pdd"])

    def test_sin_ver_la_programacion_fisica_no_hay_filtros_de_indicadores_ni_metas(self):
        """Como la columna Indicadores y programacion: los nombres de los indicadores no se ven sin ese permiso."""
        consulta = get_user_model().objects.create_user("consulta", "consulta@sucre.gov.co", "clave", is_staff=True)
        consulta.user_permissions.add(Permission.objects.get(content_type__app_label="regalias",
                                                             codename="view_proyectodepartamento"))
        self.client.force_login(consulta)
        respuesta = self.client.get(LISTA)
        self.assertFalse([f for f in respuesta.context["cl"].filter_specs if isinstance(f, (IndicadorFilter, MetaPDDFilter))])
        self.assertNotContains(respuesta, "Puente construido")


class FiltroDeMetaPDD(TestCase):
    """Pedido del usuario (7/12/2026): un filtro de varias metas PDD a la vez, que ofrece solo las que el equipo
    eligio en algun indicador de los proyectos de la hoja."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de("Regalías", "regalias")
        cls.metas = list(MetaIndicador.objects.exclude(codigo=None).order_by("pk")[:3])
        producto = ProductoCatalogo.objects.create(codigo="9999901", nombre="Producto de prueba")
        via = IndicadorCatalogo.objects.create(codigo="999990100", producto=producto, nombre="Vía mejorada")
        puente = IndicadorCatalogo.objects.create(codigo="999990200", producto=producto, nombre="Puente construido")
        en_ejecucion = estado(EstadoProyectoRegalias.CONTRATADO_EN_EJECUCION)
        cls.a, cls.b, cls.c = (proyecto(f"202500005000{n}", DEPARTAMENTO, estado=en_ejecucion) for n in (1, 2, 3))
        cls.m = proyecto("2025000050009", MUNICIPIO, estado=en_ejecucion)
        for p, indicador, meta in ((cls.a, via, cls.metas[0]), (cls.a, puente, cls.metas[1]),
                                   (cls.b, via, cls.metas[1]), (cls.c, via, None), (cls.m, via, cls.metas[2])):
            programado = p.indicadores_programados.create(indicador=indicador, acumula=True, formulado=True,
                                                          meta_total=Decimal(1))
            programado.metas_pdd.set([meta] if meta else [])

    def setUp(self):
        self.client.force_login(self.usuario)

    def filtro(self, respuesta):
        return next(f for f in respuesta.context["cl"].filter_specs if isinstance(f, MetaPDDFilter))

    def test_ofrece_solo_las_metas_elegidas_en_la_hoja(self):
        filtro = self.filtro(self.client.get(LISTA))
        elegidas = sorted(self.metas[:2], key=lambda m: (m.codigo, m.pk))
        self.assertEqual([pk for pk, _etiqueta in filtro.lookup_choices], [m.pk for m in elegidas])
        self.assertTrue(all(etiqueta.startswith(f"{m.codigo} - ")
                            for m, (_pk, etiqueta) in zip(elegidas, filtro.lookup_choices)))
        self.assertEqual([pk for pk, _e in self.filtro(self.client.get(MUNICIPIOS)).lookup_choices], [self.metas[2].pk])

    def test_varias_a_la_vez_y_sin_repetir_el_proyecto(self):
        filtro = self.filtro(self.client.get(LISTA))
        respuesta = self.client.get(LISTA, {filtro.lookup_kwarg: [self.metas[0].pk, self.metas[1].pk]})
        self.assertEqual(sorted(p.bpin for p in respuesta.context["cl"].result_list), [self.a.bpin, self.b.bpin])
        respuesta = self.client.get(LISTA, {filtro.lookup_kwarg: [self.metas[0].pk]})
        self.assertEqual([p.bpin for p in respuesta.context["cl"].result_list], [self.a.bpin])
