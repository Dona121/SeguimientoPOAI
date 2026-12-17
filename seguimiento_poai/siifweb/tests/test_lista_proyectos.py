"""La lista propia de los proyectos de SIIFWEB (28/11/2026), como la de regalias.

Es la de Unfold (busqueda, filtros, paginas, acciones) con una tabla que agrupa los datos de cada
proyecto y, arriba, cuantos van en cada paso. Ver siifweb.lista_propia.ListaDeProyectosSiifweb.
"""
from datetime import date
from decimal import Decimal

from django.contrib.admin.views.main import ORDER_VAR
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from siifweb.models import (Contrato, FormulacionProyecto, IndicadorCatalogo, IndicadorProyecto, MedidaTiempo,
                            MetaVigenciaIndicador, ProductoCatalogo, ProgramacionFisica, ProgramacionIndicador,
                            Proyecto, SeguimientoFisico, UnidadMedida)

from .fabricas import cadena, contrato_siifweb, proyecto

LISTA = reverse("admin:siifweb_proyecto_changelist")
# Al entrar, la lista solo trae los que tienen clasificacion: en las pruebas se piden todos
TODAS = {"clasif": "__todas__"}


class LaTabla(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        cls.via = proyecto("202500000000002", "Construcción de la vía", radicado=True,
                           fecha_radicacion=date(2025, 1, 10), registrado=True, fecha_registro=date(2025, 1, 20),
                           contratacion_directa=True, tiempo_ejecucion=Decimal("8.50"),
                           medida_tiempo=MedidaTiempo.objects.get_or_create(nombre="Meses")[0])
        cadena(cls.via, valor=Decimal("19692001937.00"))
        # El 10 inicia primero y el 11 termina de ultimo
        diez = contrato_siifweb(cls.via, valor=Decimal("5000000.00"), nro="10")
        once = contrato_siifweb(cls.via, valor=Decimal("9000000.00"), nro="11")
        Contrato.objects.filter(pk=diez.pk).update(fecha_inicio=date(2025, 3, 1), fecha_final=date(2025, 12, 31))
        Contrato.objects.filter(pk=once.pk).update(fecha_inicio=date(2025, 5, 1), fecha_final=date(2026, 6, 30))
        cls.vacio = proyecto("202500000000001", "Proyecto sin nada")
        # La programacion fisica va por indicador del catalogo PIIP (30/11/2026)
        cls.indicador = IndicadorCatalogo.objects.order_by("codigo").first()
        cls.indicador.unidad_medida = UnidadMedida.objects.get_or_create(nombre="Número")[0]
        cls.indicador.save()
        cls.programado = ProgramacionIndicador.objects.create(proyecto=cls.via, indicador=cls.indicador, acumula=True,
                                                              formulado=True, meta_total=Decimal("4.5"))
        for vigencia, valor in ((2026, "3.5"), (2025, "1")):
            ProgramacionFisica.objects.create(indicador_programado=cls.programado, vigencia=vigencia,
                                              valor=Decimal(valor))

    def setUp(self):
        self.client.force_login(self.usuario)

    def fila(self, respuesta, proy):
        return next(p for p in respuesta.context["proyectos"] if p.pk == proy.pk)

    def test_cada_proyecto_muestra_sus_datos_agrupados(self):
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, '<table class="lp result-list">')
        for texto in ("Construcción de la vía", "2 contratos", "Sin contratos", "<th>Contratos</th>",
                      "Inició primero</div>", "Contrato 10 - 01/03/2025", "Termina de último</div>",
                      "Contrato 11 - 30/06/2026",
                      "$ 19.692.001.937", '<dt title="Fecha de radicación">Radicación</dt>', "10/01/2025", "15/01/2025"):
            self.assertContains(respuesta, texto)
        # Solo contratos: sin el paso del tramite, el tiempo de ejecucion, la contratacion directa ni
        # el contrato de mayor valor (pedidos del usuario, 28/11/2026)
        for texto in ("Registrado", "Ejecución:", "Contratación directa"):
            self.assertNotContains(respuesta, texto)
        self.assertNotContains(respuesta, "Contratista de prueba")
        via = self.fila(respuesta, self.via)
        self.assertEqual((via.cdp_txt, via.rp_txt, via.obligado_txt), ("$ 19.692.001.937",) * 3)
        self.assertEqual(via.programado_txt, "")
        self.assertIsNone(self.fila(respuesta, self.vacio).primer_inicio)

    def test_las_fechas_van_en_una_columna(self):
        # En una sola: con la columna de la ficha PIIP, en dos no cabia sin desplazarse
        via = self.fila(self.client.get(LISTA, TODAS), self.via)
        self.assertEqual([[corto for corto, *_ in mitad] for mitad in via.fechas],
                         [["Radicación", "Registro", "Primer CDP", "Primer RP", "Primera obligación"]])

    def test_la_carpeta_abre_el_expediente(self):
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, reverse("admin:siifweb_proyecto_ficha_ejecucion", args=[self.via.pk]))

    def test_los_indicadores_con_lo_programado_por_vigencia(self):
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, "Indicadores y programación")
        self.assertContains(respuesta, f"{self.indicador.codigo} - {self.indicador.nombre}")
        self.assertContains(respuesta, "<div>2025 - 1 Número</div><div>2026 - 3,5 Número</div>")

    def test_un_indicador_sin_vigencias_sale_y_lo_dice(self):
        ProgramacionIndicador.objects.create(proyecto=self.vacio, indicador=self.indicador, acumula=True, formulado=True,
                                             meta_total=Decimal(1))
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, "<div>Sin vigencias programadas</div>", count=1)
        self.assertEqual(self.fila(respuesta, self.vacio).programacion[0][0], self.indicador.codigo)

    def test_el_seguimiento_fisico_y_el_ultimo_avance(self):
        for mes, avance in ((3, "1.5"), (5, "2.25")):
            s = SeguimientoFisico.objects.create(proyecto=self.via, vigencia=2026, mes=mes, vigencia_programada=2026)
            s.avances.create(indicador_programado=self.programado, avance_fisico=Decimal(avance))
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, "<th>Último avance reportado</th>")
        self.assertContains(respuesta, reverse("admin:siifweb_proyecto_seguimiento_fisico", args=[self.via.pk]))
        self.assertContains(respuesta, "Seguimiento físico: último reporte Mayo 2026")
        self.assertContains(respuesta, "Seguimiento físico: sin reportes")
        self.assertIn("2,25", str(self.fila(respuesta, self.via).ultimo_avance))
        self.assertNotIn("1,5", str(self.fila(respuesta, self.via).ultimo_avance))

    def test_programacion_y_ficha_piip_con_todos_sus_decimales(self):
        """Pedido del usuario (6/12/2026): sin redondear a tres decimales."""
        ProgramacionFisica.objects.filter(indicador_programado=self.programado, vigencia=2026).update(valor=Decimal("3.0495"))
        formulacion = FormulacionProyecto.objects.create(bpin=self.via.bpin, proyecto=self.via)
        producto = ProductoCatalogo.objects.create(codigo="9999901", nombre="Producto de prueba")
        indicador = IndicadorCatalogo.objects.create(codigo="999990100", producto=producto, nombre="Vía mejorada")
        del_proyecto = IndicadorProyecto.objects.create(formulacion=formulacion, indicador=indicador,
                                                       unidad_medida="Kilómetros")
        MetaVigenciaIndicador.objects.create(indicador_proyecto=del_proyecto, vigencia=2026, meta=Decimal("1.23456"))
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, "<div>2026 - 3,0495 Número</div>")
        self.assertContains(respuesta, "<div>2026 - 1,23456 Kilómetros</div>")

    def test_la_ficha_piip_con_la_meta_por_vigencia(self):
        formulacion = FormulacionProyecto.objects.create(bpin=self.via.bpin, proyecto=self.via)
        producto = ProductoCatalogo.objects.create(codigo="9999901", nombre="Producto de prueba")
        indicador = IndicadorCatalogo.objects.create(codigo="999990100", producto=producto, nombre="Vía mejorada")
        del_proyecto = IndicadorProyecto.objects.create(formulacion=formulacion, indicador=indicador,
                                                       unidad_medida="Kilómetros")
        for vigencia, meta in ((2026, "2.25"), (2025, "1.5")):
            MetaVigenciaIndicador.objects.create(indicador_proyecto=del_proyecto, vigencia=vigencia, meta=Decimal(meta))
        respuesta = self.client.get(LISTA, TODAS)
        self.assertContains(respuesta, "<th>Ficha PIIP</th>")
        self.assertContains(respuesta, 'title="999990100 - Vía mejorada"')
        self.assertContains(respuesta, "<div>2025 - 1,5 Kilómetros</div><div>2026 - 2,25 Kilómetros</div>")
        self.assertEqual(self.fila(respuesta, self.vacio).ficha_piip, [])

    def test_no_hay_conteos_arriba(self):
        respuesta = self.client.get(LISTA, TODAS)
        self.assertEqual(respuesta.context["conteos"], [])
        self.assertNotContains(respuesta, "lp-estados")

    def test_los_bpin_mas_nuevos_primero_y_se_ordena_desde_los_encabezados(self):
        respuesta = self.client.get(LISTA, TODAS)
        self.assertEqual([p.bpin for p in respuesta.context["proyectos"]], ["202500000000002", "202500000000001"])
        self.assertEqual(respuesta.context["orden"]["proyecto"]["sentido"], "desc")
        programado = respuesta.context["cl"].list_display.index("programado_fmt")
        self.assertIn(f"{ORDER_VAR}={programado}", respuesta.context["orden"]["valores"]["url"])
        obligado = respuesta.context["cl"].list_display.index("obligado")
        subiendo = self.client.get(LISTA, {**TODAS, ORDER_VAR: f"{obligado}"})
        self.assertEqual([p.bpin for p in subiendo.context["proyectos"]], ["202500000000001", "202500000000002"])

    def test_los_proyectos_sin_bpin_van_al_final(self):
        Proyecto.objects.create(nombre="Sin BPIN")
        bpines = [p.bpin for p in self.client.get(LISTA, TODAS).context["proyectos"]]
        self.assertIsNone(bpines[-1])

    def test_la_ventana_emergente_usa_la_tabla_de_unfold(self):
        respuesta = self.client.get(LISTA, {**TODAS, "_popup": "1"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, '<table class="lp result-list">')
        self.assertNotContains(respuesta, "lp-estados")


class LosRoles(TestCase):
    """Los roles del equipo ven la lista igual; la programacion fisica, solo quien la puede ver."""

    @classmethod
    def setUpTestData(cls):
        cls.via = proyecto("202500000000002", "Construcción de la vía")
        cadena(cls.via)

    def entrar_como(self, rol):
        persona = get_user_model().objects.create_user(f"u_{rol}", "x@b.co", "clave", is_staff=True)
        persona.groups.add(Group.objects.get(name=rol))
        self.client.force_login(persona)
        return persona

    def test_cada_rol_abre_la_lista(self):
        for rol in ("Consulta", "Seguimiento"):
            with self.subTest(rol=rol):
                persona = self.entrar_como(rol)
                respuesta = self.client.get(LISTA, TODAS)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, '<table class="lp result-list">')
                self.assertEqual("Indicadores y programación" in respuesta.content.decode(),
                                 persona.has_perm("siifweb.view_programacionfisica"))
