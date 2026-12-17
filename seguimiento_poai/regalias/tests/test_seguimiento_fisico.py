"""La pantalla Seguimiento fisico de cada proyecto (ProyectoRegaliasAdmin.seguimiento_fisico, 1/12/2026).

Se abre con el icono de la lista o con el boton del formulario. Cada seguimiento lleva la vigencia y
el mes del reporte, la vigencia programada y el avance acumulado de los indicadores que tienen meta en ella
(en su unidad, frente a su meta), y las evidencias. Desde el 7/12/2026 el formulario muestra todos los
indicadores del listado del proyecto, con sus metas por vigencia. Un indicador tiene un solo avance por proyecto,
vigencia del reporte, mes y vigencia programada; las evidencias se pueden repetir. Solo quien lo reporto lo modifica, durante los dias del plazo de modificacion.
"""
import hashlib
from importlib import import_module
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.db.models import RestrictedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from regalias.models import AvanceIndicadorRegalias as Avance
from regalias.models import EvidenciaSeguimientoRegalias as Evidencia
from regalias.models import PlazoModificacion, ProgramacionFisicaRegalias, ProgramacionIndicadorRegalias
from regalias.models import SeguimientoFisicoRegalias as Seguimiento
from siifweb.models import IndicadorCatalogo, MetaIndicador, ProductoCatalogo, UnidadMedida

from .fabricas import DEPARTAMENTO, MUNICIPIO, proyecto, usuario_de

ROL = "Regalías"


def url(p, hoja="proyectodepartamento"):
    return reverse(f"admin:regalias_{hoja}_seguimiento_fisico", args=[p.pk])


def archivo(nombre="acta.pdf", contenido=b"acta de obra"):
    return SimpleUploadedFile(nombre, contenido, content_type="application/pdf")


def filas(prefijo, evidencias):
    datos = {f"{prefijo}-TOTAL_FORMS": len(evidencias) or 1, f"{prefijo}-INITIAL_FORMS": 0}
    for i, (descripcion, f) in enumerate(evidencias):
        datos[f"{prefijo}-{i}-descripcion"] = descripcion
        if f is not None:
            datos[f"{prefijo}-{i}-evidencia"] = f
    return datos


def indicador(codigo, nombre, unidad="Kilómetros"):
    producto = ProductoCatalogo.objects.get_or_create(codigo=codigo[:7], defaults={"nombre": f"Producto {codigo[:7]}"})[0]
    return IndicadorCatalogo.objects.create(codigo=codigo, nombre=nombre, producto=producto,
                                            unidad_medida=UnidadMedida.objects.get_or_create(nombre=unidad)[0])


def programar(p, vigencia, ind, meta, acumula=True):
    """Programa el indicador en la vigencia (desde el 4/12/2026, por su indicador programado). La meta total
    queda cuadrada con las vigencias: la suma si acumula, el maximo si no."""
    programado, _ = ProgramacionIndicadorRegalias.objects.get_or_create(
        proyecto=p, indicador=ind, defaults={"acumula": acumula, "formulado": True, "meta_total": Decimal(meta)})
    ProgramacionFisicaRegalias.objects.update_or_create(indicador_programado=programado, vigencia=vigencia,
                                                        defaults={"valor": Decimal(meta)})
    cuadres = programado.cuadres(programado.acumula, programado.vigencias.values_list("valor", flat=True))
    programado.meta_total = cuadres.get("suma", cuadres.get("maximo"))
    programado.save()


def agregar(vigencia=2026, mes=10, avances=None, evidencias=(), programada=2026):
    """avances: {indicador: texto}."""
    datos = {"accion": "agregar", "nuevo-vigencia": vigencia, "nuevo-mes": mes, "nuevo-vigencia_programada": programada,
             **filas("nuevo-ev", evidencias)}
    for ind, avance in (avances if avances is not None else {}).items():
        datos[f"nuevo-avance_{ind.pk}"] = avance
    return datos


def cargar(s, *evidencias):
    return {"accion": "evidencias", "id": s.pk, **filas(f"ev{s.pk}", evidencias)}


def programado_de(p, ind):
    return ProgramacionIndicadorRegalias.objects.get(proyecto=p, indicador=ind)


def seguimiento(p, vigencia=2026, mes=9, avances=None, usuario=None, programada=None):
    """Sin vigencia programada, la del reporte. avances: {indicador del catalogo: texto}; cada avance va contra
    el indicador programado del proyecto (7/12/2026)."""
    s = Seguimiento.objects.create(proyecto=p, vigencia=vigencia, mes=mes, vigencia_programada=programada or vigencia,
                                   usuario=usuario)
    for ind, avance in (avances or {}).items():
        Avance.objects.create(seguimiento=s, indicador_programado=programado_de(p, ind), avance_fisico=Decimal(avance))
    return s


def evidencia(s, nombre, contenido):
    e = Evidencia(seguimiento=s, descripcion="Registro fotográfico", nombre_archivo=nombre,
                  hash=hashlib.sha256(contenido).hexdigest())
    e.evidencia.save(nombre, ContentFile(contenido), save=False)
    e.save()
    return e


class ConElRol(TestCase):
    """Un proyecto con dos indicadores en 2026 y uno en 2025, y otro proyecto con el mismo de 2026."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de(ROL, "regalias")
        cls.proyecto = proyecto("2025000050001", DEPARTAMENTO)
        cls.otro = proyecto("2025000050002", DEPARTAMENTO)
        cls.via = indicador("2402114", "Vía urbana mejorada")
        cls.puente = indicador("2402041", "Puente construido", "Número")
        programar(cls.proyecto, 2026, cls.via, "20")
        programar(cls.proyecto, 2026, cls.puente, "2")
        programar(cls.proyecto, 2025, cls.via, "8")
        programar(cls.otro, 2026, cls.via, "10")

    def setUp(self):
        self.client.force_login(self.usuario)

    def post(self, datos, p=None, **kwargs):
        return self.client.post(url(p or self.proyecto), datos, **kwargs)

    def avances_2026(self, via="12.5", puente="1"):
        return {self.via: via, self.puente: puente}


class ElAvanceVaContraElIndicadorProgramado(ConElRol):
    """Decision del usuario (7/12/2026): el avance cuelga del seguimiento (el proyecto y el periodo) y del
    indicador programado del proyecto (en que indicador del listado se reporta). La programacion por vigencia
    sigue aparte."""

    def test_el_avance_queda_contra_el_indicador_programado_del_proyecto(self):
        self.post(agregar(avances=self.avances_2026()))
        avance = Avance.objects.get(indicador_programado__indicador=self.via)
        self.assertEqual(avance.indicador_programado, programado_de(self.proyecto, self.via))
        self.assertEqual(avance.indicador, self.via)

    def test_la_base_no_deja_quitar_del_listado_un_indicador_con_avances(self):
        seguimiento(self.proyecto, 2026, 10, {self.puente: "1"})
        with self.assertRaises(RestrictedError), transaction.atomic():
            programado_de(self.proyecto, self.puente).delete()
        self.assertTrue(programado_de(self.proyecto, self.puente).vigencias.exists())

    def test_si_el_indicador_se_quita_mientras_se_guarda_no_hay_error_500(self):
        """Revision de codigo (7/12/2026): las metas se leen al llegar el formulario; si la pestana Fisica quita el
        indicador antes de que el guardado bloquee el proyecto, el avance iria contra una fila borrada. Se revisa
        ya bloqueado y se avisa."""
        def quitar_el_puente(proyecto):
            programado_de(proyecto, self.puente).delete()
        with mock.patch("siifweb.seguimiento_fisico.bloquear", side_effect=quitar_el_puente):
            respuesta = self.post(agregar(avances=self.avances_2026()))
        self.assertContains(respuesta, "Este indicador se quitó del listado del proyecto mientras escribía")
        self.assertFalse(Seguimiento.objects.exists())

    def test_al_borrar_el_proyecto_se_van_sus_avances(self):
        seguimiento(self.proyecto, 2026, 10, self.avances_2026())
        seguimiento(self.otro, 2026, 10, {self.via: "3"})
        self.proyecto.delete()
        self.assertEqual(list(Avance.objects.values_list("seguimiento__proyecto", flat=True)), [self.otro.pk])


class LaMigracionDeLaVigenciaProgramada(TestCase):
    """0024: la de los seguimientos que ya habia (en produccion no habia ninguno)."""

    def test_elige_la_del_reporte_o_la_anterior_mas_reciente(self):
        elegir = import_module("regalias.migrations.0024_datos_seguimiento_vigencia_programada").elegir
        self.assertEqual(elegir(2026, {2025, 2026}), 2026)
        self.assertEqual(elegir(2026, {2024, 2025, 2027}), 2025)
        self.assertEqual(elegir(2026, {2027, 2028}), 2028)
        self.assertEqual(elegir(2026, set()), 2026)


class Agregar(ConElRol):
    def test_agrega_el_seguimiento_con_los_avances_y_las_evidencias(self):
        respuesta = self.post(agregar(avances=self.avances_2026(),
                                      evidencias=[("Acta de avance", archivo("Acta de avance.pdf", b"acta")),
                                                  ("Fotos", archivo("fotos.zip", b"fotos"))]), follow=True)
        self.assertContains(respuesta, "Seguimiento de Octubre 2026 (programada 2026) agregado con 2 evidencias.")
        s = Seguimiento.objects.get(proyecto=self.proyecto)
        self.assertEqual((s.vigencia, s.mes, s.vigencia_programada, s.usuario), (2026, 10, 2026, self.usuario))
        self.assertEqual({a.indicador: a.avance_fisico for a in s.avances.all()},
                         {self.via: Decimal("12.5"), self.puente: Decimal(1)})
        evidencias = list(s.evidencias.order_by("pk"))
        self.assertEqual([e.nombre_archivo for e in evidencias], ["Acta de avance.pdf", "fotos.zip"])
        self.assertEqual(evidencias[0].hash, hashlib.sha256(b"acta").hexdigest())
        self.assertEqual(evidencias[0].usuario, self.usuario)
        # En la carpeta del proyecto y del mes, con el nombre limpio
        self.assertEqual(evidencias[0].evidencia.name, "regalias/evidencias/2025000050001/2026-10/Acta_de_avance.pdf")
        with evidencias[0].evidencia.open("rb") as f:
            self.assertEqual(f.read(), b"acta")

    def test_tambien_sin_evidencias(self):
        self.post(agregar(avances=self.avances_2026(), evidencias=[("", None)]))
        self.assertEqual(Seguimiento.objects.get(proyecto=self.proyecto).evidencias.count(), 0)

    def test_la_vigencia_programada_es_una_de_la_programacion(self):
        """Solo las vigencias de la programacion fisica. Todos los indicadores del listado, cada uno con la meta
        de cada vigencia en que esta programado (pedido del usuario, 7/12/2026)."""
        programar(self.proyecto, 2023, self.puente, "1")
        respuesta = self.client.get(url(self.proyecto))
        nuevo = respuesta.context["nuevo"]
        self.assertEqual([v for v, _ in nuevo.fields["vigencia_programada"].choices], ["", 2026, 2025, 2023])
        self.assertEqual([(f["indicador"].codigo, f["metas"]) for f in nuevo.indicadores()],
                         [("2402041", "Meta 2023: 1 Número - Meta 2026: 2 Número"),
                          ("2402114", "Meta 2025: 8 Kilómetros - Meta 2026: 20 Kilómetros")])
        self.assertNotContains(respuesta, "Elija la vigencia programada")   # sin la nota (2/12/2026)
        self.assertNotContains(respuesta, "bloque-vigencia")                # sin bloques ocultos
        self.assertContains(respuesta, "Meta 2025: 8 Kilómetros - Meta 2026: 20 Kilómetros")
        self.assertEqual(self.post(agregar(2026, 10, avances={self.via: "1"}, programada=2024)).status_code, 200)
        self.assertFalse(Seguimiento.objects.exists())

    def test_se_reporta_avance_en_una_vigencia_programada_en_cero(self):
        """En PIIP hay un proyecto con 0 programado en una vigencia y ejecucion reportada en ella (usuario,
        5/12/2026): la vigencia en cero se ofrece y el avance se guarda, sin porcentaje."""
        ProgramacionIndicadorRegalias.objects.get(proyecto=self.proyecto, indicador=self.puente).vigencias.create(
            vigencia=2025, valor=0)
        self.assertContains(self.client.get(url(self.proyecto)), "Meta 2025: 0 Número")
        self.post(agregar(2026, 2, avances={self.puente: "1"}, programada=2025))
        s = Seguimiento.objects.get(proyecto=self.proyecto)
        self.assertEqual([(a.indicador, a.avance_fisico) for a in s.avances.all()], [(self.puente, Decimal(1))])
        self.assertContains(self.client.get(url(self.proyecto)), "2402041: 1 de 0 Número")

    def test_reporta_sobre_lo_programado_en_otra_vigencia(self):
        """El avance va frente a la meta de la vigencia programada, aunque el reporte sea de otra."""
        self.post(agregar(2026, 3, avances={self.via: "7"}, programada=2025))
        s = Seguimiento.objects.get(proyecto=self.proyecto)
        self.assertEqual((s.vigencia, s.mes, s.vigencia_programada), (2026, 3, 2025))
        self.assertEqual([(a.indicador, a.avance_fisico) for a in s.avances.all()], [(self.via, Decimal(7))])
        respuesta = self.client.get(url(self.proyecto))
        self.assertContains(respuesta, "2402114: 7 de 8 Kilómetros (87,5 %)")
        self.assertContains(respuesta, "Programada 2025")

    def test_un_indicador_sin_meta_en_la_vigencia_programada_no_recibe_avance(self):
        """El puente esta programado en 2026 y no en 2025: sobre lo programado en 2025 no se le reporta. El
        mensaje va en negro y en negrilla y la casilla con borde negro (pedido del usuario, 7/12/2026)."""
        respuesta = self.post(agregar(2026, 10, avances={self.via: "7", self.puente: "1"}, programada=2025))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, '<div class="aviso-meta">No tiene meta en 2025: elija otra vigencia programada '
                                       'o prográmelo en la pestaña Física.</div>', html=True)
        self.assertContains(respuesta, 'class="campo sin-meta"')
        self.assertNotContains(respuesta, '<div class="error">No tiene meta')   # no en rojo
        self.assertFalse(Seguimiento.objects.exists())
        # Sin el puente, se guarda el de la via
        self.assertEqual(self.post(agregar(2026, 10, avances={self.via: "7", self.puente: ""}, programada=2025))
                         .status_code, 302)
        self.assertEqual([a.indicador for a in Avance.objects.all()], [self.via])

    def test_un_indicador_sin_vigencias_se_ve_y_no_recibe_avance(self):
        """En el listado del proyecto pero por programar: sale con "Sin vigencias programadas"."""
        andenes = indicador("2402120", "Andén construido", "Metros cuadrados")
        ProgramacionIndicadorRegalias.objects.create(proyecto=self.proyecto, indicador=andenes, acumula=True,
                                                     formulado=True, meta_total=Decimal(5))
        respuesta = self.client.get(url(self.proyecto))
        self.assertIn(("2402120", "Sin vigencias programadas"),
                      [(f["indicador"].codigo, f["metas"]) for f in respuesta.context["nuevo"].indicadores()])
        respuesta = self.post(agregar(avances={self.via: "7", andenes: "3"}))
        self.assertContains(respuesta, "No tiene meta en 2026: elija otra vigencia programada")
        self.assertFalse(Seguimiento.objects.exists())

    def test_no_todos_los_indicadores_se_reportan_cada_mes(self):
        self.post(agregar(avances={self.via: "12.5", self.puente: ""}))
        s = Seguimiento.objects.get(proyecto=self.proyecto)
        self.assertEqual([(a.indicador, a.avance_fisico) for a in s.avances.all()], [(self.via, Decimal("12.5"))])

    def test_pero_va_al_menos_uno(self):
        respuesta = self.post(agregar(avances={self.via: "", self.puente: ""}))
        self.assertContains(respuesta, "Escriba el avance de al menos un indicador.")
        self.assertFalse(Seguimiento.objects.exists())

    def test_el_avance_no_es_negativo_y_puede_pasar_la_meta(self):
        self.assertEqual(self.post(agregar(avances=self.avances_2026(via="-1"))).status_code, 200)
        self.assertFalse(Seguimiento.objects.exists())
        self.post(agregar(avances=self.avances_2026(via="21.5")))
        self.assertEqual(Avance.objects.get(indicador_programado__indicador=self.via).avance_fisico, Decimal("21.5"))

    def test_las_vigencias_van_hasta_la_del_año_en_curso(self):
        programar(self.proyecto, 2030, self.via, "5")
        año = timezone.localdate().year
        respuesta = self.client.get(url(self.proyecto))
        self.assertEqual([v for v, _ in respuesta.context["nuevo"].fields["vigencia"].choices],
                         ["", *range(año, 2009, -1)])     # desde 2010 (2/12/2026)
        self.assertEqual(self.post(agregar(año + 1, 1, avances={self.via: "1"}, programada=2030)).status_code, 200)
        self.assertFalse(Seguimiento.objects.exists())

    def test_sin_programacion_fisica_no_se_agrega(self):
        sin = proyecto("2025000050009", DEPARTAMENTO)
        respuesta = self.client.get(url(sin))
        self.assertIsNone(respuesta.context["nuevo"])
        self.assertNotContains(respuesta, "Agregar seguimiento")
        self.assertContains(respuesta, "Sin programación física: programe")

    def test_un_indicador_tiene_un_solo_avance_en_el_mes_y_la_vigencia_programada(self):
        seguimiento(self.proyecto, 2026, 10, {self.via: "5"})
        respuesta = self.post(agregar(2026, 10, avances=self.avances_2026(), evidencias=[("Acta", archivo())]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Ya tiene avance en Octubre 2026 sobre lo programado en 2026.")
        self.assertEqual(Seguimiento.objects.filter(proyecto=self.proyecto).count(), 1)
        self.assertFalse(Evidencia.objects.exists())

    def test_dos_guardados_a_la_vez_no_dejan_dos_avances(self):
        """Otro guardado del mismo mes termina mientras este espera el bloqueo del proyecto: al guardar se
        revisa otra vez y no queda repetido (revision de codigo, 5/12/2026)."""
        def mientras_tanto(_proyecto):
            seguimiento(self.proyecto, 2026, 10, {self.via: "5"})
        with mock.patch("siifweb.seguimiento_fisico.bloquear", side_effect=mientras_tanto):
            respuesta = self.post(agregar(2026, 10, avances=self.avances_2026()))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Ya tiene avance en Octubre 2026 sobre lo programado en 2026.")
        self.assertEqual(Avance.objects.filter(seguimiento__proyecto=self.proyecto,
                                               indicador_programado__indicador=self.via).count(), 1)
        self.assertEqual(Seguimiento.objects.filter(proyecto=self.proyecto).count(), 1)

    def test_no_se_reporta_un_mes_que_no_ha_llegado(self):
        """En el año en curso, hasta el mes en curso (revision de codigo, 5/12/2026)."""
        from datetime import date
        with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 6, 15)):
            respuesta = self.post(agregar(2026, 7, avances=self.avances_2026()))
            self.assertContains(respuesta, "En 2026 el reporte va hasta Junio.")
            self.assertFalse(Seguimiento.objects.exists())
            self.assertEqual(self.post(agregar(2026, 6, avances=self.avances_2026())).status_code, 302)

    def test_un_avance_que_no_es_numero_no_se_guarda(self):
        """Desde el 7/12/2026 no hay casillas ocultas: todas cuentan."""
        respuesta = self.post(agregar(avances={self.via: "abc", self.puente: "1"}))
        self.assertContains(respuesta, '<div class="error">')
        self.assertFalse(Seguimiento.objects.exists())

    def test_el_mismo_indicador_en_el_mismo_mes_sobre_otra_vigencia_programada_si(self):
        """Decision del usuario, 1/12/2026: lo programado en 2025 y en 2026 se reporta por separado."""
        seguimiento(self.proyecto, 2026, 10, {self.via: "5"}, programada=2025)
        respuesta = self.post(agregar(2026, 10, avances=self.avances_2026()), follow=True)
        self.assertContains(respuesta, "Seguimiento de Octubre 2026 (programada 2026) agregado.")
        self.assertEqual(sorted(Avance.objects.filter(indicador_programado__indicador=self.via).values_list(
            "seguimiento__vigencia_programada", "avance_fisico")), [(2025, Decimal(5)), (2026, Decimal("12.5"))])

    def test_en_el_mismo_mes_y_vigencia_programada_otros_indicadores_si(self):
        seguimiento(self.proyecto, 2026, 10, {self.via: "5"})
        self.post(agregar(2026, 10, avances={self.puente: "1"}))
        self.assertEqual(Seguimiento.objects.filter(proyecto=self.proyecto, vigencia=2026, mes=10).count(), 2)

    def test_el_mismo_indicador_en_el_mismo_mes_de_otra_vigencia_del_reporte_si(self):
        seguimiento(self.proyecto, 2025, 10, {self.via: "5"}, programada=2025)
        self.post(agregar(2026, 10, avances={self.via: "6"}, programada=2025))
        self.assertEqual(Seguimiento.objects.filter(proyecto=self.proyecto).count(), 2)

    def test_el_mismo_mes_en_otro_proyecto_si(self):
        seguimiento(self.otro, 2026, 10, {self.via: "1"})
        self.post(agregar(2026, 10, avances=self.avances_2026()))
        self.assertTrue(Seguimiento.objects.filter(proyecto=self.proyecto, vigencia=2026, mes=10).exists())

    def test_otro_mes_de_la_misma_vigencia_si(self):
        seguimiento(self.proyecto, 2026, 9)
        self.post(agregar(2026, 10, avances=self.avances_2026()))
        self.assertEqual(Seguimiento.objects.filter(proyecto=self.proyecto).count(), 2)

    def test_la_base_no_repite_un_indicador_en_el_seguimiento(self):
        s = seguimiento(self.proyecto, 2026, 10, {self.via: "1"})
        with self.assertRaises(IntegrityError), transaction.atomic():
            Avance.objects.create(seguimiento=s, indicador_programado=programado_de(self.proyecto, self.via),
                                  avance_fisico=Decimal(2))

    def test_la_evidencia_pide_descripcion_y_archivo(self):
        respuesta = self.post(agregar(avances=self.avances_2026(), evidencias=[("", archivo()), ("Sin archivo", None)]))
        self.assertEqual(respuesta.status_code, 200)
        errores = [f.errors for f in respuesta.context["nuevas"].forms]
        self.assertIn("descripcion", errores[0])
        self.assertIn("evidencia", errores[1])
        self.assertFalse(Seguimiento.objects.exists())


class EvidenciasRepetidas(ConElRol):
    """Se pueden repetir, por nombre o por contenido (decision del usuario, 1/12/2026)."""

    def setUp(self):
        super().setUp()
        self.septiembre = seguimiento(self.proyecto, 2026, 9, usuario=self.usuario)
        self.acta = evidencia(self.septiembre, "Acta de obra.pdf", b"contenido 1")

    def test_el_mismo_archivo_con_otro_nombre_si(self):
        respuesta = self.post(cargar(self.septiembre, ("Copia", archivo("copia.pdf", b"contenido 1"))), follow=True)
        self.assertContains(respuesta, "1 evidencia cargada en Septiembre 2026 (programada 2026).")
        self.assertEqual(sorted(Evidencia.objects.values_list("nombre_archivo", flat=True)),
                         ["Acta de obra.pdf", "copia.pdf"])

    def test_el_mismo_nombre_no_reemplaza_el_archivo_anterior(self):
        self.post(cargar(self.septiembre, ("Otra acta", archivo("Acta de obra.pdf", b"otro"))))
        nueva = Evidencia.objects.exclude(pk=self.acta.pk).get()
        self.assertEqual(nueva.nombre_archivo, "Acta de obra.pdf")
        self.assertNotEqual(nueva.evidencia.name, self.acta.evidencia.name)   # con sufijo
        for e, contenido in ((self.acta, b"contenido 1"), (nueva, b"otro")):
            with e.evidencia.open("rb") as f:
                self.assertEqual(f.read(), contenido)

    def test_dos_veces_en_el_mismo_envio_y_en_otro_mes(self):
        self.post(cargar(self.septiembre, ("A", archivo("a.pdf", b"nuevo")), ("B", archivo("a.pdf", b"nuevo"))))
        self.post(agregar(2026, 10, avances=self.avances_2026(),
                          evidencias=[("Acta", archivo("Acta de obra.pdf", b"contenido 1"))]))
        self.assertEqual(self.septiembre.evidencias.count(), 3)
        self.assertEqual(Evidencia.objects.filter(hash=self.acta.hash).count(), 2)

    def test_carga_mas_evidencias_en_un_seguimiento(self):
        respuesta = self.post(cargar(self.septiembre, ("Informe", archivo("informe.pdf", b"informe"))), follow=True)
        self.assertContains(respuesta, "1 evidencia cargada en Septiembre 2026 (programada 2026).")
        self.assertEqual(self.septiembre.evidencias.count(), 2)

    def test_sin_archivos_avisa_y_vuelve_a_abrir_la_ventana(self):
        respuesta = self.post(cargar(self.septiembre, ("", None)))
        self.assertContains(respuesta, "Elija al menos un archivo con su descripción.")
        self.assertContains(respuesta, f'id="sf-{self.septiembre.pk}" aria-labelledby="sf-{self.septiembre.pk}-titulo" data-abrir')


class CambiarYBorrar(ConElRol):
    def setUp(self):
        super().setUp()
        self.septiembre = seguimiento(self.proyecto, 2026, 9, {self.via: "10", self.puente: "0"}, self.usuario)
        self.octubre = seguimiento(self.proyecto, 2026, 10, {self.via: "12", self.puente: "1"}, self.usuario)

    def cambiar(self, s, mes, via, puente, vigencia=2026, programada=2026):
        p = f"s{s.pk}"
        return self.post({"accion": "cambiar", "id": s.pk, f"{p}-vigencia": vigencia, f"{p}-mes": mes,
                          f"{p}-vigencia_programada": programada, f"{p}-avance_{self.via.pk}": via,
                          f"{p}-avance_{self.puente.pk}": puente})

    def test_cambia_la_vigencia_el_mes_y_los_avances(self):
        respuesta = self.client.get(url(self.proyecto))
        form = next(s.form for s in respuesta.context["seguimientos"] if s.pk == self.octubre.pk)
        self.assertEqual((form.initial[f"avance_{self.via.pk}"], form.initial[f"avance_{self.puente.pk}"]), ("12", "1"))
        self.assertEqual(self.cambiar(self.octubre, 11, "14.125", "2", vigencia=2025).status_code, 302)
        self.octubre.refresh_from_db()
        self.assertEqual((self.octubre.vigencia, self.octubre.mes), (2025, 11))
        self.assertEqual({a.indicador: a.avance_fisico for a in self.octubre.avances.all()},
                         {self.via: Decimal("14.125"), self.puente: Decimal(2)})

    def test_cambia_la_vigencia_programada(self):
        """Desde el 7/12/2026 no se borra nada sin avisar: el avance de un indicador sin meta en la nueva da el
        mensaje; vaciandolo, se guarda."""
        respuesta = self.cambiar(self.octubre, 10, "7", "1", programada=2025)
        self.assertContains(respuesta, "No tiene meta en 2025: elija otra vigencia programada")
        self.octubre.refresh_from_db()
        self.assertEqual(self.octubre.vigencia_programada, 2026)
        self.assertEqual(self.octubre.avances.count(), 2)
        self.assertEqual(self.cambiar(self.octubre, 10, "7", "", programada=2025).status_code, 302)
        self.octubre.refresh_from_db()
        self.assertEqual(self.octubre.vigencia_programada, 2025)
        self.assertEqual([(a.indicador, a.avance_fisico) for a in self.octubre.avances.all()], [(self.via, Decimal(7))])

    def test_el_avance_que_se_vacia_se_quita(self):
        self.assertEqual(self.cambiar(self.octubre, 10, "13", "").status_code, 302)
        self.assertEqual([(a.indicador, a.avance_fisico) for a in self.octubre.avances.all()], [(self.via, Decimal(13))])

    def test_no_se_vacian_todos(self):
        respuesta = self.cambiar(self.octubre, 10, "", "")
        self.assertContains(respuesta, "Escriba el avance de al menos un indicador.")
        self.assertEqual(self.octubre.avances.count(), 2)

    def test_el_avance_de_un_indicador_que_ya_no_esta_programado_se_ve_para_revisarlo(self):
        """Se quito su programacion en la vigencia despues de reportarlo: se ve en su casilla con un aviso
        (antes quedaba oculto y no se podia corregir; pedido del usuario, 7/12/2026). Sin cambiarlo se conserva;
        cambiarlo da el mensaje de la meta; vaciarlo lo quita."""
        ProgramacionFisicaRegalias.objects.filter(indicador_programado=programado_de(self.proyecto, self.puente),
                                                  vigencia=2026).delete()
        respuesta = self.client.get(url(self.proyecto))
        self.assertContains(respuesta, "2402041: 1 Número</span>")   # sin meta ni porcentaje
        form = next(s.form for s in respuesta.context["seguimientos"] if s.pk == self.octubre.pk)
        fila = next(f for f in form.indicadores() if f["indicador"] == self.puente)
        self.assertEqual((fila["metas"], fila["casilla"].value(), fila["aviso"]),
                         ("Sin vigencias programadas", "1", "Sin meta en 2026: revise este avance."))
        self.assertEqual(self.cambiar(self.octubre, 10, "13", "1").status_code, 302)
        self.assertEqual(self.octubre.avances.get(indicador_programado__indicador=self.puente).avance_fisico, Decimal(1))
        self.assertEqual(self.octubre.avances.get(indicador_programado__indicador=self.via).avance_fisico, Decimal(13))
        self.assertContains(self.cambiar(self.octubre, 10, "13", "2"), "No tiene meta en 2026")
        self.assertEqual(self.octubre.avances.get(indicador_programado__indicador=self.puente).avance_fisico, Decimal(1))
        self.assertEqual(self.cambiar(self.octubre, 10, "13", "").status_code, 302)
        self.assertEqual([a.indicador for a in self.octubre.avances.all()], [self.via])

    def test_una_meta_que_se_quita_mientras_se_guarda_da_el_mensaje(self):
        """La pestana Fisica quita la vigencia del indicador antes de que el guardado bloquee el proyecto: se
        revisa otra vez y no queda un avance sin meta."""
        def mientras_tanto(_proyecto):
            ProgramacionFisicaRegalias.objects.filter(
                indicador_programado=programado_de(self.proyecto, self.puente), vigencia=2026).delete()
        with mock.patch("siifweb.seguimiento_fisico.bloquear", side_effect=mientras_tanto):
            respuesta = self.cambiar(self.octubre, 10, "12", "2")
        self.assertContains(respuesta, "No tiene meta en 2026")
        self.assertEqual(self.octubre.avances.get(indicador_programado__indicador=self.puente).avance_fisico, Decimal(1))

    def test_no_pasa_a_un_mes_donde_el_indicador_ya_tiene_avance(self):
        respuesta = self.cambiar(self.octubre, 9, "12", "1")
        self.assertContains(respuesta, "Ya tiene avance en Septiembre 2026 sobre lo programado en 2026.")
        self.assertContains(respuesta, f'id="sf-{self.octubre.pk}" aria-labelledby="sf-{self.octubre.pk}-titulo" data-abrir')
        self.octubre.refresh_from_db()
        self.assertEqual(self.octubre.mes, 10)

    def test_tampoco_pasa_a_un_mes_donde_ya_esta_un_avance_que_conserva(self):
        """El avance de un indicador que ya no esta programado se mueve con el seguimiento al cambiar el mes:
        tampoco puede quedar repetido (revision de codigo, 5/12/2026). Desde el 7/12/2026 esta en su casilla."""
        ProgramacionFisicaRegalias.objects.filter(indicador_programado=programado_de(self.proyecto, self.puente),
                                                  vigencia=2026).delete()
        self.septiembre.avances.filter(indicador_programado__indicador=self.via).delete()
        respuesta = self.cambiar(self.octubre, 9, "13", "1")
        self.assertContains(respuesta, '<div class="error">Ya tiene avance en Septiembre 2026 sobre lo programado en '
                                       '2026.</div>', html=True)
        self.octubre.refresh_from_db()
        self.assertEqual(self.octubre.mes, 10)

    def test_un_id_que_no_es_numero_responde_404_y_no_500(self):
        for accion in ("borrar", "cambiar", "evidencias", "borrar_evidencia"):
            with self.subTest(accion):
                self.assertEqual(self.post({"accion": accion, "id": "abc"}).status_code, 404)

    def test_borra_la_evidencia_y_su_archivo(self):
        e = evidencia(self.octubre, "foto.jpg", b"foto")
        almacenamiento, nombre = e.evidencia.storage, e.evidencia.name
        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.post({"accion": "borrar_evidencia", "id": e.pk}, follow=True)
        self.assertContains(respuesta, "Evidencia foto.jpg borrada de Octubre 2026 (programada 2026).")
        self.assertFalse(Evidencia.objects.exists())
        self.assertFalse(almacenamiento.exists(nombre))

    def test_no_borra_un_seguimiento_con_evidencias(self):
        evidencia(self.octubre, "foto.jpg", b"foto")
        respuesta = self.post({"accion": "borrar", "id": self.octubre.pk}, follow=True)
        self.assertContains(respuesta, "El seguimiento de Octubre 2026 (programada 2026) tiene evidencias: "
                                       "bórrelas antes de borrarlo.")
        self.assertTrue(Seguimiento.objects.filter(pk=self.octubre.pk).exists())

    def test_borra_un_seguimiento_sin_evidencias(self):
        self.post({"accion": "borrar", "id": self.octubre.pk})
        self.assertFalse(Seguimiento.objects.filter(pk=self.octubre.pk).exists())

    def test_no_toca_lo_de_otro_proyecto(self):
        del_otro = seguimiento(self.otro, 2026, 9)
        e = evidencia(del_otro, "foto.jpg", b"foto")
        self.assertEqual(self.post({"accion": "borrar", "id": del_otro.pk}).status_code, 404)
        self.assertEqual(self.post({"accion": "borrar_evidencia", "id": e.pk}).status_code, 404)
        self.assertEqual(self.post(cargar(del_otro, ("Acta", archivo()))).status_code, 404)


class LaPantalla(ConElRol):
    def setUp(self):
        super().setUp()
        seguimiento(self.proyecto, 2025, 12, {self.via: "8"})
        self.ultimo = seguimiento(self.proyecto, 2026, 10, {self.via: "12.5", self.puente: "1"})
        seguimiento(self.proyecto, 2026, 3, {self.via: "3", self.puente: "0"})
        seguimiento(self.otro, 2026, 11, {self.via: "9"})

    def test_muestra_los_del_proyecto_del_mas_reciente_al_mas_antiguo(self):
        evidencia(self.ultimo, "Acta de avance.pdf", b"acta")
        respuesta = self.client.get(url(self.proyecto))
        self.assertEqual([s.periodo for s in respuesta.context["seguimientos"]],
                         ["Octubre 2026", "Marzo 2026", "Diciembre 2025"])
        # Acumulado: el avance frente a la meta de la vigencia, en la unidad del indicador
        self.assertContains(respuesta, "2402114: 12,5 de 20 Kilómetros (62,5 %)")
        self.assertContains(respuesta, "2402041: 1 de 2 Número (50 %)")
        self.assertNotContains(respuesta, "de meta en 2026")   # la ventana no lo repite (1/12/2026)
        self.assertContains(respuesta, "Acta de avance.pdf")
        self.assertNotContains(respuesta, "Noviembre 2026")
        self.assertContains(respuesta, "Avance acumulado de cada indicador")

    def test_meta_y_avance_con_todos_sus_decimales(self):
        """Pedido del usuario (6/12/2026): la meta 3,0495 salia como 3,05. El porcentaje, con hasta tres."""
        programar(self.otro, 2022, self.puente, "3.0495")
        seguimiento(self.otro, 2022, 12, {self.puente: "1.23456"})
        respuesta = self.client.get(url(self.otro))
        self.assertContains(respuesta, "Meta 2022: 3,0495 Número")
        self.assertContains(respuesta, "2402041: 1,23456 de 3,0495 Número (40,484 %)")
        self.assertNotContains(respuesta, "3,05 ")
        self.assertNotContains(respuesta, "Al menos uno; el que no se reporta")   # sin la nota (1/12/2026)

    def test_la_lista_tiene_el_icono_mas_sin_texto(self):
        """Un "+" sin texto (pedido del usuario, 1/12/2026); el ultimo mes, al pasar el mouse."""
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_changelist"))
        self.assertContains(respuesta, f'href="{url(self.proyecto)}"')
        self.assertContains(respuesta, 'title="Seguimiento físico: último reporte Octubre 2026"')
        self.assertContains(respuesta, 'title="Seguimiento físico: último reporte Noviembre 2026"')
        self.assertContains(respuesta, '<span class="material-symbols-outlined">add</span>', html=True)
        self.assertNotContains(respuesta, "Oct 2026")
        sin = proyecto("2025000050003", DEPARTAMENTO)
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_changelist"))
        self.assertContains(respuesta, f'href="{url(sin)}"')
        self.assertContains(respuesta, 'title="Seguimiento físico: sin reportes"')

    def test_el_formulario_del_proyecto_tiene_el_boton(self):
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_change", args=[self.proyecto.pk]))
        self.assertContains(respuesta, url(self.proyecto))
        self.assertContains(respuesta, "Seguimiento físico")

    def test_un_proyecto_de_otra_hoja_no_se_abre_desde_esta(self):
        municipio = proyecto("2025000050004", MUNICIPIO)
        self.assertEqual(self.client.get(url(municipio)).status_code, 404)
        self.assertEqual(self.client.get(url(municipio, "proyectomunicipio")).status_code, 200)


class UltimoAvanceEnLaLista(ConElRol):
    """La columna Último avance reportado de la lista (pedido del usuario, 1/12/2026): por indicador, el
    valor del ultimo mes reportado en cada vigencia del reporte."""

    LISTA = reverse("admin:regalias_proyectodepartamento_changelist")

    def fila(self, respuesta, p=None):
        return next(f for f in respuesta.context["proyectos"] if f.pk == (p or self.proyecto).pk)

    def test_el_ultimo_mes_de_cada_vigencia_del_reporte(self):
        seguimiento(self.proyecto, 2025, 3, {self.via: "4"}, programada=2025)
        seguimiento(self.proyecto, 2025, 8, {self.via: "20"}, programada=2025)
        seguimiento(self.proyecto, 2025, 5, {self.via: "9", self.puente: "1"}, programada=2026)
        seguimiento(self.proyecto, 2026, 2, {self.via: "3"})
        seguimiento(self.proyecto, 2026, 1, {self.via: "1"})
        respuesta = self.client.get(self.LISTA)
        self.assertContains(respuesta, "Último avance reportado")
        self.assertEqual(self.fila(respuesta).ultimo_avance,
                         [("2402041", "Puente construido", self.puente.unidad_medida, [(2025, "1")]),
                          ("2402114", "Vía urbana mejorada", self.via.unidad_medida, [(2025, "20"), (2026, "3")])])
        self.assertContains(respuesta, "<div>2025 - 20 Kilómetros</div><div>2026 - 3 Kilómetros</div>")

    def test_el_codigo_de_la_meta_pdd_va_antes_del_indicador(self):
        """Pedido del usuario (7/12/2026): "MT047 - 2402114"; el puente, sin meta, como antes."""
        meta = MetaIndicador.objects.exclude(codigo=None).order_by("pk").first()
        ProgramacionIndicadorRegalias.objects.get(proyecto=self.proyecto, indicador=self.via).metas_pdd.set([meta])
        seguimiento(self.proyecto, 2026, 10, {self.via: "5", self.puente: "1"})
        respuesta = self.client.get(self.LISTA)
        self.assertEqual([codigo for codigo, *_ in self.fila(respuesta).ultimo_avance],
                         ["2402041", f"{meta.codigo} - 2402114"])
        self.assertContains(respuesta, f"{meta.codigo} - 2402114 - Vía urbana mejorada</div>")

    def test_el_mismo_mes_sobre_dos_vigencias_programadas(self):
        seguimiento(self.proyecto, 2026, 10, {self.via: "5"}, programada=2025)
        seguimiento(self.proyecto, 2026, 10, {self.via: "12.5"}, programada=2026)
        respuesta = self.client.get(self.LISTA)
        self.assertContains(respuesta, "<div>2026 (programada 2025) - 5 Kilómetros</div>"
                                       "<div>2026 (programada 2026) - 12,5 Kilómetros</div>")

    def test_el_avance_con_todos_sus_decimales(self):
        """Pedido del usuario (6/12/2026): sin redondear a tres decimales."""
        seguimiento(self.proyecto, 2026, 10, {self.via: "2.34567"})
        self.assertContains(self.client.get(self.LISTA), "<div>2026 - 2,34567 Kilómetros</div>")

    def test_sin_reportes_la_celda_queda_vacia_y_no_mezcla_proyectos(self):
        seguimiento(self.otro, 2026, 10, {self.via: "7"})
        respuesta = self.client.get(self.LISTA)
        self.assertEqual(self.fila(respuesta).ultimo_avance, [])
        self.assertEqual(self.fila(respuesta, self.otro).ultimo_avance[0][3], [(2026, "7")])

    def test_sin_ver_el_seguimiento_no_hay_columna(self):
        consulta = get_user_model().objects.create_user("consulta", "consulta@sucre.gov.co", "clave", is_staff=True)
        consulta.user_permissions.add(Permission.objects.get(content_type__app_label="regalias",
                                                             codename="view_proyectodepartamento"))
        self.client.force_login(consulta)
        self.assertNotContains(self.client.get(self.LISTA), "Último avance reportado")


class PlazoDeModificacion(ConElRol):
    """Como las observaciones: solo quien reporto el seguimiento lo modifica, durante los dias de
    PlazoModificacion (5 al crearse)."""

    def setUp(self):
        super().setUp()
        self.octubre = seguimiento(self.proyecto, 2026, 10, {self.via: "12"}, self.usuario)
        self.foto = evidencia(self.octubre, "foto.jpg", b"foto")

    def hace(self, dias):
        Seguimiento.objects.filter(pk=self.octubre.pk).update(fecha_creacion=timezone.now() - timedelta(days=dias))

    def modificaciones(self):
        """Cambiar, cargar evidencias, borrar una evidencia y borrar el seguimiento."""
        return [{"accion": "cambiar", "id": self.octubre.pk, f"s{self.octubre.pk}-vigencia": 2026,
                 f"s{self.octubre.pk}-mes": 11, f"s{self.octubre.pk}-vigencia_programada": 2026,
                 f"s{self.octubre.pk}-avance_{self.via.pk}": "15"},
                cargar(self.octubre, ("Informe", archivo("informe.pdf", b"informe"))),
                {"accion": "borrar_evidencia", "id": self.foto.pk},
                {"accion": "borrar", "id": self.octubre.pk}]

    def assertSinCambios(self):
        self.octubre.refresh_from_db()
        self.assertEqual(self.octubre.mes, 10)
        self.assertEqual(self.octubre.avances.get().avance_fisico, Decimal(12))
        self.assertEqual(list(self.octubre.evidencias.all()), [self.foto])

    def ventana(self):
        respuesta = self.client.get(url(self.proyecto))
        return respuesta, next(s for s in respuesta.context["seguimientos"] if s.pk == self.octubre.pk)

    def test_la_migracion_deja_5_dias_para_el_seguimiento(self):
        self.assertEqual(PlazoModificacion.objects.get(reporte="seguimiento_fisico").dias, 5)

    def test_dentro_del_plazo_su_autor_lo_modifica_y_ve_hasta_cuando(self):
        self.hace(4)
        respuesta, s = self.ventana()
        self.assertTrue(s.modificable)
        self.assertContains(respuesta, f"Se puede modificar hasta el {timezone.localtime(s.hasta):%d/%m/%Y %H:%M}")
        self.assertEqual(self.post(self.modificaciones()[0]).status_code, 302)
        self.octubre.refresh_from_db()
        self.assertEqual(self.octubre.mes, 11)

    def test_pasado_el_plazo_ya_no_se_modifica(self):
        self.hace(6)
        respuesta, s = self.ventana()
        self.assertIsNone(s.form)
        self.assertIsNone(s.formset)
        self.assertNotContains(respuesta, "Se puede modificar hasta el")
        self.assertNotContains(respuesta, "Borrar el seguimiento")
        for datos in self.modificaciones():
            with self.subTest(accion=datos["accion"]):
                respuesta = self.post(datos, follow=True)
                self.assertContains(respuesta, "Pasados 5 días un seguimiento ya no se puede modificar.")
        self.assertSinCambios()

    def test_solo_quien_lo_reporto_lo_modifica(self):
        self.client.force_login(usuario_de(ROL, "otra"))
        respuesta, s = self.ventana()
        self.assertIsNone(s.form)
        self.assertIsNone(s.formset)
        for datos in self.modificaciones():
            with self.subTest(accion=datos["accion"]):
                respuesta = self.post(datos, follow=True)
                self.assertContains(respuesta, "Solo quien reportó el seguimiento lo puede modificar.")
        self.assertSinCambios()

    def test_el_administrador_lo_modifica_y_lo_borra_pasado_el_plazo_y_de_otro(self):
        """Decision del usuario (7/12/2026): la salida para corregir o borrar un avance viejo y asi poder quitar su
        indicador del listado del proyecto. El reporte sigue a nombre de su autor."""
        self.hace(30)
        self.client.force_login(get_user_model().objects.create_superuser("admin-sf", "admin@ejemplo.test", "clave"))
        respuesta, s = self.ventana()
        self.assertIsNotNone(s.form)
        self.assertContains(respuesta, "Fuera del plazo o de otro usuario: lo modifica como administrador")
        self.assertNotContains(respuesta, "Se puede modificar hasta el")
        cambiar, _evidencias, borrar_evidencia, borrar = self.modificaciones()
        self.assertEqual(self.post(cambiar).status_code, 302)
        self.octubre.refresh_from_db()
        self.assertEqual((self.octubre.mes, self.octubre.usuario), (11, self.usuario))
        self.assertEqual(self.post(borrar_evidencia).status_code, 302)
        self.assertEqual(self.post(borrar).status_code, 302)
        self.assertFalse(Seguimiento.objects.filter(pk=self.octubre.pk).exists())
        # Sin avances, su indicador ya se puede quitar del listado
        programado_de(self.proyecto, self.via).delete()

    def test_los_dias_salen_del_plazo_de_modificacion(self):
        self.hace(6)
        PlazoModificacion.objects.filter(reporte="seguimiento_fisico").update(dias=10)
        self.assertTrue(self.ventana()[1].modificable)
        PlazoModificacion.objects.filter(reporte="seguimiento_fisico").update(dias=0)
        self.hace(0)
        self.assertEqual(self.post(self.modificaciones()[0], follow=True).status_code, 200)
        self.assertSinCambios()

    def test_sin_plazo_son_5_dias(self):
        PlazoModificacion.objects.all().delete()
        self.assertEqual(PlazoModificacion.dias_de(PlazoModificacion.Reporte.SEGUIMIENTO_FISICO), 5)

    def test_el_rol_ve_los_plazos_pero_no_los_cambia(self):
        plazo = PlazoModificacion.objects.get(reporte="seguimiento_fisico")
        self.assertEqual(self.client.get(reverse("admin:regalias_plazomodificacion_changelist")).status_code, 200)
        cambio = reverse("admin:regalias_plazomodificacion_change", args=[plazo.pk])
        self.assertEqual(self.client.post(cambio, {"reporte": plazo.reporte, "dias": 30}).status_code, 403)
        plazo.refresh_from_db()
        self.assertEqual(plazo.dias, 5)


class Permisos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.proyecto = proyecto("2025000050011", DEPARTAMENTO)
        programar(cls.proyecto, 2026, indicador("2402114", "Vía urbana mejorada"), "20")
        cls.persona = get_user_model().objects.create_user("consulta", "c@sucre.gov.co", "clave", is_staff=True)
        cls.persona.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="regalias",
            codename__in=["view_proyectodepartamento", "view_seguimientofisicoregalias"]))

    def test_sin_permiso_de_ver_no_abre_ni_sale_el_icono(self):
        sin = get_user_model().objects.create_user("otro", "o@sucre.gov.co", "clave", is_staff=True)
        sin.user_permissions.add(Permission.objects.get(codename="view_proyectodepartamento"))
        self.client.force_login(sin)
        self.assertEqual(self.client.get(url(self.proyecto)).status_code, 403)
        self.assertNotContains(self.client.get(reverse("admin:regalias_proyectodepartamento_changelist")),
                               url(self.proyecto))

    def test_sin_ver_la_hoja_no_abre_las_pantallas_de_sus_proyectos(self):
        """Cada hoja es un permiso aparte: quien solo ve municipios no abre por la URL las pantallas de un
        proyecto del departamento, aunque tenga el permiso de cada una (revision de codigo, 5/12/2026)."""
        municipios = get_user_model().objects.create_user("municipios", "m@sucre.gov.co", "clave", is_staff=True)
        municipios.user_permissions.add(*Permission.objects.filter(content_type__app_label="regalias", codename__in=[
            "view_proyectomunicipio", "view_seguimientofisicoregalias", "add_seguimientofisicoregalias",
            "view_programacionfisicaregalias", "view_programacionfinancieraregalias", "view_contratoregalias",
            "view_comentarioproyectoregalias", "view_cambioproyectoregalias"]))
        self.client.force_login(municipios)
        for pantalla in ("seguimiento_fisico", "programacion", "pf_matriz", "contratos", "comentarios", "historial"):
            with self.subTest(pantalla):
                self.assertEqual(self.client.get(reverse(f"admin:regalias_proyectodepartamento_{pantalla}",
                                                         args=[self.proyecto.pk])).status_code, 403)
        self.assertEqual(self.client.post(url(self.proyecto), agregar()).status_code, 403)
        self.assertFalse(Seguimiento.objects.exists())
        # En los proyectos de su hoja si
        municipal = proyecto("2025000050012", MUNICIPIO)
        self.assertEqual(self.client.get(url(municipal, "proyectomunicipio")).status_code, 200)

    def test_quien_solo_ve_no_agrega_ni_borra(self):
        self.client.force_login(self.persona)
        respuesta = self.client.get(url(self.proyecto))
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, "Agregar seguimiento")
        self.assertEqual(self.client.post(url(self.proyecto), agregar()).status_code, 403)
        s = seguimiento(self.proyecto)
        self.assertEqual(self.client.post(url(self.proyecto), {"accion": "borrar", "id": s.pk}).status_code, 403)
        self.assertEqual(self.client.post(url(self.proyecto), cargar(s, ("Acta", archivo()))).status_code, 403)
        self.assertFalse(Evidencia.objects.exists())
