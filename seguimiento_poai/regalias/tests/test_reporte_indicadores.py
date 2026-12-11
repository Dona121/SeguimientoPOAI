"""El reporte Indicadores proyectos regalias de la pagina Reportes (pedido del usuario, 5/12/2026): cada
indicador programado del proyecto con su tipo de acumulacion y su meta total; en Excel como rango. Dice si el
indicador es el principal y el archivo lleva la hora de la descarga."""
import io
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from openpyxl import load_workbook

from regalias.models import EntidadEjecutora, ProgramacionIndicadorRegalias
from regalias.reporte_indicadores import COLUMNAS
from siifweb.models import DependenciaResponsable, MetaIndicador, Municipio

from .fabricas import MUNICIPIO, proyecto
from .test_seguimiento_fisico import ConElRol, programar

URL = reverse("admin:siifweb_proyecto_reporte_regalias_indicadores")
ENCABEZADOS = ["BPIN", "Nombre del Proyecto", "Entidad o Secretaría", "Entidad Ejecutora", "Municipios", "Código Producto",
               "Producto", "Código Indicador", "Indicador", "Indicador Principal", "Indicador de la Formulación",
               "Tipo de Acumulación", "Código Meta PDD",
               "Meta Total del Indicador"]


class ElReporte(ConElRol):
    def setUp(self):
        super().setUp()
        self.secretaria = DependenciaResponsable.objects.get_or_create(nombre="Secretaría de Infraestructura")[0]
        self.proyecto.dependencia = self.secretaria
        self.proyecto.save()
        ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proyecto, indicador=self.puente).update(acumula=False)
        type(self.via).objects.filter(pk=self.via.pk).update(principal=True)
        type(self.puente).objects.filter(pk=self.puente.pk).update(principal=False)

    def filas(self, **parametros):
        respuesta = self.client.get(URL, {"descargar": "xlsx", **parametros})
        self.assertEqual(respuesta.status_code, 200)
        hoja = load_workbook(io.BytesIO(respuesta.content)).active
        self.assertEqual(len(hoja.tables), 0)            # rango, sin formato de tabla
        self.assertEqual(hoja.title, "Indicadores")
        filas = list(hoja.iter_rows(values_only=True))
        self.assertEqual(list(filas[0]), ENCABEZADOS)
        return [dict(zip(ENCABEZADOS, f)) for f in filas[1:] if any(v is not None for v in f)]

    def test_las_columnas_en_el_orden_pedido(self):
        self.assertEqual([c[1] for c in COLUMNAS], ENCABEZADOS)

    def test_una_fila_por_indicador_programado(self):
        """La meta total es la del indicador, no la de cada vigencia: la via del proyecto suma 8 + 20."""
        resumen = [(f["BPIN"], f["Código Producto"], f["Código Indicador"], f["Indicador Principal"],
                    f["Tipo de Acumulación"], f["Meta Total del Indicador"]) for f in self.filas()]
        self.assertEqual(resumen, [
            ("2025000050001", "2402041", "2402041", "No", "No acumulativo", 2),
            ("2025000050001", "2402114", "2402114", "Sí", "Acumulativo", 28),
            ("2025000050002", "2402114", "2402114", "Sí", "Acumulativo", 10),
        ])

    def test_si_el_proyecto_se_formulo_con_el_indicador(self):
        """Pedido del usuario (8/12/2026): Sí para los de la formulacion; No para los que se agregaron aparte."""
        ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proyecto, indicador=self.puente).update(formulado=False)
        formulados = {(f["BPIN"], f["Código Indicador"]): f["Indicador de la Formulación"] for f in self.filas()}
        self.assertEqual(formulados, {("2025000050001", "2402041"): "No", ("2025000050001", "2402114"): "Sí",
                                      ("2025000050002", "2402114"): "Sí"})

    def test_el_codigo_de_la_meta_pdd_del_indicador(self):
        """Pedido del usuario (7/12/2026): la meta del plan que el equipo eligio; vacio si aun no se homologa. Con
        varias (10/12/2026), separadas por comas en el orden del plan."""
        meta, otra = MetaIndicador.objects.exclude(codigo=None).order_by("codigo", "pk")[:2]
        ProgramacionIndicadorRegalias.objects.get(proyecto=self.proyecto, indicador=self.via).metas_pdd.set([otra, meta])
        codigos = {(f["BPIN"], f["Código Indicador"]): f["Código Meta PDD"] for f in self.filas()}
        self.assertEqual(codigos, {("2025000050001", "2402041"): None,
                                   ("2025000050001", "2402114"): f"{meta.codigo}, {otra.codigo}",
                                   ("2025000050002", "2402114"): None})

    def test_el_archivo_lleva_la_fecha_y_la_hora_de_la_descarga(self):
        ahora = datetime(2026, 12, 5, 14, 18, 0, tzinfo=ZoneInfo("America/Bogota"))
        with mock.patch("siifweb.admin.timezone.localtime", return_value=ahora):
            respuesta = self.client.get(URL, {"descargar": "xlsx"})
        self.assertEqual(respuesta["Content-Disposition"],
                         'attachment; filename="indicadores_proyectos_regalias_20261205_141800.xlsx"')

    def test_los_demas_reportes_siguen_solo_con_la_fecha(self):
        respuesta = self.client.get(reverse("admin:siifweb_proyecto_reporte_regalias_fisico"), {"descargar": "xlsx"})
        self.assertRegex(respuesta["Content-Disposition"], r'filename="seguimiento_fisico_regalias_\d{8}\.xlsx"$')

    def test_los_datos_del_proyecto_y_del_indicador(self):
        fila = next(f for f in self.filas() if f["Código Indicador"] == "2402114" and f["BPIN"] == self.proyecto.bpin)
        self.assertEqual(fila["Nombre del Proyecto"], self.proyecto.nombre)
        self.assertEqual(fila["Entidad o Secretaría"], "Secretaría de Infraestructura")
        self.assertEqual(fila["Producto"], self.via.producto.nombre)
        self.assertEqual(fila["Indicador"], "Vía urbana mejorada")
        self.assertIsNone(next(f for f in self.filas() if f["BPIN"] == self.otro.bpin)["Entidad o Secretaría"])

    def test_el_proyecto_sin_indicadores_sale_en_una_fila_sin_indicador(self):
        """Pedido del usuario (6/12/2026): para revisar que proyectos no tienen indicadores programados."""
        sin = proyecto("2025000050003", nombre="Sin indicadores", dependencia=self.secretaria)
        filas = [f for f in self.filas() if f["BPIN"] == sin.bpin]
        self.assertEqual(len(filas), 1)
        self.assertEqual((filas[0]["Nombre del Proyecto"], filas[0]["Entidad o Secretaría"]),
                         ("Sin indicadores", "Secretaría de Infraestructura"))
        self.assertEqual({k: v for k, v in filas[0].items() if v is not None},
                         {"BPIN": sin.bpin, "Nombre del Proyecto": "Sin indicadores",
                          "Entidad o Secretaría": "Secretaría de Infraestructura"})
        # Va en su lugar por BPIN, despues de los dos proyectos con indicadores
        self.assertEqual([f["BPIN"] for f in self.filas()][-1], sin.bpin)

    def test_los_filtros_tambien_traen_a_los_que_no_tienen_indicadores(self):
        sin = proyecto("2025000050003", nombre="Sin indicadores", dependencia=self.secretaria)
        self.assertEqual({f["BPIN"] for f in self.filas(entidad=self.secretaria.pk)}, {self.proyecto.bpin, sin.bpin})
        self.assertEqual([f["BPIN"] for f in self.filas(bpin=sin.bpin)], [sin.bpin])

    def test_las_consultas_no_crecen_con_los_proyectos(self):
        for n in range(5):
            programar(proyecto(f"20250000501{n:02d}"), 2026, self.via, "3")
        from regalias.reporte_indicadores import construir
        with self.assertNumQueries(4):      # los proyectos, sus municipios, sus indicadores y las metas PDD de estos
            filas = construir(["departamento"])
        self.assertEqual(len(filas), 8)

    def test_la_entidad_y_la_entidad_ejecutora_cada_una_en_su_columna(self):
        """Pedido del usuario (6/12/2026): antes iban juntas en Responsable, con la ejecutora cuando faltaba
        la secretaria."""
        corozal = EntidadEjecutora.objects.create(nombre="Municipio de Corozal")
        municipal = proyecto("2025000050009", MUNICIPIO, entidad_ejecutora=corozal)
        programar(municipal, 2026, self.via, "5")
        con_las_dos = proyecto("2025000050008", dependencia=self.secretaria, entidad_ejecutora=corozal)
        filas = {f["BPIN"]: f for f in self.filas()}
        self.assertEqual((filas[municipal.bpin]["Entidad o Secretaría"], filas[municipal.bpin]["Entidad Ejecutora"]),
                         (None, "Municipio de Corozal"))
        self.assertEqual((filas[con_las_dos.bpin]["Entidad o Secretaría"],
                          filas[con_las_dos.bpin]["Entidad Ejecutora"]),
                         ("Secretaría de Infraestructura", "Municipio de Corozal"))

    def test_los_municipios_separados_por_coma(self):
        """Pedido del usuario (11/12/2026): por nombre, en cada fila del proyecto; vacio si no tiene."""
        self.proyecto.municipios.set([Municipio.objects.get_or_create(nombre=n)[0] for n in ("Sincelejo", "Corozal")])
        municipios = {(f["BPIN"], f["Código Indicador"]): f["Municipios"] for f in self.filas()}
        self.assertEqual(municipios, {("2025000050001", "2402041"): "Corozal, Sincelejo",
                                      ("2025000050001", "2402114"): "Corozal, Sincelejo",
                                      ("2025000050002", "2402114"): None})

    def test_los_filtros(self):
        self.assertEqual({f["BPIN"] for f in self.filas(bpin=self.otro.bpin)}, {self.otro.bpin})
        self.assertEqual({f["BPIN"] for f in self.filas(entidad=self.secretaria.pk)}, {self.proyecto.bpin})
        self.assertEqual({f["BPIN"] for f in self.filas(nombre="50002")}, {self.otro.bpin})

    def test_sale_en_el_indice_y_su_pagina_abre(self):
        self.assertContains(self.client.get(reverse("admin:siifweb_proyecto_reportes")), URL)
        respuesta = self.client.get(URL)
        self.assertContains(respuesta, "Indicadores proyectos regalías")
        self.assertEqual([f["etiqueta"] for f in respuesta.context["filtros"]],
                         ["Clasificación", "Entidad o secretaría", "BPIN", "Nombre del proyecto"])


class SoloLoQueElUsuarioVe(ConElRol):
    def entrar_con(self, *codenames):
        u = get_user_model().objects.create_user("solo", "solo@sucre.gov.co", "clave", is_staff=True)
        u.user_permissions.add(*Permission.objects.filter(content_type__app_label="regalias", codename__in=codenames))
        self.client.force_login(u)

    def test_sin_el_permiso_de_los_indicadores_programados_no_hay_reporte(self):
        self.entrar_con("view_proyectodepartamento", "view_seguimientofisicoregalias")
        self.assertEqual(self.client.get(URL).status_code, 403)

    def test_quien_ve_solo_municipios_no_recibe_los_del_departamento(self):
        municipal = proyecto("2025000050009", MUNICIPIO)
        programar(municipal, 2026, self.via, "5")
        self.entrar_con("view_proyectomunicipio", "view_programacionindicadorregalias")
        respuesta = self.client.get(URL, {"descargar": "xlsx"})
        filas = list(load_workbook(io.BytesIO(respuesta.content)).active.iter_rows(min_row=2, values_only=True))
        self.assertEqual({f[0] for f in filas}, {municipal.bpin})
        self.assertEqual(filas[0][ENCABEZADOS.index("Meta Total del Indicador")], 5)
