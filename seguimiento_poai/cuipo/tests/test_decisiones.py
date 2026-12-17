"""Reglas que el usuario definio despues de la revision del modulo (17/12/2026)."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from cuipo import distribucion, plano, validacion
from cuipo.derivacion import corte_de_trabajo
from cuipo.models import CorteEjecucionGastos, DistribucionBPIN, LineaCUIPO, ProductoCUIPO, ReglaTercero, TerceroCUIPO
from siifweb.models import CentroCosto

from .fabricas import corte_con, fila, formular, homologar, libro_ejecucion, listas_distribucion

BPIN = "202500000039332"


class Base(TestCase):
    def setUp(self):
        listas_distribucion()
        formular(BPIN, "2201048")
        homologar("3", "1.2.4.1.01")
        self.corte = self.cargar("1000")
        distribucion.precargar(self.corte)
        self.d = DistribucionBPIN.objects.get()
        self.usuario = User.objects.create_superuser("admin", "admin@example.com", "clave")
        self.client.force_login(self.usuario)

    def cargar(self, valor, fecha_fin=date(2026, 9, 30)):
        return corte_con([fila(101, "2.3.2.02.02.009", Decimal(valor), "3", "2", BPIN)], fecha_fin=fecha_fin)

    def validar(self, d=None):
        validacion.cambiar_estado(d or self.d, "validado", self.usuario)

    def accion_validar(self):
        return self.client.post(reverse("admin:cuipo_distribucionbpin_changelist"),
                                {"action": "validar_seleccionadas", "_selected_action": [self.d.pk]}, follow=True)


class OtroCorteDelMismoPeriodo(Base):
    def libro(self, valor):
        return libro_ejecucion([fila(100, "2", Decimal(valor)),
                                fila(101, "2.3.2.02.02.009", Decimal(valor), "3", "2", BPIN)])

    def subir(self, datos):
        return self.client.post(reverse("admin:cuipo_corteejecuciongastos_add"), {
            "vigencia": 2026, "fecha_inicio": "2026-01-01", "fecha_fin": "2026-09-30", "fecha_descarga": "2026-11-20",
            "activo": "on", "archivo": SimpleUploadedFile("ejecucion.xlsx", datos)}, follow=True)

    def test_se_carga_y_su_distribucion_empieza_de_cero(self):
        CorteEjecucionGastos.objects.update(fecha_descarga=date(2026, 11, 13))
        distribucion.cambiar_cualitativo(self.d, self.d.lineas.get().pk, "cpc", "85999")
        self.validar()
        self.assertContains(self.subir(self.libro("1200")), "Ya hay otro corte con estas fechas")
        nuevo = CorteEjecucionGastos.objects.exclude(pk=self.corte.pk).get()
        self.assertEqual(nuevo.estado, nuevo.Estado.PROCESADO, nuevo.mensaje)
        self.assertFalse(nuevo.distribuciones.exists())
        distribucion.precargar(nuevo)
        linea = LineaCUIPO.objects.get(distribucion__corte=nuevo)
        self.assertEqual((linea.distribucion.estado, linea.compromisos, linea.cpc.codigo),
                         ("borrador", Decimal("1200"), "0"))       # el CPC digitado en el otro no se copia
        self.d.refresh_from_db()
        self.assertEqual((self.d.estado, self.d.lineas.get().compromisos), ("validado", Decimal("1000")))
        self.assertEqual(corte_de_trabajo(), nuevo)

    def test_sin_distribuciones_en_el_otro_no_avisa(self):
        self.d.delete()
        self.assertNotContains(self.subir(self.libro("1200")), "Ya hay otro corte con estas fechas")
        self.assertEqual(CorteEjecucionGastos.objects.count(), 2)

    def test_el_mismo_archivo_no(self):
        datos = self.libro("1200")       # el libro lleva la hora en que se creo: se sube el mismo, no otro igual
        self.subir(datos)
        self.assertContains(self.subir(datos), "ya está cargado")
        repetido = CorteEjecucionGastos.objects.first()
        repetido.pk = None
        with self.assertRaises(IntegrityError), transaction.atomic():       # doble clic
            repetido.save(force_insert=True)

    def test_se_distinguen_por_la_fecha_de_cargue(self):
        nuevo = self.cargar("1200")
        CorteEjecucionGastos.objects.filter(pk=nuevo.pk).update(fecha_creacion="2026-11-20T15:30:00Z")
        nuevo.refresh_from_db()
        self.assertIn("(cargado el 20/11/2026 10:30)", str(nuevo))
        distribucion.precargar(nuevo)
        self.assertContains(self.client.get(reverse("admin:cuipo_distribucionbpin_changelist")), "20/11/2026 10:30")
        self.assertContains(self.client.get(reverse("admin:cuipo_distribuir", args=(nuevo.distribuciones.get().pk,))),
                            "cargado el 20/11/2026 10:30")

    def test_el_antecedente_es_el_de_la_ultima_descarga(self):
        """Dos cortes de junio enviados: septiembre toma el que se descargo despues, aunque se haya cargado antes."""
        ultima, primera = self.cargar("500", date(2026, 6, 30)), self.cargar("400", date(2026, 6, 30))
        for corte, descarga, cpc in ((ultima, date(2026, 8, 1), "85999"), (primera, date(2026, 7, 1), "0")):
            CorteEjecucionGastos.objects.filter(pk=corte.pk).update(fecha_descarga=descarga)
            distribucion.precargar(corte)
            d = corte.distribuciones.get()
            distribucion.cambiar_cualitativo(d, d.lineas.get().pk, "cpc", cpc)
            self.validar(d)
            validacion.cambiar_estado(d, "enviado", self.usuario)
        self.assertEqual(distribucion.antecedente(self.d)[0].corte, ultima)
        distribucion.precargar_de_nuevo(self.d)
        self.assertEqual(self.corte.distribuciones.get().lineas.get().cpc.codigo, "85999")


class EnviarVuelveAValidar(Base):
    def setUp(self):
        super().setUp()
        self.validar()
        ProductoCUIPO.objects.filter(codigo="2201048").update(activo=False)       # una version nueva de las listas

    def estado(self):
        self.d.refresh_from_db()
        return self.d.estado

    def test_con_errores_no_se_envia(self):
        with self.assertRaisesMessage(ValueError, "No se puede marcar como enviada: 1 errores"):
            validacion.cambiar_estado(self.d, "enviado", self.usuario)
        self.assertEqual(self.estado(), "validado")
        validacion.cambiar_estado(self.d, "borrador", self.usuario)        # a borrador si vuelve, para corregirla
        self.assertEqual(self.estado(), "borrador")

    def test_desde_la_pantalla_y_desde_el_formulario(self):
        respuesta = self.client.post(reverse("admin:cuipo_distribuir_estado", args=(self.d.pk,)), {"estado": "enviado"},
                                     follow=True)
        self.assertContains(respuesta, "No se puede marcar como enviada")
        self.assertEqual(self.estado(), "validado")
        respuesta = self.client.post(
            reverse("admin:cuipo_distribucionbpin_change", args=(self.d.pk,)),
            {"estado": "enviado", "initial-estado": "validado", "lineas-TOTAL_FORMS": 0, "lineas-INITIAL_FORMS": 0},
            follow=True)
        self.assertContains(respuesta, "No se puede marcar como enviada")
        self.assertEqual(self.estado(), "validado")

    def test_en_bloque_se_marcan_solo_las_que_no_tienen_errores(self):
        formular("202600000018441", "2201006")
        corte = corte_con([fila(101, "2.3.2.02.02.009", Decimal("10"), "3", "2", BPIN),
                           fila(101, "2.3.2.02.02.009", Decimal("20"), "3", "2", "202600000018441")],
                          fecha_fin=date(2026, 6, 30))
        ProductoCUIPO.objects.update(activo=True)
        distribucion.precargar(corte)
        for d in corte.distribuciones.all():
            self.validar(d)
        ProductoCUIPO.objects.filter(codigo="2201048").update(activo=False)
        respuesta = self.client.post(reverse("admin:cuipo_corte_plano", args=(corte.pk,)), {"marcar_enviadas": "1"},
                                     follow=True)
        self.assertContains(respuesta, "Marcadas como enviadas: 1. Sin marcar: 1.")
        self.assertContains(respuesta, f"{BPIN}: No se puede marcar como enviada")
        self.assertEqual(dict(corte.distribuciones.values_list("bpin", "estado")),
                         {BPIN: "validado", "202600000018441": "enviado"})


class TerceroDistintoDeLaRegla(Base):
    AVISO = "lleva el tercero 1 y según las reglas de tercero actuales es el 220170001"

    def setUp(self):
        super().setUp()
        self.linea = self.d.lineas.get()
        self.assertEqual(self.linea.tercero.codigo, "1")
        self.regla = ReglaTercero.objects.create(centro_costo=CentroCosto.objects.get(codigo="2"),
                                                 tercero=TerceroCUIPO.objects.get(codigo="220170001"))

    def avisos(self):
        return [a.mensaje for a in validacion.validar_distribucion(self.d).advertencias]

    def test_avisa_sin_bloquear(self):
        self.assertEqual(len(self.avisos()), 1)
        self.assertIn(self.AVISO, self.avisos()[0])
        self.assertContains(self.client.get(reverse("admin:cuipo_distribuir", args=(self.d.pk,))), self.AVISO)
        self.assertContains(self.client.get(reverse("admin:cuipo_corte_plano", args=(self.corte.pk,))), self.AVISO)
        self.assertTrue(plano.generar(self.corte))
        respuesta = self.accion_validar()
        self.assertContains(respuesta, "Validadas: 1.")
        self.assertContains(respuesta, "quedó validada con 1 aviso.")
        self.assertContains(respuesta, self.AVISO)

    def test_el_elegido_a_mano_no_se_revisa(self):
        distribucion.cambiar_cualitativo(self.d, self.linea.pk, "tercero", "1")
        self.assertEqual(self.avisos(), [])
        self.assertNotContains(self.client.get(reverse("admin:cuipo_corte_plano", args=(self.corte.pk,))),
                               "Para revisar")

    def test_al_borrar_la_regla_tambien(self):
        """La linea quedo con el tercero de una regla que ya no existe."""
        distribucion.precargar_de_nuevo(self.d)
        self.d = DistribucionBPIN.objects.get()
        self.assertEqual(self.avisos(), [])
        self.regla.delete()
        self.assertIn("lleva el tercero 220170001 y según las reglas de tercero actuales es el 1", self.avisos()[0])

    def actualizar(self, *distribuciones):
        return self.client.post(reverse("admin:cuipo_distribucionbpin_changelist"), {
            "action": "actualizar_tercero", "_selected_action": [d.pk for d in distribuciones]}, follow=True)

    def test_la_accion_lo_actualiza(self):
        distribucion.cambiar_cualitativo(self.d, self.linea.pk, "cpc", "85999")
        self.assertContains(self.actualizar(self.d), "Tercero actualizado en 1 líneas de 1 distribuciones.")
        self.linea.refresh_from_db()
        self.assertEqual((self.linea.tercero.codigo, self.linea.origen_tercero, self.linea.cpc.codigo),
                         ("220170001", "regla", "85999"))       # lo demas digitado sigue igual
        self.assertEqual(self.avisos(), [])
        self.assertContains(self.actualizar(self.d), "Tercero actualizado en 0 líneas")

    def test_la_accion_no_toca_lo_elegido_a_mano_ni_lo_validado(self):
        distribucion.cambiar_cualitativo(self.d, self.linea.pk, "tercero", "1")
        self.assertContains(self.actualizar(self.d), "Tercero actualizado en 0 líneas")
        LineaCUIPO.objects.update(origen_tercero="regla")
        self.validar()
        self.assertContains(self.actualizar(self.d), "Tercero actualizado en 0 líneas")
        with self.assertRaisesMessage(ValueError, "no está en borrador"):
            distribucion.actualizar_tercero(self.d)
        self.linea.refresh_from_db()
        self.assertEqual(self.linea.tercero.codigo, "1")

    def test_la_accion_pide_permiso_de_lineas(self):
        lector = User.objects.create_user("lector", "lector@example.com", "clave", is_staff=True)
        lector.user_permissions.set(Permission.objects.filter(codename__in=("view_distribucionbpin",
                                                                            "change_distribucionbpin")))
        self.client.force_login(lector)
        self.actualizar(self.d)
        self.linea.refresh_from_db()
        self.assertEqual(self.linea.tercero.codigo, "1")
