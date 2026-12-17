"""La programacion de los proyectos de regalias (fase 6) y lo que llena en el proyecto.

La pantalla es la de SIIFWEB: financiera por entidad aportante y fuente (sin producto desde el
30/11/2026: el equipo determino que no hace falta) y fisica por indicador. Las fuentes son el
listado unico de siifweb.Fuente (29/11/2026). Al guardar, el proyecto toma sus fuentes, sus valores
por clasificacion, su total y su indicador MGA, y el cambio queda en el historial con el usuario.
"""
from decimal import Decimal
from importlib import import_module
from unittest import mock

from django.db.models import ProtectedError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from siifweb import programacion_fisica
from siifweb.models import EntidadAportante, Fuente, IndicadorCatalogo, MetaIndicador, ProductoCatalogo

from regalias import programacion, servicios
from regalias.models import (AvanceIndicadorRegalias, CambioProyectoRegalias, MetaPDDIndicadorRegalias,
                             ProgramacionFinancieraRegalias, ProgramacionFisicaRegalias, ProgramacionIndicadorRegalias,
                             SeguimientoFisicoRegalias)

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

    def guardar_fisica(self, valores, vigencia=2026, metas=None):
        """valores: {indicador: texto} de la vigencia. metas: {indicador: (acumula, meta total)}; si no se
        dicen, cada indicador acumula y su meta es su valor (una sola vigencia: cuadra). Todos de la formulacion."""
        metas = metas if metas is not None else {i: ("1", texto) for i, texto in valores.items()}
        datos = {"panel": "fisica", "vigencias": [vigencia], "indicadores": [i.pk for i in valores]}
        datos.update({f"v-{vigencia}-{i.pk}": texto for i, texto in valores.items()})
        for i, (acumula, meta) in metas.items():
            datos.update({f"acumula-{i.pk}": acumula, f"formulado-{i.pk}": "1", f"meta-{i.pk}": meta})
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
        self.assertEqual(programacion.vigencias_de(programacion.estado_guardado(self.proy, fisica=True)), [2026])
        self.proy.refresh_from_db()
        self.assertEqual((self.proy.valor_sgr, self.proy.valor_total), (Decimal(300), Decimal(300)))

    def test_el_encabezado_con_el_nombre_completo_y_sin_lo_de_cada_vigencia(self):
        """Pedido del usuario (5/12/2026): el nombre sin cortar y el valor programado sin el detalle por vigencia."""
        self.proy.nombre = "Construcción " + "de la vía terciaria del municipio " * 6 + "fin del nombre"
        self.proy.save()
        self.guardar_financiera({self.regional: "100"}, vigencia=2025)
        respuesta = self.client.get(self.url("programacion"))
        self.assertContains(respuesta, f"<h2>{self.proy.bpin} - {self.proy.nombre}</h2>")
        self.assertContains(respuesta, "Valor programado (guardado)")
        self.assertNotContains(respuesta, "(2025: ")

    def test_la_ventana_de_indicadores_no_marca_nada(self):
        """Los indicadores se agregan al proyecto (en=0), no a una vigencia (4/12/2026)."""
        self.guardar_financiera({self.regional: "100"}, vigencia=2025)
        respuesta = self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "indicador", "en": 0,
                                                            "vigencias": [2026], "q": "99901"})
        self.assertContains(respuesta, "Agregar un indicador al proyecto")
        self.assertContains(respuesta, '"en": "0"')
        lista = respuesta.context["lista"]
        self.assertTrue({self.km.pk, self.puentes.pk} <= {x[0] for x in lista})
        self.assertFalse(any(x[3] for x in lista))


class MetaTotalYAcumulacion(Base):
    """Cada indicador tiene su meta total y si acumula, y las vigencias deberian cuadrar con ella (pedido del
    usuario, 4/12/2026): la suma si acumula; si no, el maximo o el promedio. Desde el 7/12/2026 no se exige al
    guardar: lo revisa el boton Verificar, sin guardar (proyectos viejos sin el dato exacto de vigencias pasadas)."""

    def datos(self, indicador, valores, acumula, meta, meta_pdd=None, formulado="1"):
        """formulado: "1", "0", "" o None (sin la casilla, como una pestana abierta desde antes de la columna)."""
        datos = {"panel": "fisica", "indicadores": [indicador.pk], "vigencias": list(valores),
                 f"acumula-{indicador.pk}": acumula, f"meta-{indicador.pk}": meta}
        if formulado is not None:
            datos[f"formulado-{indicador.pk}"] = formulado
        if meta_pdd is not None:
            datos[f"meta_pdd-{indicador.pk}"] = meta_pdd
        for v, texto in valores.items():
            datos[f"v-{v}-{indicador.pk}"] = texto
        return datos

    def guardar_varias(self, indicador, valores, acumula, meta, meta_pdd=None, formulado="1"):
        """valores: {vigencia: texto} del indicador. meta_pdd: el id de la meta del plan elegida."""
        return self.client.post(self.url("pf_guardar"),
                                self.datos(indicador, valores, acumula, meta, meta_pdd, formulado))

    def verificar(self, indicador, valores, acumula, meta):
        """El boton Verificar: la pestana otra vez con lo digitado y el cuadre revisado, sin guardar."""
        return self.client.get(self.url("pf_matriz"), {**self.datos(indicador, valores, acumula, meta),
                                                         "verificar": "1"})

    def programado(self, indicador):
        return self.proy.indicadores_programados.get(indicador=indicador)

    def metas(self, indicador):
        """Las metas PDD guardadas del indicador, por pk."""
        return list(self.programado(indicador).metas_pdd.order_by("pk"))

    def test_si_acumula_la_suma_es_la_meta_total(self):
        respuesta = self.guardar_varias(self.km, {2025: "4", 2026: "6"}, "1", "10")
        self.assertContains(respuesta, "Guardado: 2 nuevos.")
        p = self.programado(self.km)
        self.assertEqual((p.acumula, p.meta_total), (True, Decimal(10)))
        self.assertEqual(sorted(p.vigencias.values_list("vigencia", "valor")), [(2025, 4), (2026, 6)])

    def test_si_acumula_y_no_suma_se_guarda_igual_y_verificar_lo_dice(self):
        """Pedido del usuario (7/12/2026): se programa con lo que se tiene; Verificar avisa, sin guardar."""
        respuesta = self.verificar(self.km, {2025: "4", 2026: "6"}, "1", "6")
        self.assertContains(respuesta, "Acumula: la suma de las vigencias (10) tiene que ser la meta total (6).")
        self.assertContains(respuesta, "1 indicador no cuadra con su meta total (casilla con borde negro). Se puede "
                                       "guardar igual.")
        self.assertContains(respuesta, 'class="aviso descuadre"')
        self.assertContains(respuesta, '<span class="descuadre">Acumula: la suma de las vigencias (10)')   # en negro
        self.assertRegex(respuesta.content.decode(),                       # la meta total, con borde negro
                         rf'class="entrada[a-z ]* descuadre"\s+name="meta-{self.km.pk}"')
        self.assertTrue(respuesta.context["m"]["pendiente"])
        self.assertFalse(ProgramacionIndicadorRegalias.objects.exists())      # Verificar no guarda
        respuesta = self.guardar_varias(self.km, {2025: "4", 2026: "6"}, "1", "6")
        self.assertContains(respuesta, "Guardado: 2 nuevos.")
        self.assertNotContains(respuesta, "tiene que ser la meta total")       # Guardar ya no lo revisa
        self.assertEqual(self.programado(self.km).meta_total, Decimal(6))

    def test_verificar_sin_descuadres_y_sin_lo_necesario(self):
        respuesta = self.verificar(self.km, {2025: "4", 2026: "6"}, "1", "10")
        self.assertContains(respuesta, "Las vigencias cuadran con la meta total de cada indicador.")
        self.assertEqual(respuesta.context["m"]["descuadrados"], 0)
        self.assertContains(self.verificar(self.km, {2025: "4"}, "", "10"),
                            "Para verificar, indique si acumula y la meta total.")
        # Sin valores en las vigencias no hay nada que cuadrar; y el boton esta en la pestana
        self.assertContains(self.verificar(self.km, {2025: ""}, "1", "10"), "Las vigencias cuadran")
        pestana = self.client.get(self.url("programacion"), {"panel": "fisica"})
        self.assertContains(pestana, "fact_check</span>Verificar</button>")
        self.assertNotContains(pestana, "con su meta total (casilla con borde negro)")   # sin Verificar, no se revisa
        self.assertNotContains(pestana, "Las vigencias cuadran")

    def test_el_mismo_centro_fortalecido_tres_anos_no_acumula(self):
        """El caso del usuario: un centro de investigacion, 1 en 2023, 2024 y 2025, meta 1."""
        respuesta = self.guardar_varias(self.puentes, {2023: "1", 2024: "1", 2025: "1"}, "0", "1")
        self.assertContains(respuesta, "Guardado: 3 nuevos.")
        self.assertEqual(self.programado(self.puentes).acumula, False)
        # Si se marcara que acumula, la meta tendria que ser 3
        respuesta = self.verificar(self.puentes, {2023: "1", 2024: "1", 2025: "1"}, "1", "1")
        self.assertContains(respuesta, "Acumula: la suma de las vigencias (3) tiene que ser la meta total (1).")

    def test_si_no_acumula_vale_el_maximo_o_el_promedio(self):
        for meta in ("4", "3"):
            self.assertContains(self.verificar(self.km, {2025: "2", 2026: "4"}, "0", meta), "Las vigencias cuadran")
        respuesta = self.verificar(self.km, {2025: "2", 2026: "4"}, "0", "5")
        self.assertContains(respuesta, "No acumula: la meta total (5) tiene que ser el mayor valor de las vigencias "
                                       "(4) o su promedio (3).")

    def test_el_promedio_con_los_decimales_de_la_meta(self):
        """1, 1 y 2: el promedio es 1.33333 (5 decimales, como la meta)."""
        respuesta = self.verificar(self.km, {2024: "1", 2025: "1", 2026: "2"}, "0", "1.33333")
        self.assertContains(respuesta, "Las vigencias cuadran")

    def test_sin_acumula_o_sin_meta_no_guarda(self):
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "", "5"), "Indique si el indicador acumula.")
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "1", ""),
                            "Escriba la meta total del indicador.")
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "1", "abc"), "tiene que ser un número")
        self.assertFalse(ProgramacionIndicadorRegalias.objects.exists())

    def test_al_agregar_un_indicador_se_dice_si_el_proyecto_se_formulo_con_el(self):
        """Pedido del usuario (8/12/2026): No para los que se agregan porque el proyecto tambien los cumple sin estar
        en su formulacion oficial. Obligatorio al guardar, como Acumula, y sin valor por omision en la pestana."""
        matriz = self.client.get(self.url("pf_matriz"), {"panel": "fisica", "indicadores": [self.km.pk],
                                                         "vigencias": [2026]})
        self.assertContains(matriz, '<th title="El proyecto se formuló con este indicador">Formulado</th>')
        self.assertContains(matriz, f'name="formulado-{self.km.pk}"')
        self.assertEqual(matriz.context["m"]["metas"][0]["formulado"], "")       # nada elegido
        respuesta = self.guardar_varias(self.km, {2026: "5"}, "1", "5", formulado="")
        self.assertContains(respuesta, "Indique si el proyecto se formuló con este indicador.")
        self.assertContains(respuesta, "1 casilla con error (en rojo). No se guardó nada.")
        self.assertFalse(ProgramacionIndicadorRegalias.objects.exists())
        # Agregado aparte: No; queda y la pestana lo muestra
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "1", "5", formulado="0"), "Guardado:")
        self.assertFalse(self.programado(self.km).formulado)
        pestana = self.client.get(self.url("programacion"), {"panel": "fisica"})
        self.assertEqual(pestana.context["m"]["metas"][0]["formulado"], "0")
        self.assertFalse(pestana.context["m"]["pendiente"])
        # Se puede corregir
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "1", "5", formulado="1"), "1 cambiados")
        self.assertTrue(self.programado(self.km).formulado)

    def test_sin_la_casilla_de_formulado_se_conserva_lo_guardado(self):
        """Una pestana abierta desde antes de la columna no trae la casilla: no cambia lo guardado; pero un
        indicador nuevo sin ella no se guarda."""
        self.guardar_varias(self.km, {2026: "5"}, "1", "5", formulado="0")
        self.assertContains(self.guardar_varias(self.km, {2026: "6"}, "1", "6", formulado=None), "Guardado:")
        self.assertEqual((self.programado(self.km).meta_total, self.programado(self.km).formulado), (Decimal(6), False))
        respuesta = self.guardar_varias(self.puentes, {2026: "1"}, "1", "1", formulado=None)
        self.assertContains(respuesta, "Indique si el proyecto se formuló con este indicador.")

    def test_los_que_ya_estaban_quedan_en_si_y_de_ahi_en_adelante_no_se_supone(self):
        """Decision del usuario (8/12/2026): los programados en produccion son los de la formulacion oficial y la
        migracion los deja en True; pero el campo no tiene valor por omision: cada indicador nuevo dice si o no."""
        from django.db import IntegrityError, transaction
        migracion = import_module("regalias.migrations.0034_indicador_programado_formulado").Migration
        agregar = migracion.operations[0]
        self.assertEqual((agregar.name, agregar.field.default, agregar.preserve_default), ("formulado", True, False))
        self.assertFalse(ProgramacionIndicadorRegalias._meta.get_field("formulado").has_default())
        with transaction.atomic(), self.assertRaises(IntegrityError):
            self.proy.indicadores_programados.create(indicador=self.km, acumula=True, meta_total=5)

    def test_primero_el_indicador_y_su_meta_y_despues_las_vigencias(self):
        """Como en las plataformas del gobierno (4/12/2026): el indicador con su meta se guarda sin vigencias
        (queda por programar); las vigencias se van agregando con lo que se tiene (7/12/2026)."""
        respuesta = self.guardar_varias(self.km, {}, "1", "10")
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        p = self.programado(self.km)
        self.assertEqual((p.acumula, p.meta_total, p.vigencias.count()), (True, Decimal(10), 0))
        self.assertContains(self.guardar_varias(self.km, {2025: "4"}, "1", "10"), "Guardado: 1 nuevos.")
        self.assertContains(self.verificar(self.km, {2025: "4"}, "1", "10"), "la suma de las vigencias (4)")
        self.assertContains(self.guardar_varias(self.km, {2025: "4", 2026: "6"}, "1", "10"), "Guardado: 1 nuevos.")

    def test_el_cero_se_guarda_y_marca_una_vigencia_no_programada(self):
        """Pedido del usuario (5/12/2026): el cero escrito se guarda (la vigencia no se programo); la casilla
        vacia no deja fila. Con solo ceros no hay nada que cuadrar."""
        self.assertContains(self.guardar_varias(self.km, {2025: "0", 2026: "0", 2027: ""}, "1", "10"),
                            "Guardado: 2 nuevos.")
        p = self.programado(self.km)
        self.assertEqual(sorted(p.vigencias.values_list("vigencia", "valor")), [(2025, 0), (2026, 0)])
        # Al abrir siguen las dos vigencias, con el 0 en la casilla y sin cambios pendientes
        respuesta = self.client.get(self.url("programacion"), {"panel": "fisica"})
        m = respuesta.context["m"]
        self.assertEqual([b["vigencia"] for b in m["bloques"]], [2025, 2026])
        self.assertEqual([f["texto"] for b in m["bloques"] for f in b["filas"]], ["0", "0"])
        self.assertFalse(m["pendiente"])
        # Con valores, el cero no cuenta en el cuadre y sigue guardado
        self.assertContains(self.guardar_varias(self.km, {2025: "0", 2026: "10"}, "1", "10"), "Guardado: 1 cambiados.")
        self.assertEqual(sorted(p.vigencias.values_list("vigencia", "valor")), [(2025, 0), (2026, 10)])
        # Vaciar la casilla borra la fila del cero
        self.assertContains(self.guardar_varias(self.km, {2025: "", 2026: "10"}, "1", "10"), "Guardado: 1 borrados.")
        self.assertEqual(list(p.vigencias.values_list("vigencia", flat=True)), [2026])

    def test_si_no_acumula_el_cero_no_entra_en_el_promedio(self):
        respuesta = self.verificar(self.km, {2024: "0", 2025: "4", 2026: "2"}, "0", "2")
        self.assertContains(respuesta, "su promedio (3)")
        self.assertContains(self.guardar_varias(self.km, {2024: "0", 2025: "4", 2026: "2"}, "0", "3"), "Guardado: 3 nuevos.")

    def test_quitar_el_indicador_de_todas_las_vigencias_borra_su_meta(self):
        self.guardar_varias(self.km, {2025: "4", 2026: "6"}, "1", "10")
        respuesta = self.client.post(self.url("pf_guardar"), {"panel": "fisica", "vigencias": [2025, 2026]})
        self.assertContains(respuesta, "Guardado: 2 borrados.")
        self.assertFalse(ProgramacionIndicadorRegalias.objects.exists())
        self.assertFalse(ProgramacionFisicaRegalias.objects.exists())

    def con_meta_del_plan(self):
        """Una meta del plan (las carga la migracion de SIIFWEB) y un indicador del catalogo con el codigo de su
        indicador MGA."""
        meta = MetaIndicador.objects.filter(estado=True).select_related("indicador_mga").order_by("pk").first()
        indicador = (IndicadorCatalogo.objects.filter(codigo=meta.indicador_mga.codigo).first()
                     or indicador_piip(meta.indicador_mga.codigo, self.via, "Con el codigo de la meta"))
        return indicador, meta

    def elegir_meta_pdd(self, indicador, **mas):
        """La ventana de elegir la meta PDD del indicador, con el indicador en la pestana."""
        return self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "meta_pdd",
                                                        "indicador": indicador.pk, "indicadores": [indicador.pk],
                                                        **mas})

    def test_la_meta_pdd_se_elige_a_mano(self):
        """Pedido del usuario (7/12/2026): la homologacion con el PDD la hace el equipo en la misma ventana de
        elegir de los indicadores; nada la asigna ni la sugiere, ni con el mismo indicador MGA."""
        indicador, meta = self.con_meta_del_plan()
        self.assertContains(self.guardar_varias(indicador, {2026: "5"}, "1", "5"), "Guardado:")
        self.assertEqual(self.metas(indicador), [])
        respuesta = self.client.get(self.url("programacion"), {"panel": "fisica"})
        self.assertContains(respuesta, "<th>Metas PDD</th>")
        self.assertContains(respuesta, f"tipo=meta_pdd&indicador={indicador.pk}")
        self.assertNotContains(respuesta, "Mismo indicador MGA")
        self.assertNotContains(respuesta, "pf-metas-pdd")
        self.assertEqual(respuesta.context["m"]["metas"][0]["meta_pdd"], "")
        # La ventana: todas las metas, en el orden del plan, sin las del mismo indicador MGA primero
        ventana = self.elegir_meta_pdd(indicador)
        self.assertContains(ventana, "Elegir la meta del plan de desarrollo")
        activas = MetaIndicador.objects.filter(estado=True)
        self.assertEqual(ventana.context["total"], activas.count())
        primeras = list(activas.order_by("codigo", "pk").values_list("pk", flat=True)[:programacion.POR_PAGINA])
        self.assertEqual([pk for pk, *_ in ventana.context["lista"]], primeras)
        # Buscada por su codigo; elegirla la agrega a las de ese indicador
        buscada = self.elegir_meta_pdd(indicador, q=meta.codigo, solo="resultados")
        self.assertContains(buscada, f'"meta_pdd_mas-{indicador.pk}": "{meta.pk}"')
        self.assertContains(self.elegir_meta_pdd(indicador, q="no existe esta meta", solo="resultados"),
                            'Nada coincide con "no existe esta meta".')
        # Elegida y sin guardar: la fila la muestra
        matriz = self.client.get(self.url("pf_matriz"), {"panel": "fisica", "indicadores": [indicador.pk],
                                                         "vigencias": [2026], f"meta_pdd-{indicador.pk}": "",
                                                         f"meta_pdd_mas-{indicador.pk}": meta.pk})
        self.assertContains(matriz, f'<input type="hidden" name="meta_pdd-{indicador.pk}" value="{meta.pk}">')
        self.assertContains(matriz, f"<b>{meta.codigo}</b>")
        self.assertTrue(matriz.context["m"]["pendiente"])
        # Guardada, queda
        self.assertContains(self.guardar_varias(indicador, {2026: "5"}, "1", "5", meta_pdd=meta.pk), "Guardado:")
        self.assertEqual(self.metas(indicador), [meta])
        respuesta = self.client.get(self.url("programacion"), {"panel": "fisica"})
        self.assertContains(respuesta, f'<input type="hidden" name="meta_pdd-{indicador.pk}" value="{meta.pk}">')
        self.assertContains(respuesta, f"Quitar la meta PDD {meta.codigo} del indicador {indicador.codigo}")
        self.assertContains(respuesta, "Agregar otra")
        self.assertNotContains(respuesta, "Las metas del plan a las que aporta")    # el comentario de la plantilla
        # Se puede quitar
        self.guardar_varias(indicador, {2026: "5"}, "1", "5", meta_pdd="")
        self.assertEqual(self.metas(indicador), [])

    def test_un_indicador_puede_aportar_a_varias_metas_pdd(self):
        """Pedido del usuario (10/12/2026): un indicador del proyecto puede estar asociado a una o mas metas del
        plan. Elegir agrega una a las que ya tiene; la x quita solo la suya."""
        primera, segunda = MetaIndicador.objects.filter(estado=True).exclude(codigo=None).order_by("codigo", "pk")[:2]
        base = {"panel": "fisica", "indicadores": [self.km.pk], "vigencias": [2026]}
        # Con una elegida, elegir otra la agrega
        matriz = self.client.get(self.url("pf_matriz"), {**base, f"meta_pdd-{self.km.pk}": str(segunda.pk),
                                                         f"meta_pdd_mas-{self.km.pk}": primera.pk})
        fila = matriz.context["m"]["metas"][0]
        self.assertEqual([pk for pk, _ in fila["metas_pdd"]], [str(primera.pk), str(segunda.pk)])   # orden del plan
        self.assertEqual(set(fila["meta_pdd"].split(",")), {str(primera.pk), str(segunda.pk)})
        self.assertContains(matriz, f"Quitar la meta PDD {primera.codigo} del indicador")
        self.assertContains(matriz, f"Quitar la meta PDD {segunda.codigo} del indicador")
        # Elegir una que ya esta no la repite
        matriz = self.client.get(self.url("pf_matriz"), {**base, f"meta_pdd-{self.km.pk}": f"{primera.pk},{segunda.pk}",
                                                         f"meta_pdd_mas-{self.km.pk}": primera.pk})
        self.assertEqual(len(matriz.context["m"]["metas"][0]["metas_pdd"]), 2)
        # Guardadas las dos
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd=f"{primera.pk},{segunda.pk}"),
                            "Guardado: 1 nuevos.")
        self.assertEqual(self.metas(self.km), sorted([primera, segunda], key=lambda m: m.pk))
        self.assertFalse(self.client.get(self.url("programacion"), {"panel": "fisica"}).context["m"]["pendiente"])
        # Quitar una deja la otra
        matriz = self.client.get(self.url("pf_matriz"), {**base, f"meta_pdd-{self.km.pk}": f"{primera.pk},{segunda.pk}",
                                                         f"meta_pdd_menos-{self.km.pk}": primera.pk})
        self.assertEqual(matriz.context["m"]["metas"][0]["meta_pdd"], str(segunda.pk))
        self.assertTrue(matriz.context["m"]["pendiente"])
        self.assertContains(self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd=str(segunda.pk)),
                            "Guardado: 1 cambiados.")
        self.assertEqual(self.metas(self.km), [segunda])

    def test_una_meta_pdd_con_indicadores_no_se_borra(self):
        """Como cuando era una sola: la meta del plan esta protegida mientras un indicador de regalias la tenga."""
        meta = MetaIndicador.objects.order_by("pk").first()
        self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd=meta.pk)
        with self.assertRaises(ProtectedError):
            meta.delete()
        # Quitar el indicador si se lleva la asignacion
        self.client.post(self.url("pf_guardar"), {"panel": "fisica", "vigencias": [2026]})
        self.assertFalse(MetaPDDIndicadorRegalias.objects.exists())

    def test_la_ventana_de_la_meta_pdd_pide_un_indicador_de_la_pestana(self):
        otro = indicador_piip("400301799", self.via, "Fuera de la pestana")
        respuesta = self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "meta_pdd",
                                                            "indicador": otro.pk, "indicadores": [self.km.pk]})
        self.assertEqual(respuesta.status_code, 400)

    def test_una_meta_pdd_que_no_existe_no_se_guarda(self):
        respuesta = self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd="999999")
        self.assertContains(respuesta, "Una meta del PDD elegida no existe o no está activa: quítela y elíjala de nuevo.")
        # No es una casilla en rojo: aviso aparte (revision de codigo, 7/12/2026)
        self.assertContains(respuesta, "No se guardó nada: elija de nuevo la meta PDD de 1 indicador.")
        self.assertNotContains(respuesta, "con error (en rojo)")
        self.assertFalse(ProgramacionIndicadorRegalias.objects.exists())
        # Un id de mas de 18 cifras tampoco (en sqlite era un error 500)
        respuesta = self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd="9" * 25)
        self.assertContains(respuesta, "Una meta del PDD elegida no existe o no está activa")
        # Una buena con una mala tampoco
        buena = MetaIndicador.objects.filter(estado=True).order_by("pk").first()
        respuesta = self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd=f"{buena.pk},999999")
        self.assertContains(respuesta, "Una meta del PDD elegida no existe o no está activa")
        self.assertFalse(ProgramacionIndicadorRegalias.objects.exists())

    def test_sin_la_casilla_de_la_meta_pdd_se_conserva(self):
        """Revision de codigo (7/12/2026): una pestana abierta desde antes de la columna Meta PDD no trae la casilla;
        al guardar no debe borrar la meta que otro eligio. Solo la casilla vacia la quita."""
        meta = MetaIndicador.objects.order_by("pk").first()
        self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd=meta.pk)
        self.assertContains(self.guardar_varias(self.km, {2026: "6"}, "1", "6"), "Guardado:")
        programado = self.programado(self.km)
        self.assertEqual((programado.meta_total, self.metas(self.km)), (Decimal(6), [meta]))

    def test_una_meta_pdd_inactiva_no_se_elige_pero_la_guardada_se_conserva(self):
        """Como el selector de metas de convocatorias: la ventana solo ofrece las activas."""
        meta, otra = MetaIndicador.objects.order_by("pk")[:2]
        self.guardar_varias(self.km, {2026: "5"}, "1", "5", meta_pdd=meta.pk)
        MetaIndicador.objects.filter(pk__in=[meta.pk, otra.pk]).update(estado=False)
        ventana = self.elegir_meta_pdd(self.km)
        self.assertEqual(ventana.context["total"], MetaIndicador.objects.filter(estado=True).count())
        self.assertNotIn(meta.pk, [pk for pk, *_ in ventana.context["lista"]])
        # La que ya tenia sigue: se ve y se guarda
        self.assertContains(self.client.get(self.url("programacion"), {"panel": "fisica"}), f"<b>{meta.codigo}</b>")
        self.assertContains(self.guardar_varias(self.km, {2026: "6"}, "1", "6", meta_pdd=meta.pk), "Guardado:")
        self.assertEqual(self.metas(self.km), [meta])
        # Otra inactiva no, ni sola ni junto a la que ya tenia
        respuesta = self.guardar_varias(self.km, {2026: "6"}, "1", "6", meta_pdd=otra.pk)
        self.assertContains(respuesta, "no está activa")
        respuesta = self.guardar_varias(self.km, {2026: "6"}, "1", "6", meta_pdd=f"{meta.pk},{otra.pk}")
        self.assertContains(respuesta, "no está activa")
        self.assertEqual(self.metas(self.km), [meta])

    def test_una_meta_pdd_sin_codigo_ni_sector_no_sale_none(self):
        meta = MetaIndicador.objects.select_related("indicador_mga").order_by("pk").first()
        codigo, resto = programacion.etiquetas_meta_pdd([meta.pk])[str(meta.pk)]
        self.assertEqual(f"{codigo} - {resto}", str(meta))      # con todo, lo mismo que en el resto del sistema
        MetaIndicador.objects.filter(pk=meta.pk).update(codigo=None)
        meta.programa_pdd.sector_pdd = None
        meta.programa_pdd.save(update_fields=["sector_pdd"])
        codigo, resto = programacion.etiquetas_meta_pdd([meta.pk])[str(meta.pk)]
        self.assertEqual(codigo, "")
        self.assertNotIn("None", resto)
        self.assertTrue(resto.startswith(f"{meta.indicador_mga.codigo}: "))

    def test_un_avance_que_llega_al_guardar_no_da_error_500(self):
        """Revision de codigo (7/12/2026): ya con el proyecto bloqueado se revisa otra vez; si un seguimiento
        guardo un avance sobre el indicador que se quito, no se guarda nada y vuelve a la tabla."""
        datos = {"panel": "fisica", "indicadores": [self.km.pk, self.puentes.pk], "vigencias": [2026],
                 f"acumula-{self.km.pk}": "1", f"formulado-{self.km.pk}": "1",
                 f"meta-{self.km.pk}": "6", f"v-2026-{self.km.pk}": "6",
                 f"acumula-{self.puentes.pk}": "1", f"formulado-{self.puentes.pk}": "1",
                 f"meta-{self.puentes.pk}": "2", f"v-2026-{self.puentes.pk}": "2"}
        self.client.post(self.url("pf_guardar"), datos)
        real = programacion_fisica._quitados_con_avances

        def con_avance_tardio(proyecto, indicadores):
            if not hasattr(con_avance_tardio, "ya"):        # la primera revision, antes del avance
                con_avance_tardio.ya = True
                return real(proyecto, indicadores)
            self.avance_en(self.km, 2026)
            return real(proyecto, indicadores)
        quitado = {**datos, "indicadores": [self.puentes.pk]}
        with mock.patch("siifweb.programacion_fisica._quitados_con_avances", side_effect=con_avance_tardio):
            respuesta = self.client.post(self.url("pf_guardar"), quitado)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Volvió a la tabla: guarde de nuevo.")
        self.assertEqual(self.proy.indicadores_programados.count(), 2)

    def avance_en(self, indicador, vigencia_programada=2025):
        """Un avance del indicador en un seguimiento del proyecto, contra su indicador programado (7/12/2026)."""
        s = SeguimientoFisicoRegalias.objects.create(proyecto=self.proy, vigencia=2026, mes=3,
                                                     vigencia_programada=vigencia_programada)
        return AvanceIndicadorRegalias.objects.create(seguimiento=s, indicador_programado=self.programado(indicador),
                                                      avance_fisico=Decimal(1))

    def test_un_indicador_con_avances_no_se_quita(self):
        """Decision del usuario (7/12/2026): el avance va contra el indicador programado del proyecto."""
        datos = {"panel": "fisica", "indicadores": [self.km.pk, self.puentes.pk], "vigencias": [2026],
                 f"acumula-{self.km.pk}": "1", f"formulado-{self.km.pk}": "1",
                 f"meta-{self.km.pk}": "6", f"v-2026-{self.km.pk}": "6",
                 f"acumula-{self.puentes.pk}": "1", f"formulado-{self.puentes.pk}": "1",
                 f"meta-{self.puentes.pk}": "2", f"v-2026-{self.puentes.pk}": "2"}
        self.client.post(self.url("pf_guardar"), datos)
        self.avance_en(self.km, 2026)
        respuesta = self.client.get(self.url("programacion"), {"panel": "fisica"})
        self.assertNotContains(respuesta, f"Quitar el indicador {self.km.codigo}")
        self.assertContains(respuesta, f"Quitar el indicador {self.puentes.codigo}")   # el que no tiene avances
        self.assertContains(respuesta, "Tiene avances en el seguimiento físico: para quitarlo, primero se borran sus avances")
        # Si llega sin el (una pagina vieja), no guarda nada
        respuesta = self.client.post(self.url("pf_guardar"), {"panel": "fisica", "vigencias": [2026]})
        self.assertContains(respuesta, f"No se guardó nada: {self.km.codigo} - {self.km.nombre} tiene avances en el "
                                       f"seguimiento físico y no se puede quitar.")
        self.assertNotContains(respuesta, "casilla con error")
        self.assertEqual(self.proy.indicadores_programados.count(), 2)
        # Y vuelve a la tabla con lo guardado, para guardar lo demas sin agregarlo de nuevo (revision de codigo)
        self.assertContains(respuesta, "Volvió a la tabla: guarde de nuevo. Para quitarlo, primero se borran sus avances en "
                                       "el seguimiento físico (pasado el plazo, lo hace el administrador).")
        self.assertIn(self.km.pk, respuesta.context["m"]["indicadores"])
        self.assertContains(respuesta, f'name="meta-{self.km.pk}" id="pf-meta-{self.km.pk}" value="6"')

    def test_sus_vigencias_si_se_cambian_y_se_quitan(self):
        """La programacion por vigencia y el avance no tienen llave entre ellos: el avance sobre una vigencia que
        se quita queda, sin meta."""
        self.guardar_varias(self.km, {2025: "4", 2026: "6"}, "1", "10")
        avance = self.avance_en(self.km, vigencia_programada=2025)
        self.assertContains(self.guardar_varias(self.km, {2026: "10"}, "1", "10"), "Guardado:")
        self.assertEqual(list(self.programado(self.km).vigencias.values_list("vigencia", "valor")), [(2026, 10)])
        avance.refresh_from_db()
        self.assertEqual(avance.indicador_programado, self.programado(self.km))

    def test_cada_vigencia_muestra_todos_los_indicadores(self):
        datos = {"panel": "fisica", "indicadores": [self.km.pk], "vigencias": [2025, 2026], "en": 0,
                 "agregar_indicador": self.puentes.pk}
        respuesta = self.client.get(self.url("pf_matriz"), datos)
        m = respuesta.context["m"]
        self.assertEqual([x["indicador"] for x in m["metas"]], [self.km, self.puentes])
        self.assertEqual([[f["indicador"] for f in b["filas"]] for b in m["bloques"]],
                         [[self.km, self.puentes], [self.km, self.puentes]])
        for v in (2025, 2026):
            self.assertContains(respuesta, f'name="v-{v}-{self.puentes.pk}"')
        # Quitar el indicador lo quita de todas las vigencias
        datos.update({"indicadores": [self.km.pk, self.puentes.pk], "quitar_indicador": self.km.pk})
        datos.pop("agregar_indicador")
        m = self.client.get(self.url("pf_matriz"), datos).context["m"]
        self.assertEqual([[f["indicador"] for f in b["filas"]] for b in m["bloques"]], [[self.puentes], [self.puentes]])

    def test_la_pestana_muestra_los_indicadores_con_meta_y_acumulacion(self):
        self.guardar_varias(self.km, {2025: "2", 2026: "4"}, "0", "4")
        respuesta = self.client.get(self.url("programacion"), {"panel": "fisica"})
        self.assertContains(respuesta, '<span class="titulo">Indicadores</span>')
        self.assertContains(respuesta, f'name="meta-{self.km.pk}" id="pf-meta-{self.km.pk}" value="4"')
        self.assertContains(respuesta, '<option value="0" selected>No</option>')
        self.assertContains(respuesta, "Máximo 4 - Promedio 3")
        self.assertNotContains(respuesta, 'class="nota-error"')
        self.assertContains(respuesta, '<span class="titulo">Programación por vigencia</span>')

    def test_agregar_o_quitar_conserva_lo_digitado_en_la_meta(self):
        respuesta = self.client.get(self.url("pf_matriz"), {
            "panel": "fisica", "vigencias": [2026], "indicadores": [self.km.pk], f"v-2026-{self.km.pk}": "3",
            f"acumula-{self.km.pk}": "1", f"meta-{self.km.pk}": "3", "agregar_vigencia": "2027"})
        self.assertContains(respuesta, f'name="meta-{self.km.pk}" id="pf-meta-{self.km.pk}" value="3"')
        self.assertContains(respuesta, '<option value="1" selected>Sí</option>')
        self.assertTrue(respuesta.context["m"]["pendiente"])


class PermisosDeLaFisica(Base):
    """Guardar la fisica crea y borra indicadores programados: pide tambien sus permisos (revision de codigo,
    5/12/2026), no solo los de la programacion por vigencia."""

    def test_sin_los_permisos_del_indicador_programado_no_guarda(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Permission
        sin = get_user_model().objects.create_user("sin_indicador", "s@sucre.gov.co", "clave", is_staff=True)
        sin.user_permissions.add(*Permission.objects.filter(content_type__app_label="regalias", codename__in=[
            "view_proyectodepartamento", "view_programacionfisicaregalias", "add_programacionfisicaregalias",
            "change_programacionfisicaregalias", "delete_programacionfisicaregalias"]))
        self.client.force_login(sin)
        self.assertFalse(self.client.get(self.url("programacion"), {"panel": "fisica"}).context["editable"])
        self.assertEqual(self.guardar_fisica({self.km: "5"}).status_code, 403)
        self.assertFalse(ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proy).exists())

    def test_con_el_rol_regalias_si(self):
        self.assertEqual(self.guardar_fisica({self.km: "5"}).status_code, 200)
        self.assertTrue(ProgramacionIndicadorRegalias.objects.filter(proyecto=self.proy).exists())

    def test_una_vigencia_que_no_es_numero_responde_400_y_no_500(self):
        """isdigit() aceptaba "²" y despues int() fallaba (revision de codigo, 5/12/2026)."""
        respuesta = self.client.get(self.url("pf_elegir"), {"panel": "fisica", "tipo": "indicador", "en": "²"})
        self.assertEqual(respuesta.status_code, 400)


class EnLaBaseDeDatos(TestCase):
    """Lo que la base asegura por su cuenta: meta y valores mayores que cero, un indicador una vez por
    proyecto y una vigencia por indicador programado."""

    @classmethod
    def setUpTestData(cls):
        cls.proy = proyecto("2025000020009", DEPARTAMENTO)
        cls.km = indicador_piip("999010100", producto_piip("9990101"))

    def test_meta_mayor_que_cero_y_valor_no_negativo(self):
        """El valor de una vigencia puede ser cero desde el 5/12/2026 (0029): marca que no se programo."""
        from django.db import IntegrityError, transaction
        with transaction.atomic(), self.assertRaises(IntegrityError):
            self.proy.indicadores_programados.create(indicador=self.km, acumula=True, formulado=True, meta_total=0)
        p = self.proy.indicadores_programados.create(indicador=self.km, acumula=True, formulado=True, meta_total=5)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            p.vigencias.create(vigencia=2026, valor=-1)
        p.vigencias.create(vigencia=2026, valor=0)

    def test_sin_repetir_indicador_ni_vigencia(self):
        from django.db import IntegrityError, transaction
        p = self.proy.indicadores_programados.create(indicador=self.km, acumula=True, formulado=True, meta_total=5)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            self.proy.indicadores_programados.create(indicador=self.km, acumula=False, formulado=True, meta_total=5)
        p.vigencias.create(vigencia=2026, valor=5)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            p.vigencias.create(vigencia=2026, valor=1)

    def test_cuadra(self):
        p = ProgramacionIndicadorRegalias(acumula=True, meta_total=Decimal(10))
        self.assertTrue(p.cuadra([Decimal(4), Decimal(6)]))
        p.acumula = False
        self.assertFalse(p.cuadra([Decimal(4), Decimal(6)]))
        self.assertTrue(p.cuadra([Decimal(10), Decimal(10)]))           # maximo y promedio
        self.assertTrue(p.cuadra([Decimal(5), Decimal(15)]))            # promedio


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
