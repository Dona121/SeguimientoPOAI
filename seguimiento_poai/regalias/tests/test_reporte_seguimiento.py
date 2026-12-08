"""El reporte Seguimiento fisico de regalias de la pagina Reportes (pedido del usuario, 2/12/2026): por
indicador programado y vigencia, la meta y cada avance reportado sobre ella; en Excel sin formato propio."""
import io
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from openpyxl import load_workbook

from regalias.models import EntidadEjecutora, ProgramacionIndicadorRegalias
from regalias.reporte_seguimiento import COLUMNAS
from siifweb.models import DependenciaResponsable, MedidoATravesDe, MetaIndicador

from .fabricas import MUNICIPIO, proyecto
from .test_seguimiento_fisico import ConElRol, programar, seguimiento

URL = reverse("admin:siifweb_proyecto_reporte_regalias_fisico")
ENCABEZADOS = ["BPIN", "Entidad o Secretaría", "Entidad Ejecutora", "Nombre del Proyecto", "Código Producto",
               "Producto", "UMP",
               "Código Indicador", "Indicador", "UMI", "Tipo de Indicador", "Indicador de la Formulación",
               "Tipo de Acumulación", "Código Meta PDD",
               "Vigencia Programada",
               "Meta Vigencia", "Vigencia Reportada", "Mes Reportado", "Número Mes Reportado", "Avance Ejecutado"]


class ElReporte(ConElRol):
    def setUp(self):
        super().setUp()
        seguimiento(self.proyecto, 2026, 3, {self.via: "3"})
        seguimiento(self.proyecto, 2026, 10, {self.via: "12.5"})
        seguimiento(self.proyecto, 2026, 2, {self.via: "8"}, programada=2025)
        self.via.principal = True
        self.via.save()
        producto = self.via.producto
        producto.medido_a_traves_de = MedidoATravesDe.objects.create(nombre="Vía mejorada")
        producto.save()

    def filas(self, **parametros):
        respuesta = self.client.get(URL, {"descargar": "xlsx", **parametros})
        self.assertEqual(respuesta.status_code, 200)
        hoja = load_workbook(io.BytesIO(respuesta.content)).active
        self.assertEqual(len(hoja.tables), 0)            # rango, sin formato de tabla (2/12/2026)
        self.assertEqual(hoja.title, "Seguimiento físico")
        filas = list(hoja.iter_rows(values_only=True))
        self.assertEqual(list(filas[0]), ENCABEZADOS)
        return [dict(zip(ENCABEZADOS, f)) for f in filas[1:] if any(v is not None for v in f)]

    def test_las_columnas_en_el_orden_pedido(self):
        self.assertEqual([c[1] for c in COLUMNAS], ENCABEZADOS)

    def test_una_fila_por_reporte_y_una_vacia_si_no_hay(self):
        filas = [f for f in self.filas() if f["BPIN"] == self.proyecto.bpin]
        resumen = [(f["Código Indicador"], f["Vigencia Programada"], f["Meta Vigencia"], f["Vigencia Reportada"],
                    f["Mes Reportado"], f["Número Mes Reportado"], f["Avance Ejecutado"]) for f in filas]
        self.assertEqual(resumen, [
            ("2402041", 2026, 2, None, None, None, None),         # programado y sin reportes
            ("2402114", 2025, 8, 2026, "Febrero", 2, 8),         # reportado en 2026 sobre lo de 2025
            ("2402114", 2026, 20, 2026, "Marzo", 3, 3),
            ("2402114", 2026, 20, 2026, "Octubre", 10, 12.5),
        ])

    def test_los_datos_del_producto_y_del_indicador(self):
        fila = next(f for f in self.filas() if f["Código Indicador"] == "2402114")
        self.assertEqual(fila["Código Producto"], "2402114")
        self.assertEqual(fila["UMP"], "Vía mejorada")
        self.assertEqual(fila["UMI"], "Kilómetros")
        self.assertEqual(fila["Tipo de Indicador"], "Principal")
        self.assertEqual(next(f for f in self.filas() if f["Código Indicador"] == "2402041")["Tipo de Indicador"],
                         "Secundario")

    def test_la_entidad_y_la_entidad_ejecutora_cada_una_en_su_columna(self):
        """Pedido del usuario (6/12/2026): antes la ejecutora iba en Entidad o Secretaría cuando esta faltaba."""
        corozal = EntidadEjecutora.objects.create(nombre="Municipio de Corozal")
        municipal = proyecto("2025000050009", MUNICIPIO, entidad_ejecutora=corozal)
        programar(municipal, 2026, self.via, "5")
        secretaria = DependenciaResponsable.objects.get_or_create(nombre="Secretaría de Infraestructura")[0]
        type(self.proyecto).objects.filter(pk=self.proyecto.pk).update(dependencia=secretaria, entidad_ejecutora=corozal)
        filas = {f["BPIN"]: f for f in self.filas()}
        self.assertEqual((filas[municipal.bpin]["Entidad o Secretaría"], filas[municipal.bpin]["Entidad Ejecutora"]),
                         (None, "Municipio de Corozal"))
        self.assertEqual((filas[self.proyecto.bpin]["Entidad o Secretaría"],
                          filas[self.proyecto.bpin]["Entidad Ejecutora"]),
                         ("Secretaría de Infraestructura", "Municipio de Corozal"))

    def test_el_codigo_de_la_meta_pdd_del_indicador(self):
        """Pedido del usuario (7/12/2026): en las filas programadas y en las de avances sin programacion."""
        meta = MetaIndicador.objects.exclude(codigo=None).order_by("pk").first()
        ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proyecto, indicador=self.puente).update(meta_pdd=meta)
        seguimiento(self.proyecto, 2026, 5, {self.puente: "1"}, programada=2025)   # puente no esta en 2025
        filas = [f for f in self.filas() if f["BPIN"] == self.proyecto.bpin]
        self.assertEqual({f["Código Meta PDD"] for f in filas if f["Código Indicador"] == "2402041"}, {meta.codigo})
        self.assertTrue(any(f["Vigencia Programada"] == 2025 and f["Código Indicador"] == "2402041" for f in filas))
        self.assertEqual({f["Código Meta PDD"] for f in filas if f["Código Indicador"] == "2402114"}, {None})

    def test_si_el_proyecto_se_formulo_con_el_indicador(self):
        """Pedido del usuario (8/12/2026): tambien en las filas de avances sin programacion."""
        ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proyecto, indicador=self.puente).update(formulado=False)
        seguimiento(self.proyecto, 2026, 5, {self.puente: "1"}, programada=2025)   # puente no esta en 2025
        filas = [f for f in self.filas() if f["BPIN"] == self.proyecto.bpin]
        self.assertEqual({f["Indicador de la Formulación"] for f in filas if f["Código Indicador"] == "2402041"}, {"No"})
        self.assertTrue(any(f["Vigencia Programada"] == 2025 and f["Código Indicador"] == "2402041" for f in filas))
        self.assertEqual({f["Indicador de la Formulación"] for f in filas if f["Código Indicador"] == "2402114"}, {"Sí"})

    def test_un_avance_sin_programacion_no_se_pierde(self):
        seguimiento(self.proyecto, 2026, 5, {self.puente: "1"}, programada=2025)   # puente no esta en 2025
        fila = next(f for f in self.filas() if f["Código Indicador"] == "2402041" and f["Vigencia Programada"] == 2025)
        self.assertIsNone(fila["Meta Vigencia"])
        self.assertEqual((fila["Mes Reportado"], fila["Avance Ejecutado"]), ("Mayo", 1))
        # El tipo de acumulacion sale del indicador programado en el proyecto (en 2026)
        self.assertEqual(fila["Tipo de Acumulación"], "Acumulativo")

    def test_una_vigencia_en_cero_sale_con_meta_cero_y_su_avance(self):
        """A una vigencia en cero tambien se le reporta avance (5/12/2026): sale con meta 0 y lo reportado."""
        ProgramacionIndicadorRegalias.objects.get(proyecto=self.proyecto, indicador=self.puente).vigencias.create(
            vigencia=2027, valor=0)
        seguimiento(self.proyecto, 2027, 4, {self.puente: "1"}, programada=2027)
        fila = next(f for f in self.filas() if f["BPIN"] == self.proyecto.bpin and f["Vigencia Programada"] == 2027)
        self.assertEqual((fila["Código Indicador"], fila["Meta Vigencia"], fila["Mes Reportado"], fila["Avance Ejecutado"]),
                         ("2402041", 0, "Abril", 1))

    def test_el_tipo_de_acumulacion_del_indicador(self):
        """Pedido del usuario (5/12/2026): Acumulativo o No acumulativo, el del indicador programado."""
        ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proyecto, indicador=self.puente).update(acumula=False)
        tipos = {(f["Código Indicador"], f["Vigencia Programada"]): f["Tipo de Acumulación"]
                 for f in self.filas() if f["BPIN"] == self.proyecto.bpin}
        self.assertEqual(tipos, {("2402041", 2026): "No acumulativo", ("2402114", 2025): "Acumulativo",
                                 ("2402114", 2026): "Acumulativo"})

    def test_los_filtros(self):
        self.assertEqual({f["Vigencia Programada"] for f in self.filas(vigencia=2025)}, {2025})
        # Sin vigencia programada elegida, todas (pedido del usuario, 2/12/2026)
        self.assertEqual({f["Vigencia Programada"] for f in self.filas()}, {2025, 2026})
        self.assertEqual({f["Vigencia Programada"] for f in self.filas(vigencia=[2025, 2026])}, {2025, 2026})
        self.assertEqual({f["BPIN"] for f in self.filas(bpin=self.otro.bpin)}, {self.otro.bpin})

    def test_sale_en_el_indice_y_su_pagina_abre(self):
        self.assertContains(self.client.get(reverse("admin:siifweb_proyecto_reportes")), URL)
        self.assertContains(self.client.get(URL), "Vigencia programada")

    def test_el_filtro_ofrece_todas_las_vigencias(self):
        """No solo las ya programadas (2/12/2026): desde 2010 hasta once años despues del año en curso
        (antes tres; el usuario lo extendio el 4/12/2026)."""
        from django.utils import timezone
        filtro = next(f for f in self.client.get(URL).context["filtros"] if f["tipo"] == "vigencias")
        self.assertEqual(filtro["opciones"], list(range(2010, timezone.localdate().year + 12)))
        self.assertIn(2032, filtro["opciones"])     # el proyecto con meta fisica en 2032


class SoloLoQueElUsuarioVe(ConElRol):
    def entrar_con(self, *codenames):
        u = get_user_model().objects.create_user("solo", "solo@sucre.gov.co", "clave", is_staff=True)
        u.user_permissions.add(*Permission.objects.filter(content_type__app_label="regalias", codename__in=codenames))
        self.client.force_login(u)

    def test_sin_el_permiso_del_seguimiento_no_hay_reporte(self):
        self.entrar_con("view_proyectodepartamento")
        self.assertEqual(self.client.get(URL).status_code, 403)

    def test_quien_ve_solo_municipios_no_recibe_los_del_departamento(self):
        municipal = proyecto("2025000050009", MUNICIPIO)
        programar(municipal, 2026, self.via, "5")
        self.entrar_con("view_proyectomunicipio", "view_seguimientofisicoregalias")
        respuesta = self.client.get(URL, {"descargar": "xlsx"})
        filas = list(load_workbook(io.BytesIO(respuesta.content)).active.iter_rows(min_row=2, values_only=True))
        self.assertEqual({f[0] for f in filas}, {municipal.bpin})
        meta = ENCABEZADOS.index("Meta Vigencia")
        self.assertEqual(filas[0][meta], 5)
        self.assertIsInstance(filas[0][meta], (int, float, Decimal))
