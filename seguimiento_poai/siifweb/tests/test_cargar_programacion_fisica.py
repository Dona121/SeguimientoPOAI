"""El script que carga la programacion fisica desde la tabla InfoGeneral del reporte
(herramientas/cargar_programacion_fisica.py, 22/12/2026)."""
import importlib.util
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import openpyxl
from django.test import TestCase
from openpyxl.worksheet.table import Table

from siifweb.models import ProgramacionFisica, ProgramacionIndicador, Proyecto

from .fabricas import proyecto
from .test_seguimiento_fisico import indicador

RUTA = Path(__file__).resolve().parents[2] / "herramientas" / "cargar_programacion_fisica.py"
_spec = importlib.util.spec_from_file_location("cargar_programacion_fisica", RUTA)
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

BPIN = "202500000000001"


def fila(vigencia=2025, valor=1, meta=1, codigo="999010100", bpin=BPIN, acumula="No"):
    return {"BPIN": bpin, "NombreProyecto": "Proyecto", "CodigoIndicador": codigo, "Indicador": "Indicador",
            "Acumula": acumula, "MetaTotalIndicador": meta, "Vigencia": vigencia, "MetaVigencia": valor}


class CargarProgramacionFisica(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.proy = proyecto(BPIN)
        cls.km = indicador("999010100", "Vía terciaria construida")
        cls.sedes = indicador("999010200", "Sedes adecuadas")

    def vigencias(self, codigo="999010100"):
        return dict(ProgramacionFisica.objects.filter(indicador_programado__indicador__codigo=codigo)
                    .values_list("vigencia", "valor"))

    def test_sin_aplicar_muestra_y_no_escribe(self):
        r = script.cargar([fila()])
        self.assertEqual(len(r["creados"]), 1)
        self.assertFalse(ProgramacionIndicador.objects.exists())

    def test_la_meta_total_repetida_en_cada_vigencia_se_toma_una_vez(self):
        script.cargar([fila(2025, 60, 60), fila(2026, 60, 60), fila(2027, 0, 60)], aplicar=True)
        programado = ProgramacionIndicador.objects.get()
        self.assertEqual((programado.proyecto, programado.indicador, programado.meta_total), (self.proy, self.km, 60))
        self.assertIs(programado.acumula, False)
        self.assertIs(programado.formulado, True)
        self.assertFalse(programado.metas_pdd.exists())
        self.assertEqual(self.vigencias(), {2025: 60, 2026: 60, 2027: 0})

    def test_el_mismo_indicador_en_dos_objetivos_es_uno_solo(self):
        script.cargar([fila(), fila(), fila(codigo="999010200")], aplicar=True)
        self.assertEqual(ProgramacionIndicador.objects.count(), 2)
        self.assertEqual(self.vigencias(), {2025: 1})
        self.assertEqual(self.vigencias("999010200"), {2025: 1})

    def test_los_decimales_quedan_como_en_el_archivo(self):
        script.cargar([fila(valor=46.1669, meta=96.17, acumula="Si")], aplicar=True)
        self.assertEqual(ProgramacionIndicador.objects.get().meta_total, Decimal("96.17"))
        self.assertEqual(self.vigencias(), {2025: Decimal("46.1669")})

    def test_lo_que_no_cuadra_se_carga_y_se_informa(self):
        r = script.cargar([fila(2025, 600, 1500), fila(2026, 900, 1500), fila(codigo="999010200")], aplicar=True)
        self.assertEqual([g["codigo"] for g in r["creados"] if not g["cuadra"]], ["999010100"])
        self.assertEqual(self.vigencias(), {2025: 600, 2026: 900})

    def test_un_proyecto_sin_registrar_se_omite_y_no_se_crea(self):
        r = script.cargar([fila(bpin="202600000000009"), fila()], aplicar=True)
        self.assertEqual([(o[0], o[3]) for o in r["omitidas"]],
                         [("202600000000009", "El proyecto no está registrado")])
        self.assertFalse(Proyecto.objects.filter(bpin="202600000000009").exists())
        self.assertEqual(ProgramacionIndicador.objects.count(), 1)

    def test_lo_que_el_equipo_ya_tiene_no_se_toca_y_se_puede_repetir(self):
        programado = ProgramacionIndicador.objects.create(proyecto=self.proy, indicador=self.km, acumula=True,
                                                          formulado=False, meta_total=8)
        programado.vigencias.create(vigencia=2026, valor=8)
        filas = [fila(), fila(codigo="999010200")]
        r = script.cargar(filas, aplicar=True)
        self.assertEqual((len(r["creados"]), len(r["existentes"])), (1, 1))
        programado.refresh_from_db()
        self.assertEqual((programado.meta_total, programado.acumula, programado.formulado), (8, True, False))
        self.assertEqual(self.vigencias(), {2026: 8})
        self.assertEqual(script.cargar(filas, aplicar=True)["creados"], [])
        self.assertEqual(ProgramacionIndicador.objects.count(), 2)

    def test_lo_ambiguo_o_incompleto_se_omite_entero(self):
        for filas in ([fila(2025, 1, 1), fila(2026, 1, 2)],                    # dos metas totales
                      [fila(2025, 1, 2), fila(2025, 2, 2)],                    # dos valores en la vigencia
                      [fila(2025), fila(2026, acumula="Si")],
                      [fila(2025), fila(2026, None)],
                      [fila(meta=0)], [fila(vigencia=1990)], [fila(codigo=None)], [fila(codigo="999999999")]):
            with self.subTest(filas=filas):
                r = script.cargar(filas, aplicar=True)
                self.assertEqual((len(r["creados"]), len(r["omitidas"])), (0, 1))
                self.assertFalse(ProgramacionIndicador.objects.exists())

    def test_lee_la_tabla_y_no_lo_que_hay_debajo(self):
        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.title = script.HOJA
        hoja.append(["Un título"])
        hoja.append(script.COLUMNAS)
        hoja.append(list(fila().values()))
        hoja.append(["Otra cosa"])
        hoja.add_table(Table(displayName=script.TABLA, ref="A2:H3"))
        archivo = BytesIO()
        libro.save(archivo)
        self.assertEqual(script.leer(archivo), [fila()])
