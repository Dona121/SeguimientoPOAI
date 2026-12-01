"""La programacion de los proyectos de regalias (fase 6) y lo que llena en el proyecto.

La pantalla es la de SIIFWEB: financiera por entidad aportante y fuente (sin producto desde el
30/11/2026: el equipo determino que no hace falta) y fisica por indicador. Las fuentes son el
listado unico de siifweb.Fuente (29/11/2026). Al guardar, el proyecto toma sus fuentes, sus valores
por clasificacion, su total y su indicador MGA, y el cambio queda en el historial con el usuario.
"""
from decimal import Decimal
from importlib import import_module

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from siifweb.models import EntidadAportante, Fuente, IndicadorCatalogo, ProductoCatalogo

from regalias import programacion, servicios
from regalias.models import CambioProyectoRegalias, ProgramacionFinancieraRegalias, ProgramacionFisicaRegalias

from .fabricas import DEPARTAMENTO, proyecto, usuario_de

C = Fuente.ClasificacionRegalias


def fuente_regalias(nombre, clasificacion):
    return Fuente.objects.create(nombre=nombre, tipo=Fuente.Tipo.REGALIAS, clasificacion_regalias=clasificacion)


def producto_piip(codigo, nombre=None):
    return ProductoCatalogo.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre or f"Producto {codigo}"})[0]


def indicador_piip(codigo, producto, nombre=None):
    return IndicadorCatalogo.objects.get_or_create(codigo=codigo, defaults={
        "producto": producto, "nombre": nombre or f"Indicador {codigo}"})[0]


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de("Regalías", "regalias")
        cls.regional = fuente_regalias("SGR - Asignación para la inversión regional 60%", C.SGR)
        cls.nacion = fuente_regalias("Presupuesto General de la Nación", C.NACION)
        cls.propios = fuente_regalias("Recursos propios", C.OTROS)
        cls.via = producto_piip("9990101", "Vía terciaria construida")
        cls.puente = producto_piip("9990102", "Puente construido")
        cls.km = indicador_piip("999010100", cls.via, "Vía terciaria construida, con obras")
        cls.puentes = indicador_piip("999010200", cls.puente, "Puentes construidos")
        cls.entidad = EntidadAportante.objects.create(nombre="Departamento de Sucre")
        cls.municipio = EntidadAportante.objects.create(nombre="Municipio de Coveñas")

    def setUp(self):
        self.proy = proyecto("2025000020001", DEPARTAMENTO)
        self.client.force_login(self.usuario)

    def url(self, nombre):
        return reverse(f"admin:regalias_proyectodepartamento_{nombre}", args=(self.proy.pk,))

    def guardar_financiera(self, valores, vigencia=2026, entidad=None):
        """valores: {fuente: texto}, todo de la `entidad` (la de la prueba si no se dice; 0, sin
        entidad)."""
        e = self.entidad.pk if entidad is None else (entidad.pk if entidad else programacion.SIN_ENTIDAD)
        datos = {"panel": "financiera", "vigencias": [vigencia], f"entidades-{vigencia}": [e],
                 f"fuentes-{vigencia}-{e}": sorted(f.pk for f in valores)}
        datos.update({f"v-{vigencia}-{e}-{f.pk}": texto for f, texto in valores.items()})
        return self.client.post(self.url("pf_guardar"), datos)

    def guardar_fisica(self, valores, vigencia=2026):
        datos = {"panel": "fisica", "vigencias": [vigencia], f"indicadores-{vigencia}": [i.pk for i in valores]}
        datos.update({f"v-{vigencia}-{i.pk}": texto for i, texto in valores.items()})
        return self.client.post(self.url("pf_guardar"), datos)


class PestanaFinanciera(Base):
    def test_la_pantalla_abre_con_sus_dos_pestanas(self):
        respuesta = self.client.get(self.url("programacion"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([c for c, _ in respuesta.context["paneles"]], ["financiera", "fisica"])
        self.assertTrue(respuesta.context["editable"])

    def test_guardar_llena_fuentes_valores_y_total_del_proyecto_con_historial(self):
        respuesta = self.guardar_financiera({self.regional: "1500000.5", self.nacion: "200", self.propios: "300"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Guardado: 3 nuevos.")
        self.proy.refresh_from_db()
        self.assertEqual((self.proy.valor_sgr, self.proy.valor_nacion, self.proy.valor_otros,
                          self.proy.valor_otras_no_suifp, self.proy.valor_total),
                         (Decimal("1500000.5"), Decimal("200"), Decimal("300"), Decimal("0"), Decimal("1500500.5")))
        self.assertEqual(self.proy.fuentes, "Presupuesto General de la Nación, Recursos propios, "
                                            "SGR - Asignación para la inversión regional 60%")
        cambio = self.proy.cambios.get(campo="Valor total del proyecto")
        self.assertEqual((cambio.valor_nuevo, cambio.usuario, cambio.origen),
                         ("1500500.5", self.usuario, CambioProyectoRegalias.Origen.PROGRAMACION))

    def test_vacio_o_cero_borra_y_el_proyecto_queda_sin_valores(self):
        self.guardar_financiera({self.regional: "100"})
        self.guardar_financiera({self.regional: "0"})
        self.assertFalse(ProgramacionFinancieraRegalias.objects.exists())
        self.proy.refresh_from_db()
        self.assertEqual((self.proy.valor_total, self.proy.valor_sgr, self.proy.fuentes), (None, None, ""))

    def test_una_casilla_con_error_no_guarda_nada(self):
        respuesta = self.guardar_financiera({self.regional: "100", self.nacion: "abc"})
        self.assertContains(respuesta, "1 casilla con error")
        self.assertFalse(ProgramacionFinancieraRegalias.objects.exists())

    def test_la_financiera_no_va_por_producto(self):
        """Decision del equipo (30/11/2026): una casilla por fuente, sin columnas de producto."""
        self.assertFalse(programacion.con_producto(self.proy))
        self.guardar_financiera({self.regional: "100"})
        respuesta = self.client.get(self.url("programacion"))
        nombre = f"v-2026-{self.entidad.pk}-{self.regional.pk}"
        self.assertContains(respuesta, f'name="{nombre}" id="pf-{nombre}" value="100"')
        self.assertContains(respuesta, "Valor 2026")
        self.assertNotContains(respuesta, "tipo=producto")
        self.assertNotContains(respuesta, "Total producto")
        # ni la ventana de productos ni agregar uno
        self.assertEqual(self.client.get(self.url("pf_elegir"), {"panel": "financiera", "tipo": "producto",
                                                                 "en": 2026, "vigencias": [2026]}).status_code, 400)
        respuesta = self.client.get(self.url("pf_matriz"), {"panel": "financiera", "vigencias": [2026],
                                                            "en": 2026, "agregar_producto": self.via.pk})
        bloque = respuesta.context["m"]["bloques"][0]
        self.assertEqual((bloque["productos"], [c["producto"] for c in bloque["columnas"]]), ([], [None]))


class PestanaFisica(Base):
    """Sin producto en la financiera, las dos pestanas no se cruzan: ni espejo ni aviso de descuadre."""

    def test_guardar_la_fisica_llena_el_indicador_mga(self):
        self.guardar_fisica({self.km: "12.5", self.puentes: "2"})
        self.proy.refresh_from_db()
        self.assertEqual(self.proy.indicadores_mga, "999010100 - Vía terciaria construida, con obras; "
                                                    "999010200 - Puentes construidos")
        self.assertEqual(ProgramacionFisicaRegalias.objects.count(), 2)

    def test_una_vigencia_nueva_de_la_financiera_no_trae_nada_de_la_fisica(self):
        """Al agregar una vigencia: la pantalla ya no abre con el anio en curso."""
        self.guardar_fisica({self.km: "10"})
        self.assertEqual(programacion.matriz(self.proy)["bloques"], [])
        estado = programacion.cambiar_estado({}, {"agregar_vigencia": "2026"}, self.proy)
        bloque = programacion.matriz(self.proy, estado)["bloques"][0]
        self.assertEqual((bloque["productos"], bloque["grupos"]), ([], []))

    def test_sin_aviso_de_descuadre(self):
        respuesta = self.guardar_financiera({self.regional: "100"})
        self.assertNotContains(respuesta, "No coincide")
        respuesta = self.guardar_fisica({self.puentes: "1"})
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        self.assertNotContains(respuesta, "no coinciden")
        self.assertNotContains(respuesta, "No coincide")
        self.assertEqual((programacion.descuadres(self.proy), programacion.mensaje_descuadre(self.proy)), ({}, ""))

    def test_las_vigencias_de_las_dos_pestanas_no_tienen_que_coincidir(self):
        """El caso real: fuentes programadas en 2025 y 2027 y la meta fisica en 2026."""
        for vigencia, valor in ((2025, 100), (2027, 200)):
            ProgramacionFinancieraRegalias.objects.create(proyecto=self.proy, vigencia=vigencia, fuente=self.regional,
                                                          valor=valor, entidad_aportante=self.entidad)
        respuesta = self.guardar_fisica({self.km: "10"}, vigencia=2026)
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        self.assertNotContains(respuesta, "no coinciden")
        self.assertNotContains(respuesta, "No coincide")
        self.assertEqual(programacion.descuadres(self.proy), {})
        # cada pestana con sus propias vigencias
        self.assertEqual(sorted(programacion.estado_guardado(self.proy)), [2025, 2027])
        self.assertEqual(sorted(programacion.estado_guardado(self.proy, fisica=True)), [2026])
        self.proy.refresh_from_db()
        self.assertEqual((self.proy.valor_sgr, self.proy.valor_total), (Decimal(300), Decimal(300)))

    def test_la_ventana_de_indicadores_no_marca_nada(self):
        self.guardar_financiera({self.regional: "100"}, vigencia=2025)
        respuesta = self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "indicador", "en": 2026,
                                                            "vigencias": [2026], "q": "99901"})
        lista = respuesta.context["lista"]
        self.assertTrue({self.km.pk, self.puentes.pk} <= {x[0] for x in lista})
        self.assertFalse(any(x[3] for x in lista))


class PorEntidadAportante(Base):
    """La financiera es la combinacion proyecto, vigencia, entidad aportante y fuente."""

    def test_dos_entidades_en_la_misma_fuente(self):
        e1, e2 = self.entidad.pk, self.municipio.pk
        datos = {"panel": "financiera", "vigencias": [2026], "entidades-2026": [e1, e2],
                 f"fuentes-2026-{e1}": [self.regional.pk], f"fuentes-2026-{e2}": [self.regional.pk],
                 f"v-2026-{e1}-{self.regional.pk}": "100", f"v-2026-{e2}-{self.regional.pk}": "40"}
        respuesta = self.client.post(self.url("pf_guardar"), datos)
        self.assertContains(respuesta, "Guardado: 2 nuevos.")
        self.assertContains(respuesta, "<b>Municipio de Coveñas</b>")
        self.proy.refresh_from_db()
        self.assertEqual((self.proy.valor_sgr, self.proy.valor_total), (Decimal(140), Decimal(140)))
        self.assertEqual(self.proy.fuentes, "SGR - Asignación para la inversión regional 60%")

    def test_lo_programado_sin_entidad_no_se_guarda_hasta_asignarla(self):
        ProgramacionFinancieraRegalias.objects.create(proyecto=self.proy, vigencia=2026, fuente=self.regional, valor=100)
        respuesta = self.client.get(self.url("programacion"))
        self.assertContains(respuesta, "Sin entidad aportante")
        self.assertContains(respuesta, "Hay valores sin entidad aportante en 2026")
        respuesta = self.guardar_financiera({self.regional: "100"}, entidad=0)
        self.assertContains(respuesta, "Asigne la entidad aportante antes de guardar.")
        sin = f"v-2026-0-{self.regional.pk}"
        respuesta = self.client.get(self.url("pf_matriz"), {
            "panel": "financiera", "vigencias": [2026], "entidades-2026": [0], "fuentes-2026-0": [self.regional.pk],
            sin: "100", "en": 2026, "asignar_entidad": self.municipio.pk})
        con = f"v-2026-{self.municipio.pk}-{self.regional.pk}"
        self.assertContains(respuesta, f'name="{con}" id="pf-{con}" value="100"')
        self.assertContains(self.guardar_financiera({self.regional: "100"}, entidad=self.municipio),
                            "Guardado: 1 nuevos, 1 borrados.")
        self.assertEqual(ProgramacionFinancieraRegalias.objects.get().entidad_aportante, self.municipio)

    def test_la_fuente_se_agrega_a_una_entidad(self):
        base = {"panel": "financiera", "vigencias": [2026], "entidades-2026": [self.entidad.pk]}
        respuesta = self.client.get(self.url("pf_elegir"), {**base, "tipo": "fuente", "en": 2026,
                                                            "entidad": self.entidad.pk})
        self.assertContains(respuesta, f"Agregar una fuente de Departamento de Sucre a 2026")
        self.assertEqual(self.client.get(self.url("pf_elegir"), {**base, "tipo": "fuente", "en": 2026}).status_code, 400)
        respuesta = self.client.get(self.url("pf_matriz"), {**base, "en": 2026, "entidad": self.entidad.pk,
                                                            "agregar_fuente": self.nacion.pk})
        self.assertContains(respuesta, f'name="v-2026-{self.entidad.pk}-{self.nacion.pk}"')


class ValoresYListas(Base):
    def test_valores_por_clasificacion(self):
        otra = fuente_regalias("Cooperación", C.NO_SUIFP)
        for fuente, valor in ((self.regional, 10), (self.regional, 5), (otra, 7)):
            ProgramacionFinancieraRegalias.objects.create(proyecto=self.proy, vigencia=2025 if valor == 5 else 2026,
                                                          fuente=fuente, valor=valor)
        valores = servicios.valores_de_programacion(self.proy)
        self.assertEqual((valores["valor_sgr"], valores["valor_otras_no_suifp"], valores["valor_total"]),
                         (Decimal(15), Decimal(7), Decimal(22)))

    def test_las_fuentes_siifweb_suman_en_otros_y_las_de_otro_tipo_en_no_suifp(self):
        """Decision del usuario (29/11/2026): la de regalias, en su clasificacion; la SIIFWEB, en Valor
        otros, y la de otro tipo, en Valor otras fuentes no SUIFP."""
        icld = Fuente.objects.create(codigo="17", nombre="Ingresos corrientes de libre destinación")
        cooperacion = Fuente.objects.create(nombre="Cooperación internacional", tipo=Fuente.Tipo.OTRA)
        for fuente, valor in ((self.regional, 10), (self.nacion, 4), (self.propios, 3), (icld, 20), (cooperacion, 6)):
            ProgramacionFinancieraRegalias.objects.create(proyecto=self.proy, vigencia=2026, fuente=fuente, valor=valor)
        valores = servicios.valores_de_programacion(self.proy)
        self.assertEqual([valores[c] for c in ("valor_sgr", "valor_nacion", "valor_otros", "valor_otras_no_suifp",
                                               "valor_total")],
                         [Decimal(10), Decimal(4), Decimal(23), Decimal(6), Decimal(43)])

    def test_las_listas_de_programacion_son_de_consulta(self):
        self.guardar_financiera({self.regional: "100"})
        fila = ProgramacionFinancieraRegalias.objects.get()
        self.assertEqual(self.client.get(reverse("admin:regalias_programacionfinancieraregalias_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:regalias_programacionfinancieraregalias_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:regalias_programacionfinancieraregalias_delete",
                                                 args=(fila.pk,))).status_code, 403)

    def test_el_buscador_ofrece_todas_las_fuentes_primero_las_de_regalias(self):
        icld = Fuente.objects.create(codigo="17", nombre="Ingresos corrientes de libre destinación")
        cooperacion = Fuente.objects.create(nombre="Cooperación internacional", tipo=Fuente.Tipo.OTRA)
        lista = programacion.opciones("fuente")["lista"]
        self.assertEqual([x[0] for x in lista],
                         [self.nacion.pk, self.propios.pk, self.regional.pk, icld.pk, cooperacion.pk])
        self.assertEqual([x[1] for x in lista], ["Nación", "Otros", "SGR", "17", "Otra"])
        self.assertEqual([x[0] for x in programacion.opciones("fuente", "17")["lista"]], [icld.pk])


class ElBuscadorDiceLaVersion(Base):
    """El catalogo PIIP trae todas las versiones del catalogo MGA (29/11/2026): el buscador las
    ofrece todas y dice en cuales esta cada indicador (los productos, en SIIFWEB)."""

    def test_indicadores_con_sus_versiones(self):
        from siifweb.models import IndicadorCatalogo
        indicador = IndicadorCatalogo.objects.get(codigo="410402000")
        esperado = ", ".join(str(a) for a in sorted({v.fecha.year for v in indicador.versiones.all()}))
        respuesta = self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "indicador", "en": 2026,
                                                            "vigencias": [2026], "q": "410402000"})
        fila = next(x for x in respuesta.context["lista"] if x[1] == "410402000")
        self.assertEqual(fila[4], esperado)
        self.assertContains(respuesta, f"Versiones {esperado}")

    def test_tambien_los_que_solo_estan_en_2021(self):
        from django.db.models import Count
        from siifweb.models import IndicadorCatalogo
        viejo = (IndicadorCatalogo.objects.annotate(n=Count("versiones"))
                 .filter(n=1, versiones__nombre="Julio de 2021").first())
        respuesta = self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "indicador", "en": 2026,
                                                            "vigencias": [2026], "q": viejo.codigo})
        self.assertEqual([x[4] for x in respuesta.context["lista"] if x[1] == viejo.codigo], ["2021"])


class LaMigracionSumaPorFuente(SimpleTestCase):
    """0017 (30/11/2026): lo que una fuente tenia en varios productos queda en una fila con la suma."""

    def test_suma_por_proyecto_vigencia_entidad_y_fuente(self):
        sumar_por_fuente = import_module("regalias.migrations.0017_datos_financiera_suma_por_fuente").sumar_por_fuente
        filas = [(3, 1, 2026, 7, 40, Decimal("749759991.87")),      # el caso de 2020000020058 en produccion
                 (1, 1, 2026, 7, 40, Decimal("13462214211.83")),
                 (2, 1, 2026, 7, 40, Decimal("313837831.30")),
                 (4, 1, 2025, 7, 40, Decimal(5)),                   # otra vigencia: no se toca
                 (5, 1, 2026, 8, 40, Decimal(6)),                   # otra entidad: no se toca
                 (6, 1, 2026, None, 41, Decimal(1)),                # sin entidad tambien se suma
                 (7, 1, 2026, None, 41, Decimal(2))]
        queda, borrar = sumar_por_fuente(filas)
        self.assertEqual(queda, {1: Decimal("14525812035.00"), 6: Decimal(3)})
        self.assertEqual(borrar, [2, 3, 7])
