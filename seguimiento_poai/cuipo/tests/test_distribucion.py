"""Distribucion por BPIN y precarga (fase 3 del CUIPO)."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import Permission, User
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse, reverse_lazy

from cuipo import distribucion, ejecucion
from cuipo.models import (CPC, ConceptoCUIPO, CorteEjecucionGastos, DetalleSectorial, DistribucionBPIN,
                          HomologacionRubro, LineaCUIPO,
                          ProductoCUIPO, ReglaTercero, TerceroCUIPO, VersionListas, VigenciaGasto, periodo_de)
from siifweb.models import (CentroCosto, Rubro)

from .fabricas import corte_con, corte_t3, fila, formular, homologar, listas_distribucion


class PeriodoDelCorte(TestCase):
    def corte(self, inicio, fin, vigencia=2026):
        return CorteEjecucionGastos(vigencia=vigencia, fecha_inicio=inicio, fecha_fin=fin)

    def test_trimestres(self):
        self.assertEqual(periodo_de(self.corte(date(2026, 1, 1), date(2026, 9, 30))), "10909")
        self.assertEqual(periodo_de(self.corte(date(2026, 1, 1), date(2026, 12, 31))), "11212")
        self.assertEqual(periodo_de(self.corte(date(2026, 1, 1), date(2026, 3, 31))), "10303")

    def test_lo_que_no_es_un_trimestre_acumulado(self):
        self.assertIsNone(periodo_de(self.corte(date(2026, 1, 1), date(2026, 11, 11))))
        self.assertIsNone(periodo_de(self.corte(date(2026, 7, 1), date(2026, 9, 30))))
        self.assertIsNone(periodo_de(self.corte(date(2026, 1, 1), date(2026, 9, 29))))


class ProductosProgramados(TestCase):
    """Se distribuyen los productos con meta distinta de cero en la vigencia del corte, y la regla
    cuenta registros del corte, no fuentes."""

    def setUp(self):
        listas_distribucion()

    def precargar(self, *filas):
        corte = corte_con(list(filas), fecha_fin=date(2026, 9, 30))
        distribucion.precargar(corte)
        return DistribucionBPIN.objects.get(corte=corte, bpin="202500000049907")

    def test_el_producto_programado_en_otra_vigencia_no_entra(self):
        formular("202500000049907", "2201006", "2201048", metas={"2201006": {2026: 10},
                                                                  "2201048": {2026: 0, 2027: 5}})
        d = self.precargar(fila(101, "2.3.2.02.02.009", Decimal("100"), "3", "2", "202500000049907"))
        self.assertEqual(list(d.productos.values_list("codigo", flat=True)), ["2201006"])
        self.assertEqual((d.regla, d.observacion), (DistribucionBPIN.Regla.UN_PRODUCTO,
                                                     "Sin meta en 2026, no se distribuyen: 2201048."))
        self.assertEqual(d.lineas.get().producto.codigo, "2201006")

    def test_sin_productos_programados_en_la_vigencia(self):
        formular("202500000049907", "2201006", metas={"2201006": {2025: 3, 2027: 5}})
        d = self.precargar(fila(101, "2.3.2.02.02.009", Decimal("100"), "3", "2", "202500000049907"))
        self.assertEqual((d.regla, d.observacion), (DistribucionBPIN.Regla.SIN_PRODUCTOS,
                                                     "Ningún producto del PIIP tiene meta programada en 2026."))

    def test_columnas_filas_y_productos_programados(self):
        formular("202500000049907", "2201006", "2201048", metas={"2201006": {2026: 10},
                                                                  "2201048": {2026: 0, 2027: 5}})
        self.precargar(fila(101, "2.3.2.02.02.009", Decimal("100"), "3", "2", "202500000049907"),
                       fila(102, "2.3.2.01.01.001.02.08", Decimal("50"), "3", "2", "202500000049907"),
                       fila(103, "2.3.3.05.09.054", Decimal("0"), "3", "2", "202500000049907"))   # sin valores
        self.client.force_login(User.objects.create_superuser("admin", "a@a.co", "x"))
        url = reverse("admin:cuipo_distribucionbpin_changelist")
        respuesta = self.client.get(url, {"o": "4"})
        self.assertEqual(respuesta.status_code, 200)
        [d] = respuesta.context["cl"].result_list
        self.assertEqual((d.filas_n, d.programados_n), (2, 1))
        self.assertContains(respuesta, "Productos programados")
        for filtro, cuantas in (({"filas": "2"}, 1), ({"filas": "1"}, 0), ({"programados": "1"}, 1),
                                ({"programados": "2"}, 0), ({"filas": ["1", "2"]}, 1),
                                ({"programados": ["2", "3"]}, 0), ({"filas": ["1", "2"], "programados": ["1"]}, 1)):
            with self.subTest(filtro=filtro):
                self.assertEqual(self.client.get(url, filtro).context["cl"].result_count, cuantas)

    def test_una_fuente_en_varios_rubros_es_manual(self):
        formular("202500000049907", "2201006", "2201048")
        d = self.precargar(fila(101, "2.3.2.02.02.009", Decimal("100"), "3", "2", "202500000049907"),
                           fila(102, "2.3.2.01.01.001.02.08", Decimal("50"), "3", "2", "202500000049907"))
        self.assertEqual(d.regla, DistribucionBPIN.Regla.MANUAL)
        self.assertEqual(d.asociaciones.count(), 4)


class Precarga(TestCase):
    def setUp(self):
        listas_distribucion()
        formular("202500000039332", "2201006", "2201048")
        formular("2023002700021", "1906005", "1906030")
        formular("202500000029628", "4502034", "4502038")
        formular("202600000018441", "3301053")
        ReglaTercero.objects.create(centro_costo=CentroCosto.objects.get(codigo="10"),
                                    tercero=TerceroCUIPO.objects.get(codigo="220170001"))
        HomologacionRubro.objects.create(rubro=Rubro.objects.get(codigo="2.3.3.05.09.054"),
                                         concepto=ConceptoCUIPO.objects.get(codigo="2.3.3.05.09.099"))
        self.corte = corte_t3()
        self.mensaje = distribucion.precargar(self.corte)

    def dist(self, bpin):
        return DistribucionBPIN.objects.get(corte=self.corte, bpin=bpin)

    def test_resumen(self):
        self.assertEqual(self.mensaje, "Periodo 10909: 6 distribuciones nuevas y 2 líneas (1 un producto (100 %), "
                                       "1 varios productos y un registro (por digitar), 2 manuales, "
                                       "1 sin BPIN (producto 0), 1 sin productos programados)")
        self.assertEqual(set(DistribucionBPIN.objects.values_list("periodo", flat=True)), {"10909"})

    def test_202500000039332_queda_por_digitar_desde_el_piip(self):
        d = self.dist("202500000039332")
        self.assertEqual(d.regla, DistribucionBPIN.Regla.PIIP)
        self.assertEqual(sorted(d.productos.values_list("codigo", flat=True)), ["2201006", "2201048"])
        self.assertFalse(d.lineas.exists())
        self.assertEqual(d.asociaciones.count(), 2)
        self.assertFalse(distribucion.cuadre(d)[0]["cuadra"])

    def test_varios_productos_y_varias_fuentes_es_manual(self):
        for bpin in ("2023002700021", "202500000029628"):
            with self.subTest(bpin=bpin):
                d = self.dist(bpin)
                self.assertEqual(d.regla, DistribucionBPIN.Regla.MANUAL)
                self.assertFalse(d.lineas.exists())
        self.assertEqual(self.dist("202500000029628").asociaciones.count(), 6)    # 3 filas x 2 productos

    def test_202600000018441_un_producto_al_100(self):
        d = self.dist("202600000018441")
        self.assertEqual(d.regla, DistribucionBPIN.Regla.UN_PRODUCTO)
        [linea] = d.lineas.all()
        self.assertEqual((linea.producto.codigo, linea.vigencia_gasto.codigo, linea.compromisos, linea.obligaciones,
                          linea.pagos, linea.origen_valores),
                         ("3301053", "1", Decimal("40000000"), Decimal("40000000"), Decimal("40000000"), "siifweb"))
        self.assertEqual((linea.tercero.codigo, linea.origen_tercero), ("220170001", "regla"))
        self.assertEqual((linea.cpc.codigo, linea.detalle_sectorial.codigo, linea.politica_publica.codigo),
                         ("0", "0", "0"))
        self.assertTrue(all(f["cuadra"] for f in distribucion.cuadre(d)))

    def test_sin_bpin_va_al_producto_cero(self):
        d = self.dist("0")
        self.assertEqual(d.regla, DistribucionBPIN.Regla.SIN_BPIN)
        self.assertEqual(d.lineas.get().producto.codigo, "0")
        self.assertTrue(all(f["cuadra"] for f in distribucion.cuadre(d)))

    def test_sin_formulacion_no_se_distribuye(self):
        d = self.dist("202600000099999")
        self.assertEqual((d.regla, d.observacion), (DistribucionBPIN.Regla.SIN_PRODUCTOS,
                                                     "El BPIN no tiene productos en la formulación PIIP."))

    def test_precargar_otra_vez_no_toca_lo_que_existe(self):
        linea = self.dist("202600000018441").lineas.get()
        LineaCUIPO.objects.filter(pk=linea.pk).update(compromisos=1)
        mensaje = distribucion.precargar(self.corte)
        self.assertEqual(mensaje, "Periodo 10909: 0 distribuciones nuevas y 0 líneas (6 ya estaban)")
        self.assertEqual(LineaCUIPO.objects.get(pk=linea.pk).compromisos, 1)

    def test_volver_a_precargar_un_borrador(self):
        d = self.dist("202600000018441")
        d.lineas.update(compromisos=1)
        distribucion.precargar_de_nuevo(d)
        self.assertEqual(self.dist("202600000018441").lineas.get().compromisos, Decimal("40000000"))
        enviada = self.dist("0")
        enviada.estado = DistribucionBPIN.Estado.ENVIADO
        enviada.save()
        with self.assertRaisesMessage(ValueError, "solo se vuelve a precargar una distribución en borrador"):
            distribucion.precargar_de_nuevo(enviada)

    def test_el_corte_con_distribuciones_no_se_reprocesa_ni_se_borra(self):
        with self.assertRaises(ejecucion.CorteConDistribucion):
            ejecucion.procesar(self.corte)
        self.assertEqual(self.corte.filas_ejecucion.count(), 9)
        with self.assertRaises(ProtectedError):
            self.corte.delete()

    def test_una_fila_se_reparte_entre_vigencias_de_gasto(self):
        d = self.dist("202500000039332")
        f = d.filas().get()
        producto = ProductoCUIPO.objects.get(codigo="2201048")
        vigencias = {v.codigo: v for v in VigenciaGasto.objects.all()}
        LineaCUIPO.objects.create(distribucion=d, fila=f, producto=producto, vigencia_gasto=vigencias["1"],
                                  compromisos=Decimal("717349192"))
        LineaCUIPO.objects.create(distribucion=d, fila=f, producto=producto, vigencia_gasto=vigencias["4"],
                                  compromisos=Decimal("337409820"))
        self.assertEqual(distribucion.cuadre(d)[0]["diferencia"][0], Decimal("0"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            LineaCUIPO.objects.create(distribucion=d, fila=f, producto=producto, vigencia_gasto=vigencias["1"])

    def test_la_linea_debe_ser_de_una_fila_del_bpin(self):
        d = self.dist("202500000039332")
        otra = self.corte.filas_ejecucion.get(proyecto="202600000018441")
        linea = LineaCUIPO(distribucion=d, fila=otra, producto=ProductoCUIPO.objects.get(codigo="2201006"),
                           vigencia_gasto=VigenciaGasto.objects.get(codigo="1"))
        with self.assertRaises(ValidationError):
            linea.clean()

    def test_concepto_que_exige_cpc_queda_sin_cpc(self):
        ConceptoCUIPO.objects.filter(codigo="2.3.3.05.09.099").update(requiere_cpc=True)
        d = self.dist("202600000018441")
        distribucion.precargar_de_nuevo(d)
        linea = self.dist("202600000018441").lineas.get()
        self.assertIsNone(linea.cpc)
        self.assertEqual(linea.origen_cpc, "")


class PrecargaSinPeriodo(TestCase):
    def test_un_corte_que_no_cierra_trimestre_no_se_precarga(self):
        listas_distribucion()
        corte = corte_con([fila(101, "2.3.7.05.03", 10, "128", "1", "0")])
        corte.fecha_fin = date(2026, 9, 29)
        corte.save()
        with self.assertRaisesMessage(ValueError, "cierre de un trimestre"):
            distribucion.precargar(corte)
        self.assertFalse(DistribucionBPIN.objects.exists())


class Antecedente(TestCase):
    def test_los_cualitativos_salen_de_la_distribucion_enviada_del_trimestre_anterior(self):
        listas_distribucion()
        formular("202500000039332", "2201048")
        detalle = DetalleSectorial.objects.create(codigo="22.01.01", descripcion="PERSONAL-DOCENTES",
                                                  version=VersionListas.objects.get())
        t2 = corte_con([fila(101, "2.3.2.02.02.009", 100, "3", "2", "202500000039332")])
        t2.fecha_fin = date(2026, 6, 30)
        t2.save()
        distribucion.precargar(t2)
        anterior = DistribucionBPIN.objects.get(corte=t2)
        anterior.lineas.update(cpc=CPC.objects.get(codigo="85999"), detalle_sectorial=detalle)
        anterior.estado = DistribucionBPIN.Estado.ENVIADO
        anterior.save()
        t3 = corte_con([fila(101, "2.3.2.02.02.009", 300, "3", "2", "202500000039332")], fecha_fin=date(2026, 9, 30))
        distribucion.precargar(t3)
        linea = DistribucionBPIN.objects.get(corte=t3).lineas.get()
        self.assertEqual((linea.cpc.codigo, linea.origen_cpc), ("85999", "antecedente"))
        self.assertEqual((linea.detalle_sectorial.codigo, linea.origen_detalle_sectorial), ("22.01.01", "antecedente"))
        self.assertEqual(linea.compromisos, Decimal("300"))       # los valores no se copian


class AdminDeLaDistribucion(TestCase):
    def setUp(self):
        listas_distribucion()
        formular("202600000018441", "3301053")
        formular("202500000039332", "2201006", "2201048")
        homologar("108", "1.3.3.3.20")
        self.usuario = User.objects.create_superuser("admin", "admin@example.com", "clave")
        self.client.force_login(self.usuario)
        self.corte = corte_t3()

    def test_precargar_desde_los_cortes(self):
        respuesta = self.client.post(reverse("admin:cuipo_corteejecuciongastos_changelist"),
                                     {"action": "precargar_distribucion", "_selected_action": [self.corte.pk]},
                                     follow=True)
        self.assertContains(respuesta, "Periodo 10909")
        self.assertEqual(DistribucionBPIN.objects.count(), 6)
        cambio = reverse("admin:cuipo_corteejecuciongastos_change", args=(self.corte.pk,))
        self.assertNotContains(self.client.get(cambio), reverse("admin:cuipo_corteejecuciongastos_delete",
                                                                args=(self.corte.pk,)))

    def test_digitar_lineas_las_marca_manuales_y_no_valida_con_errores(self):
        distribucion.precargar(self.corte)
        d = DistribucionBPIN.objects.get(bpin="202500000039332")
        url = reverse("admin:cuipo_distribucionbpin_change", args=(d.pk,))
        self.assertContains(self.client.get(url), "Cuadre con SIIFWEB")
        f = d.filas().get()
        datos = {
            "estado": "validado",
            "lineas-TOTAL_FORMS": "2", "lineas-INITIAL_FORMS": "0", "lineas-MIN_NUM_FORMS": "0",
            "lineas-MAX_NUM_FORMS": "1000", "_save": "Guardar",
        }
        for i, (producto, valor) in enumerate((("2201048", "717349192"), ("2201006", "337409820"))):
            datos.update({f"lineas-{i}-fila": f.pk, f"lineas-{i}-producto": ProductoCUIPO.objects.get(codigo=producto).pk,
                          f"lineas-{i}-vigencia_gasto": VigenciaGasto.objects.get(codigo="1").pk,
                          f"lineas-{i}-compromisos": valor, f"lineas-{i}-obligaciones": "0", f"lineas-{i}-pagos": "0",
                          f"lineas-{i}-cpc": CPC.objects.get(codigo="0").pk})
        respuesta = self.client.post(url, datos, follow=True)
        self.assertContains(respuesta, "No se puede validar")       # faltan obligaciones, pagos y cualitativos
        d.refresh_from_db()
        self.assertEqual((d.estado, d.validado_por), ("borrador", None))
        self.assertEqual(set(d.lineas.values_list("origen_valores", "origen_cpc")), {("manual", "manual")})
        self.assertEqual(distribucion.cuadre(d)[0]["diferencia"][0], Decimal("0"))

    def test_la_lista_abre(self):
        distribucion.precargar(self.corte)
        respuesta = self.client.get(reverse("admin:cuipo_distribucionbpin_changelist"))
        self.assertContains(respuesta, "202600000018441")
        self.assertContains(respuesta, "Inversión sin proyecto")

    def test_la_lista_propia_agrupa_los_datos(self):
        """La lista propia (28/11/2026), como la de proyectos: estado y regla, corte, registros y
        cuadre; arriba, cuantas hay en cada estado. Sin la columna de productos (pedido del usuario)."""
        distribucion.precargar(self.corte)
        respuesta = self.client.get(reverse("admin:cuipo_distribucionbpin_changelist"))
        self.assertContains(respuesta, '<table class="lp result-list">')
        self.assertEqual(respuesta.context["conteos"], [("Borrador", DistribucionBPIN.objects.count())])
        for texto in ("Tercer trimestre", "Productos programados", "Cuadre con SIIFWEB", "Distribuir"):
            self.assertContains(respuesta, texto)
        distribuciones = respuesta.context["proyectos"]
        cero = next(d for d in distribuciones if d.bpin == "0")
        self.assertEqual(cero.regla_corta, "Sin BPIN")
        self.assertContains(respuesta, reverse("admin:cuipo_distribuir", args=(cero.pk,)))
        self.assertContains(respuesta, f'name="_selected_action" value="{cero.pk}"')
        self.assertNotContains(respuesta, "Productos y lo distribuido")
        self.assertEqual(cero.n_lineas, cero.lineas.count())


class CorteDesactivado(TestCase):
    """Un corte desactivado no se muestra en la lista de distribuciones (pedido del usuario, 17/12/2026)."""

    LISTA = reverse_lazy("admin:cuipo_distribucionbpin_changelist")
    CORTES = reverse_lazy("admin:cuipo_corteejecuciongastos_changelist")

    @classmethod
    def setUpTestData(cls):
        listas_distribucion()
        cls.usuario = User.objects.create_superuser("admin", "admin@example.com", "clave")
        detalle = [fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "0")]
        cls.junio = corte_con(detalle, fecha_fin=date(2026, 6, 30))
        cls.septiembre = corte_con([*detalle, fila(102, "2.3.2.02.02.008", Decimal("500"), "3", "2", "0")],
                                   fecha_fin=date(2026, 9, 30))
        for corte in (cls.junio, cls.septiembre):
            distribucion.precargar(corte)

    def setUp(self):
        self.client.force_login(self.usuario)

    def accion(self, nombre, *cortes):
        return self.client.post(self.CORTES, {"action": nombre, "_selected_action": [c.pk for c in cortes]}, follow=True)

    def en_la_lista(self, **filtros):
        return {d.corte_id for d in self.client.get(self.LISTA, filtros).context["proyectos"]}

    def test_desactivar_y_volver_a_activar(self):
        self.assertEqual(self.en_la_lista(), {self.junio.pk, self.septiembre.pk})      # activos al cargarlos
        self.assertContains(self.accion("desactivar_cortes", self.junio), "Cortes desactivados: 1.")
        self.assertEqual(self.en_la_lista(), {self.septiembre.pk})
        self.assertEqual(self.en_la_lista(corte__id__exact=self.junio.pk), set())
        self.assertNotContains(self.client.get(self.LISTA), str(self.junio))           # ni en el filtro por corte
        self.assertEqual(self.junio.distribuciones.count(), 1)                         # no se borra nada
        self.assertContains(self.accion("activar_cortes", self.junio), "Cortes activados: 1.")
        self.assertEqual(self.en_la_lista(), {self.junio.pk, self.septiembre.pk})

    def test_desde_el_formulario_del_corte(self):
        url = reverse("admin:cuipo_corteejecuciongastos_change", args=(self.junio.pk,))
        self.assertContains(self.client.get(url), "Mostrar en Distribuciones por BPIN")
        respuesta = self.client.post(url, {"vigencia": 2026, "fecha_inicio": "01/01/2026", "fecha_fin": "30/06/2026",
                                           "fecha_descarga": "01/07/2026"})            # sin la casilla
        self.assertEqual(respuesta.status_code, 302, respuesta.context and respuesta.context["errors"])
        self.junio.refresh_from_db()
        self.assertFalse(self.junio.activo)
        self.assertEqual(self.en_la_lista(), {self.septiembre.pk})

    def test_el_archivo_de_un_corte_con_distribuciones_no_se_reemplaza(self):
        url = reverse("admin:cuipo_corteejecuciongastos_change", args=(self.junio.pk,))
        respuesta = self.client.post(url, {"vigencia": 2026, "fecha_inicio": "01/01/2026", "fecha_fin": "30/06/2026",
                                           "fecha_descarga": "01/07/2026", "activo": "on",
                                           "archivo": ContentFile(b"otro", name="otro.xlsx")})
        self.assertContains(respuesta, "no se cambia su archivo")

    def test_sus_distribuciones_se_abren_por_su_enlace(self):
        self.accion("desactivar_cortes", self.junio)
        d = self.junio.distribuciones.get()
        for nombre in ("distribucionbpin_change", "distribuir"):
            self.assertEqual(self.client.get(reverse(f"admin:cuipo_{nombre}", args=(d.pk,))).status_code, 200, nombre)
        self.assertEqual(self.client.get(reverse("admin:cuipo_corte_plano", args=(self.junio.pk,))).status_code, 200)

    def test_con_todos_desactivados_la_lista_dice_por_que_esta_vacia(self):
        self.accion("desactivar_cortes", self.junio, self.septiembre)
        self.assertContains(self.client.get(self.LISTA), "Todos los cortes con distribuciones están desactivados")

    def test_quien_solo_consulta_no_los_desactiva(self):
        consulta = User.objects.create_user("consulta", "c@example.com", "clave", is_staff=True)
        consulta.user_permissions.add(Permission.objects.get(codename="view_corteejecuciongastos"))
        self.client.force_login(consulta)
        self.accion("desactivar_cortes", self.junio)
        self.junio.refresh_from_db()
        self.assertTrue(self.junio.activo)


class EnElMenu(TestCase):
    def test_distribuciones_van_en_seguimiento_con_sufijo_cuipo(self):
        from django.conf import settings
        from django.contrib.auth.models import Group
        seguimiento = next(g for g in settings.UNFOLD["SIDEBAR"]["navigation"] if g["title"] == "Seguimiento")
        [item] = [i for i in seguimiento["items"] if str(i["link"]) == reverse("admin:cuipo_distribucionbpin_changelist")]
        self.assertEqual(item["title"], "Distribuciones por BPIN CUIPO")
        cuipo = next(g for g in settings.UNFOLD["SIDEBAR"]["navigation"] if g["title"] == "CUIPO")
        self.assertNotIn(item["link"], [i["link"] for i in cuipo["items"]])
        for rol in ("Seguimiento", "Consulta"):            # sin permisos del CUIPO no lo ven
            usuario = User.objects.create_user(f"u_{rol}", "x@b.co", "clave", is_staff=True)
            usuario.groups.add(Group.objects.get(name=rol))
            self.assertFalse(item["permission"](type("Peticion", (), {"user": usuario})()))


class ProductosPIIPEnLasFilas(TestCase):
    """La lista de filas de ejecucion dice si el BPIN tiene productos en InfoGeneral."""

    def test_columna_y_filtro(self):
        listas_distribucion()
        formular("202500000039332", "2201006")
        corte = corte_con([fila(101, "2.3.2.02.02.009", 10, "3", "2", "202500000039332"),
                           fila(101, "2.3.2.02.02.009", 20, "1", "2", "202600000099999"),
                           fila(102, "2.3.7.05.03", 30, "128", "1", "0")])
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        url = reverse("admin:cuipo_filaejecuciongastos_changelist")

        def bpines(**filtro):
            r = self.client.get(url, {"corte__id__exact": corte.pk, **filtro})
            return sorted(f.proyecto for f in r.context["cl"].result_list)

        self.assertEqual(bpines(productos_piip="si"), ["202500000039332"])
        self.assertEqual(bpines(productos_piip="no"), ["202600000099999"])
        self.assertEqual(bpines(productos_piip="0"), ["0"])
        html = self.client.get(url, {"corte__id__exact": corte.pk}).content.decode()
        self.assertIn("Productos PIIP", html)
        self.assertIn("No aplica", html)
        self.assertIn("$20", html)                     # formato de moneda
        orden = self.client.get(url, {"corte__id__exact": corte.pk, "o": "9"})   # por RP
        self.assertEqual(orden.status_code, 200)

