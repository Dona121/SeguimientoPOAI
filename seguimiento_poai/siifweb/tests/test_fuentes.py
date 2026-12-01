"""El listado unico de fuentes (29/11/2026).

Una sola tabla (siifweb.Fuente) para las fuentes SIIFWEB, las de regalias y las de otro tipo. Cada
fuente es de un solo tipo y lleva solo lo de su tipo: las SIIFWEB, su codigo y su clasificacion
SIIFWEB (ICDE, ICLD, SGP...); las de regalias, su clasificacion de regalias; las otras, nada. En la
matriz de regalias, la de regalias suma en la columna de su clasificacion, la SIIFWEB en Valor otros
y la de otro tipo en Valor otras fuentes no SUIFP. Las de regalias se marcan "Incluida SUIFP"
(30/11/2026, informativo).
"""
import importlib

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from siifweb import programacion_financiera as pf
from siifweb.cargas import Catalogos
from siifweb.models import ClasificacionFuenteSiifweb, Fuente

T, C = Fuente.Tipo, Fuente.ClasificacionRegalias
datos_clasificacion = importlib.import_module("siifweb.migrations.0033_datos_clasificacion_fuentes")
datos_suifp = importlib.import_module("siifweb.migrations.0038_datos_incluida_suifp")


class UnSoloTipoConLoSuyo(TestCase):
    def guardar_y_fallar(self, **campos):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Fuente.objects.create(nombre="Una fuente", **campos)

    def test_la_base_no_acepta_mezclas(self):
        icde = ClasificacionFuenteSiifweb.objects.get(nombre="ICDE")
        self.guardar_y_fallar(tipo=T.SIIFWEB)                                        # SIIFWEB sin codigo
        self.guardar_y_fallar(tipo=T.SIIFWEB, codigo="99", clasificacion_regalias=C.SGR)
        self.guardar_y_fallar(tipo=T.REGALIAS)                                       # regalias sin clasificacion
        self.guardar_y_fallar(tipo=T.REGALIAS, codigo="98", clasificacion_regalias=C.SGR)
        self.guardar_y_fallar(tipo=T.REGALIAS, clasificacion_regalias=C.SGR, clasificacion_siifweb=icde)
        self.guardar_y_fallar(tipo=T.OTRA, clasificacion_regalias=C.OTROS)
        self.guardar_y_fallar(tipo=T.OTRA, clasificacion_siifweb=icde)

    def test_las_que_no_traen_codigo_no_se_repiten_por_nombre(self):
        Fuente.objects.create(nombre="Cooperación", tipo=T.OTRA)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Fuente.objects.create(nombre="Cooperación", tipo=T.REGALIAS, clasificacion_regalias=C.NO_SUIFP)

    def test_clean_dice_que_falta_y_limpia_lo_que_no_es_de_su_tipo(self):
        with self.assertRaises(ValidationError) as error:
            Fuente(nombre="X", tipo=T.SIIFWEB).clean()
        self.assertIn("codigo", error.exception.message_dict)
        with self.assertRaises(ValidationError) as error:
            Fuente(nombre="X", tipo=T.REGALIAS, codigo="7").clean()
        self.assertEqual(set(error.exception.message_dict), {"codigo", "clasificacion_regalias"})
        otra = Fuente(nombre="X", tipo=T.OTRA, clasificacion_regalias=C.SGR,
                      clasificacion_siifweb=ClasificacionFuenteSiifweb.objects.get(nombre="ICLD"))
        otra.clean()
        self.assertEqual((otra.clasificacion_regalias, otra.clasificacion_siifweb), ("", None))

    def test_etiqueta_y_columna_de_la_matriz(self):
        siifweb = Fuente(codigo="17", nombre="ICLD", tipo=T.SIIFWEB)
        regalias = Fuente(nombre="SGR - Asignaciones directas", tipo=T.REGALIAS, clasificacion_regalias=C.NACION)
        otra = Fuente(nombre="Cooperación", tipo=T.OTRA)
        self.assertEqual([f.etiqueta for f in (siifweb, regalias, otra)], ["17", "Nación", "Otra"])
        self.assertEqual([f.columna_regalias for f in (siifweb, regalias, otra)], [C.OTROS, C.NACION, C.NO_SUIFP])
        self.assertEqual([str(f) for f in (siifweb, regalias)], ["17 - ICLD", "SGR - Asignaciones directas"])


class IncluidaSuifp(TestCase):
    """Como en GESPROY (30/11/2026): solo en las de regalias, nunca en las de Otras fuentes no SUIFP, y
    sin cambiar la columna de la matriz."""

    def guardar_y_fallar(self, **campos):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Fuente.objects.create(nombre="Una fuente", incluida_suifp=True, **campos)

    def test_la_base_solo_la_acepta_en_las_de_regalias(self):
        self.guardar_y_fallar(tipo=T.SIIFWEB, codigo="97")
        self.guardar_y_fallar(tipo=T.OTRA)
        self.guardar_y_fallar(tipo=T.REGALIAS, clasificacion_regalias=C.NO_SUIFP)
        propios = Fuente.objects.create(nombre="Propios", tipo=T.REGALIAS, clasificacion_regalias=C.OTROS,
                                        incluida_suifp=True)
        self.assertTrue(propios.incluida_suifp)

    def test_clean_la_quita_fuera_de_regalias_y_avisa_en_no_suifp(self):
        otra = Fuente(nombre="X", tipo=T.OTRA, incluida_suifp=True)
        otra.clean()
        self.assertFalse(otra.incluida_suifp)
        with self.assertRaises(ValidationError) as error:
            Fuente(nombre="X", tipo=T.REGALIAS, clasificacion_regalias=C.NO_SUIFP, incluida_suifp=True).clean()
        self.assertEqual(error.exception.message_dict["incluida_suifp"],
                         ["Una fuente de Otras fuentes no SUIFP no puede estar incluida en SUIFP."])

    def test_no_cambia_la_columna_de_la_matriz(self):
        for clasificacion in (C.SGR, C.NACION, C.OTROS):
            fuente = Fuente(nombre="X", tipo=T.REGALIAS, clasificacion_regalias=clasificacion, incluida_suifp=True)
            self.assertEqual(fuente.columna_regalias, clasificacion)

    def test_la_migracion_marca_propios_incluidos_en_suifp(self):
        propios = Fuente.objects.create(nombre=datos_suifp.NOMBRE, tipo=T.REGALIAS, clasificacion_regalias=C.OTROS)
        otra = Fuente.objects.create(nombre="Propios NO incluidos en SUIFP", tipo=T.REGALIAS,
                                     clasificacion_regalias=C.NO_SUIFP)
        datos_suifp.marcar(django_apps, None)
        propios.refresh_from_db()
        otra.refresh_from_db()
        self.assertEqual((propios.incluida_suifp, otra.incluida_suifp), (True, False))
        datos_suifp.desmarcar(django_apps, None)
        propios.refresh_from_db()
        self.assertFalse(propios.incluida_suifp)


class LasClasificacionesDelEquipo(TestCase):
    def test_estan_las_siete_y_el_archivo_trae_72_fuentes(self):
        self.assertEqual(sorted(ClasificacionFuenteSiifweb.objects.values_list("nombre", flat=True)),
                         sorted(datos_clasificacion.CLASIFICACIONES))
        self.assertIn("CRÉDITO", datos_clasificacion.CLASIFICACIONES)
        codigos = [c for c, _ in datos_clasificacion.FUENTES]
        self.assertEqual((len(codigos), len(set(codigos))), (72, 72))
        self.assertLessEqual({k for _, k in datos_clasificacion.FUENTES}, set(datos_clasificacion.CLASIFICACIONES))

    def test_el_cargue_crea_las_fuentes_nuevas_como_siifweb_sin_clasificar(self):
        fuente = Catalogos().fuente("123", "Recurso nuevo")
        self.assertEqual((fuente.tipo, fuente.clasificacion_siifweb, fuente.clasificacion_regalias),
                         (T.SIIFWEB, None, ""))


class ElAdmin(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        cls.icld = ClasificacionFuenteSiifweb.objects.get(nombre="ICLD")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_agrega_una_de_regalias_sin_codigo(self):
        respuesta = self.client.post(reverse("admin:siifweb_fuente_add"), {
            "tipo": T.REGALIAS, "codigo": "", "nombre": "SGR - Asignaciones directas", "clasificacion_siifweb": "",
            "clasificacion_regalias": C.SGR})
        self.assertEqual(respuesta.status_code, 302)
        fuente = Fuente.objects.get(nombre="SGR - Asignaciones directas")
        self.assertEqual((fuente.codigo, fuente.tipo, fuente.clasificacion_regalias), (None, T.REGALIAS, C.SGR))

    def test_la_de_regalias_se_marca_incluida_suifp(self):
        formulario = self.client.get(reverse("admin:siifweb_fuente_add"))
        self.assertContains(formulario, 'name="incluida_suifp"')
        self.assertContains(formulario, "Incluida SUIFP")
        respuesta = self.client.post(reverse("admin:siifweb_fuente_add"), {
            "tipo": T.REGALIAS, "codigo": "", "nombre": "Propios incluidos en SUIFP", "clasificacion_siifweb": "",
            "clasificacion_regalias": C.OTROS, "incluida_suifp": "on"})
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(Fuente.objects.get(nombre="Propios incluidos en SUIFP").incluida_suifp)
        respuesta = self.client.post(reverse("admin:siifweb_fuente_add"), {
            "tipo": T.REGALIAS, "codigo": "", "nombre": "Propios NO incluidos", "clasificacion_siifweb": "",
            "clasificacion_regalias": C.NO_SUIFP, "incluida_suifp": "on"})
        self.assertContains(respuesta, "Una fuente de Otras fuentes no SUIFP no puede estar incluida en SUIFP.")
        listado = self.client.get(reverse("admin:siifweb_fuente_changelist"))
        self.assertIn("incluida", listado.context["cl"].list_display)

    def test_una_siifweb_sin_codigo_no_se_guarda(self):
        respuesta = self.client.post(reverse("admin:siifweb_fuente_add"), {
            "tipo": T.SIIFWEB, "codigo": "", "nombre": "Sin código", "clasificacion_siifweb": self.icld.pk,
            "clasificacion_regalias": ""})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Una fuente SIIFWEB lleva su código de SIIFWEB.")
        self.assertFalse(Fuente.objects.filter(nombre="Sin código").exists())

    def test_el_listado_dice_tipo_y_clasificacion_y_filtra(self):
        Fuente.objects.create(codigo="17", nombre="Ingresos corrientes", clasificacion_siifweb=self.icld)
        Fuente.objects.create(codigo="99", nombre="Sin clasificar")
        Fuente.objects.create(nombre="Asignaciones directas", tipo=T.REGALIAS, clasificacion_regalias=C.SGR)
        listado = self.client.get(reverse("admin:siifweb_fuente_changelist"))
        self.assertContains(listado, "Sin clasificar")
        self.assertIn("homologado", listado.context["cl"].list_display)
        solo = self.client.get(reverse("admin:siifweb_fuente_changelist"), {"tipo__exact": T.REGALIAS})
        self.assertEqual([f.nombre for f in solo.context["cl"].result_list], ["Asignaciones directas"])

    def test_la_clasificacion_cuenta_sus_fuentes(self):
        Fuente.objects.create(codigo="17", nombre="Ingresos corrientes", clasificacion_siifweb=self.icld)
        listado = self.client.get(reverse("admin:siifweb_clasificacionfuentesiifweb_changelist"))
        self.assertEqual({c.nombre: c.n for c in listado.context["cl"].result_list}["ICLD"], 1)

    def test_la_matriz_en_reportes_explica_como_se_agrupan_las_fuentes(self):
        respuesta = self.client.get(reverse("admin:siifweb_proyecto_reportes"))
        self.assertContains(respuesta, "Cómo se agrupan las fuentes: las de regalías suman en la columna")
        self.assertContains(respuesta, "las fuentes SIIFWEB, en Valor otros")


class LaHomologacionCUIPO(TestCase):
    def test_solo_ofrece_fuentes_siifweb(self):
        from django.forms import modelform_factory

        from cuipo.models import HomologacionFuente
        siifweb = Fuente.objects.create(codigo="17", nombre="ICLD")
        Fuente.objects.create(nombre="Asignaciones directas", tipo=T.REGALIAS, clasificacion_regalias=C.SGR)
        formulario = modelform_factory(HomologacionFuente, fields=["fuente_siifweb"])()
        self.assertEqual(list(formulario.fields["fuente_siifweb"].queryset), [siifweb])


class LaProgramacionDeSiifweb(TestCase):
    def test_el_buscador_ofrece_primero_las_siifweb_y_luego_las_demas(self):
        siifweb = Fuente.objects.create(codigo="17", nombre="ICLD")
        regalias = Fuente.objects.create(nombre="Asignaciones directas", tipo=T.REGALIAS, clasificacion_regalias=C.SGR)
        otra = Fuente.objects.create(nombre="Cooperación", tipo=T.OTRA)
        lista = pf.opciones("fuente")["lista"]
        self.assertEqual([x[0] for x in lista], [siifweb.pk, regalias.pk, otra.pk])
        self.assertEqual([x[1] for x in lista], ["17", "SGR", "Otra"])
