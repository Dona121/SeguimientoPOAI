"""La carga de la ejecucion de los indicadores que se reporta en PIIP: del reporte al seguimiento fisico de los proyectos
(23/12/2026)."""
import importlib.util
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from siifweb import cargas
from siifweb.models import AvanceIndicador, CargaReporte, EvidenciaSeguimiento, ProgramacionIndicador, SeguimientoFisico

from .fabricas import libro_plano, proyecto, subir
from .test_seguimiento_fisico import indicador

RUTA = Path(__file__).resolve().parents[2] / "herramientas" / "agregar_vigencias_ejecucion.py"
_spec = importlib.util.spec_from_file_location("agregar_vigencias_ejecucion", RUTA)
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

A, B = "202500000000001", "202500000000002"


def fila(bpin=A, codigo="999010100", avance="4,00", meta="10,00", vigencia="2025", periodo="12", programada=2025):
    return {"Bpin": bpin, "CodigoIndicador": codigo, "Vigencia": vigencia, "VigenciaReportada": vigencia,
            "VigenciaProgramada": programada, "periodo": periodo, "MetaVigencia": meta, "AvanceEjecutado": avance}


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a, cls.b = proyecto(A), proyecto(B)
        cls.km, cls.sedes = indicador("999010100", "Vía terciaria"), indicador("999010200", "Sedes")
        for proy, ind in ((cls.a, cls.km), (cls.a, cls.sedes), (cls.b, cls.km)):
            p = ProgramacionIndicador.objects.create(proyecto=proy, indicador=ind, acumula=False, formulado=True,
                                                     meta_total=10)
            p.vigencias.create(vigencia=2025, valor=10)

    def cargar(self, *filas, vigencia=2025):
        return subir("ejecucion_fisica", vigencia, libro_plano(list(filas)))

    def avances(self, **filtro):
        return {(a.seguimiento.proyecto.bpin, a.indicador.codigo): a.avance_fisico
                for a in AvanceIndicador.objects.filter(**filtro)}


class LaCarga(Base):
    def test_el_avance_queda_en_el_seguimiento_del_periodo(self):
        carga = self.cargar(fila(avance="5.844,50"), fila(codigo="999010200", avance="0,00"), fila(B, avance="1"))
        self.assertEqual((carga.estado, carga.filas), ("OK", 3), carga.mensaje)
        self.assertEqual(self.avances(), {(A, "999010100"): Decimal("5844.5"), (A, "999010200"): 0,
                                          (B, "999010100"): 1})
        self.assertEqual(SeguimientoFisico.objects.count(), 2)
        s = self.a.seguimientos_fisicos.get()
        self.assertEqual((s.vigencia, s.mes, s.vigencia_programada, s.usuario, s.reporte), (2025, 12, 2025, None, carga))
        self.assertFalse(s.evidencias.exists())
        self.assertIn("Diciembre 2025: 3 avances de 2 proyectos", carga.mensaje)
        self.assertIn(f"1 con avance mayor que la meta programada: {A} 999010100 (5844.5 de 10)", carga.mensaje)

    def test_el_mismo_periodo_reemplaza_al_anterior_y_los_demas_quedan(self):
        self.cargar(fila(periodo="11", avance="2,00"))
        self.cargar(fila(), fila(codigo="999010200"), fila(B))
        nueva = self.cargar(fila(avance="7,00"))
        self.assertEqual(self.avances(seguimiento__mes=12), {(A, "999010100"): 7})
        self.assertEqual(self.avances(seguimiento__mes=11), {(A, "999010100"): 2})
        self.assertEqual(SeguimientoFisico.objects.get(mes=12).reporte, nueva)
        self.assertIn("reemplazó 3 avances", nueva.mensaje)

    def test_procesar_otra_vez_la_misma_carga_no_duplica(self):
        carga = self.cargar(fila(), fila(B))
        self.assertTrue(cargas.procesar(carga))
        self.assertEqual((AvanceIndicador.objects.count(), SeguimientoFisico.objects.count()), (2, 2))

    def test_las_evidencias_cargadas_despues_se_conservan(self):
        self.cargar(fila(), fila(B))
        s = self.b.seguimientos_fisicos.get()
        EvidenciaSeguimiento.objects.create(seguimiento=s, descripcion="Acta", nombre_archivo="acta.pdf", hash="x",
                                            evidencia="acta.pdf")
        self.cargar(fila(B, avance="9,00"), fila())
        self.assertEqual(self.b.seguimientos_fisicos.get(), s)
        carga = self.cargar(fila())                                     # B ya no viene
        self.assertEqual(s.evidencias.count(), 1)
        self.assertFalse(s.avances.exists())
        self.assertIn(f"porque tienen evidencias: {B}", carga.mensaje)

    def test_lo_que_digito_el_equipo_no_se_toca(self):
        persona = get_user_model().objects.create_user("reporta", "r@example.com", "clave")
        s = self.a.seguimientos_fisicos.create(vigencia=2025, mes=12, vigencia_programada=2025, usuario=persona)
        s.avances.create(indicador_programado=self.a.indicadores_programados.get(indicador=self.km), avance_fisico=3)
        carga = self.cargar(fila(), fila(codigo="999010200", avance="5,00"))
        self.assertEqual(self.avances(), {(A, "999010100"): 3, (A, "999010200"): 5})
        self.assertIn(f"1 omitidos, el equipo ya digitó el avance del periodo: {A} 999010100", carga.mensaje)

    def test_lo_que_no_cruza_con_la_programacion_se_omite_y_se_dice(self):
        indicador("999010300", "Sin programar")
        carga = self.cargar(fila(), fila("209900000000001"), fila(codigo="999010300"),
                            fila(codigo="999010200", meta="8,00"))
        self.assertEqual(carga.estado, "OK", carga.mensaje)
        for texto in ("el proyecto no está registrado: 209900000000001 999010100",
                      f"el indicador no está programado en el proyecto: {A} 999010300",
                      f"con una meta distinta de la programada: {A} 999010200 (reporte 8, programada 10)"):
            self.assertIn(texto, carga.mensaje)
        self.assertEqual(AvanceIndicador.objects.count(), 2)

    def test_lo_reportado_en_un_año_sobre_lo_programado_en_otro(self):
        """2024002700097: programado solo en 2024 y ejecutado en 2025."""
        self.a.indicadores_programados.get(indicador=self.km).vigencias.create(vigencia=2024, valor=8)
        carga = self.cargar(fila(programada=2024, avance="8,00", meta="0,00"), fila(avance="3,00"),
                            fila(B, programada=2024), fila(codigo="999010200", programada=None))
        self.assertEqual({(s.vigencia, s.vigencia_programada): s.avances.get().avance_fisico
                          for s in self.a.seguimientos_fisicos.all()}, {(2025, 2024): 8, (2025, 2025): 3})
        for texto in ("2 avances de 1 proyectos", f"distinta de la reportada: {A} 999010100 (2024)",
                      f"el indicador no tiene programación en 2024: {B} 999010100",
                      f"sin VigenciaProgramada en el archivo: {A} 999010200"):
            self.assertIn(texto, carga.mensaje)
        self.assertNotIn("meta distinta", carga.mensaje)
        # Corregir la vigencia programada y volver a cargar mueve el avance: no quedan los dos
        self.cargar(fila(avance="11,00"))
        self.assertEqual([(s.vigencia_programada, s.avances.get().avance_fisico) for s in
                          self.a.seguimientos_fisicos.all()], [(2025, 11)])

    def test_si_no_queda_nada_que_cargar_no_se_borra_lo_anterior(self):
        self.cargar(fila())
        self.assertEqual(self.cargar(fila(programada=2019)).estado, "E")
        self.assertEqual(self.avances(), {(A, "999010100"): 4})

    def test_el_archivo_de_otra_vigencia_o_la_carga_sin_vigencia_no_entran(self):
        self.assertIn("VigenciaReportada (2024, y la carga es de 2025)", self.cargar(fila(vigencia="2024")).mensaje)
        self.assertIn("Indique la vigencia", self.cargar(fila(), vigencia=None).mensaje)
        self.assertFalse(SeguimientoFisico.objects.exists())


class LaRevision(Base):
    """El archivo se revisa entero antes de escribir: con un error no cambia nada."""

    def test_con_filas_malas_no_se_carga_nada_y_se_conserva_lo_anterior(self):
        self.cargar(fila())
        malas = {"Bpin": fila(bpin=None), "CodigoIndicador": fila(codigo=""), "VigenciaReportada": fila(vigencia="25"),
                 "VigenciaProgramada (24)": fila(programada="24"),
                 "periodo": fila(periodo="13"), "AvanceEjecutado (vacío)": fila(avance=None),
                 "AvanceEjecutado (-1)": fila(avance="-1"), "AvanceEjecutado (abc)": fila(avance="abc"),
                 "AvanceEjecutado (1.769)": fila(avance="1.769"), "MetaVigencia (vacío)": fila(meta="")}
        for error, mala in malas.items():
            with self.subTest(error):
                carga = self.cargar(fila(B, avance="9,00"), mala)
                self.assertEqual(carga.estado, "E")
                self.assertIn(f"fila 3: {error}", carga.mensaje)
                self.assertEqual(self.avances(), {(A, "999010100"): 4})

    def test_falta_una_columna(self):
        f = fila()
        del f["AvanceEjecutado"]
        self.assertIn("faltan columnas: AvanceEjecutado", self.cargar(f).mensaje)

    def test_un_mes_que_no_ha_llegado(self):
        with patch("siifweb.cargas.timezone.localdate", return_value=date(2025, 11, 30)):
            self.assertIn("periodo (no ha llegado)", self.cargar(fila()).mensaje)

    def test_el_indicador_repetido_es_uno_solo_si_el_avance_es_el_mismo(self):
        self.assertEqual(self.cargar(fila(), fila()).estado, "OK")
        self.assertEqual(AvanceIndicador.objects.count(), 1)
        self.assertIn("trae dos avances distintos", self.cargar(fila(), fila(avance="5,00")).mensaje)


class ElFormulario(Base):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "clave")
        self.client.force_login(self.admin)

    def enviar(self, datos, vigencia="2025"):
        return self.client.post(reverse("admin:siifweb_cargareporte_add"), {
            "tipo_reporte": "ejecucion_fisica", "vigencia": vigencia, "fecha_descarga": "2025-12-20",
            "archivo": SimpleUploadedFile("ejecucion.xlsx", datos)})

    def test_el_archivo_con_errores_no_se_guarda(self):
        for datos, error in ((libro_plano([fila(avance="abc")]), "fila 2: AvanceEjecutado (abc)"),
                             (b"no es un excel", "El archivo no se cargó.")):
            self.assertContains(self.enviar(datos), error)
        self.assertFalse(CargaReporte.objects.exists())

    def test_la_vigencia_es_obligatoria_y_la_del_archivo(self):
        datos = libro_plano([fila()])
        self.assertContains(self.enviar(datos, ""), "La vigencia es obligatoria")
        self.assertContains(self.enviar(datos, "2024"), "y la carga es de 2024")
        self.assertFalse(CargaReporte.objects.exists())

    def test_el_archivo_bueno_se_guarda_y_se_procesa(self):
        self.assertEqual(self.enviar(libro_plano([fila()])).status_code, 302)
        carga = CargaReporte.objects.get()
        self.assertTrue(cargas.procesar(carga), carga.mensaje)
        self.assertEqual(self.avances(), {(A, "999010100"): 4})
        r = self.client.get(reverse("admin:siifweb_proyecto_seguimiento_fisico", args=(self.a.pk,)))
        self.assertContains(r, "Reporte PIIP")


class AgregarLasVigencias(Base):
    """herramientas/agregar_vigencias_ejecucion.py: la copia del reporte del PIIP con las dos vigencias."""

    def test_la_vigencia_programada_de_cada_caso(self):
        for reportada, meta, programacion, esperada, nota in (
                (2025, 5, {2025: 5}, 2025, ""), (2025, 5, {2024: 3, 2025: 5}, 2025, "Revisar"),
                (2025, 0, {2024: 12}, 2024, "programado en 2024"), (2025, 0, {2024: 1, 2025: 0, 2026: 1}, 2024, "2024"),
                (2025, 0, {2023: 1, 2024: 1}, None, "2023 y 2024"), (2024, 0, {2024: 0, 2025: 6}, 2024, ""),
                (2024, 0, {2025: 6}, None, "Escribir"), (2025, 5, {}, 2025, "no está programado")):
            with self.subTest(reportada=reportada, meta=meta, programacion=programacion):
                vigencia, texto = script.vigencia_programada(reportada, meta, programacion)
                self.assertEqual(vigencia, esperada)
                self.assertIn(nota, texto) if nota else self.assertEqual(texto, "")

    def test_la_copia_se_puede_cargar(self):
        programado = self.a.indicadores_programados.get(indicador=self.km)
        programado.vigencias.all().delete()
        programado.vigencias.create(vigencia=2024, valor=12)
        original = [{k: v for k, v in f.items() if k not in script.NUEVAS}
                    for f in (fila(avance="12,00", meta="0,00"), fila(B))]
        self.assertIn("faltan columnas: VigenciaReportada, VigenciaProgramada", self.cargar(*original).mensaje)
        copia = BytesIO()
        script.agregar(BytesIO(libro_plano(original)), copia)
        carga = subir("ejecucion_fisica", 2025, copia.getvalue())
        self.assertEqual(carga.estado, "OK", carga.mensaje)
        self.assertEqual(self.avances(seguimiento__vigencia_programada=2024), {(A, "999010100"): 12})
        self.assertEqual(self.avances(seguimiento__vigencia_programada=2025), {(B, "999010100"): 4})
        with self.assertRaisesMessage(ValueError, "ya tiene las columnas"):
            script.agregar(copia, BytesIO())
