"""Programacion de los proyectos de SIIFWEB: financiera (recursos por vigencia, entidad aportante,
fuente y producto del catalogo PIIP) y fisica (los indicadores del catalogo PIIP con su meta total, y el valor de
cada vigencia; 17/12/2026, la misma de regalias).

Desde el 30/11/2026 va por el catalogo PIIP y no por las metas del plan, porque hay proyectos
formulados con indicadores que no estan en el plan, y es la misma logica y pantalla de regalias
(siifweb.programacion_financiera, siifweb.programacion_admin). Aqui: el modelo, el valor programado
del proyecto (que se recalcula solo) y la pantalla del proyecto de SIIFWEB.
"""
import re
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from siifweb import programacion_financiera as pf
from siifweb.models import (EntidadAportante, Fuente, IndicadorCatalogo, MetaIndicador, ProductoCatalogo, ProgramacionFinanciera,
                            ProgramacionFisica, ProgramacionIndicador, Proyecto)

from .fabricas import catalogos, proyecto

D = Decimal
ANIO = timezone.localdate().year


def producto_piip(codigo, nombre):
    return ProductoCatalogo.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre})[0]


def indicador_piip(codigo, producto, nombre):
    return IndicadorCatalogo.objects.get_or_create(codigo=codigo, defaults={"producto": producto, "nombre": nombre})[0]


def datos_fisica(valores, vigencias=(), meta="10", acumula="1", formulado="1"):
    """Lo que envia la pestana Fisica. valores: {indicador: {vigencia: texto}}; `vigencias`: ademas de las de ellos."""
    datos = {"panel": "fisica", "indicadores": [i.pk for i in valores],
             "vigencias": sorted({v for del_indicador in valores.values() for v in del_indicador} | set(vigencias))}
    for i, del_indicador in valores.items():
        datos.update({f"meta-{i.pk}": meta, f"acumula-{i.pk}": acumula, f"formulado-{i.pk}": formulado})
        datos.update({f"v-{v}-{i.pk}": texto for v, texto in del_indicador.items()})
    return datos


class LeerYFormatear(SimpleTestCase):
    def test_punto_decimal_como_en_el_cuipo(self):
        casos = {"1500000.5": D("1500000.5"), "1500000": D("1500000"), "$ 2000": D("2000"),
                 " 7.12345 ": D("7.12345"), "7,5": D("7.5"), "": D(0), "0": D(0)}
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(pf.leer_valor(texto), esperado)

    def test_lo_que_no_se_acepta(self):
        casos = {"-5": "negativo", "1,2a": "tiene que ser un número", "abc": "tiene que ser un número",
                 "1,123456": "hasta 5 decimales", "1234567890123456": "hasta 15 dígitos enteros"}
        for texto, mensaje in casos.items():
            with self.subTest(texto=texto):
                with self.assertRaisesMessage(ValueError, mensaje):
                    pf.leer_valor(texto)

    def test_quince_enteros_y_cinco_decimales_si_caben(self):
        self.assertEqual(pf.leer_valor("999999999999999.99999"), D("999999999999999.99999"))

    def test_en_la_casilla(self):
        self.assertEqual(pf.en_casilla(D("1500000.50000")), "1500000.5")
        self.assertEqual(pf.en_casilla(D("2000.00000")), "2000")
        self.assertEqual(pf.en_casilla(D("0")), "")
        self.assertEqual(pf.en_casilla(None), "")


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.fuente, _ = catalogos()
        cls.otra = Fuente.objects.create(codigo="54", nombre="Sistema General de Participaciones")
        cls.proy = proyecto()
        # Codigos de prueba, que no estan en el catalogo MGA
        cls.via = producto_piip("9990101", "Vía terciaria construida")
        cls.puente = producto_piip("9990102", "Puente construido")
        cls.km = indicador_piip("999010100", cls.via, "Vía terciaria construida, con obras")
        cls.puentes = indicador_piip("999010200", cls.puente, "Puentes construidos")
        cls.admin = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        cls.entidad = EntidadAportante.objects.create(nombre="Departamento de Sucre", nit="892280021")
        cls.nacion = EntidadAportante.objects.create(nombre="Ministerio de Transporte")

    def programar(self, valor, fuente=None, producto=None, vigencia=ANIO, entidad=False):
        """entidad=None: como lo programado antes de que existiera el campo."""
        return ProgramacionFinanciera.objects.create(
            proyecto=self.proy, vigencia=vigencia, entidad_aportante=self.entidad if entidad is False else entidad,
            fuente=fuente or self.fuente, producto=producto or self.via, valor=D(valor))

    def fisica(self, valor, indicador=None, vigencia=ANIO):
        programado, _ = ProgramacionIndicador.objects.get_or_create(
            proyecto=self.proy, indicador=indicador or self.km,
            defaults={"acumula": True, "formulado": True, "meta_total": D(valor)})
        return ProgramacionFisica.objects.create(indicador_programado=programado, vigencia=vigencia, valor=D(valor))

    def total(self):
        return Proyecto.objects.get(pk=self.proy.pk).valor_programado


class ValorProgramado(Base):
    def test_se_recalcula_al_guardar_cambiar_y_borrar(self):
        a = self.programar("1000000")
        self.programar("500000.5", fuente=self.otra)
        self.programar("250000", producto=self.puente, vigencia=ANIO + 1)     # suma todas las vigencias
        self.assertEqual(self.total(), D("1750000.5"))
        a.valor = D("2000000")
        a.save()
        self.assertEqual(self.total(), D("2750000.5"))
        a.delete()
        self.assertEqual(self.total(), D("750000.5"))
        ProgramacionFinanciera.objects.all().delete()                    # borrado masivo, como en el admin
        self.assertEqual(self.total(), D(0))

    def test_un_valor_por_proyecto_vigencia_entidad_fuente_y_producto(self):
        from django.db import IntegrityError, transaction
        self.programar("1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.programar("2")

    def test_un_valor_fisico_por_proyecto_vigencia_e_indicador(self):
        from django.db import IntegrityError, transaction
        self.fisica("1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.fisica("2")

    def test_borrar_el_proyecto_borra_su_programacion(self):
        self.programar("1")
        self.fisica("1")
        self.proy.delete()
        self.assertFalse(ProgramacionFinanciera.objects.exists())
        self.assertFalse(ProgramacionFisica.objects.exists())
        self.assertFalse(ProgramacionIndicador.objects.exists())


class ConPantalla(Base):
    """Las direcciones y los campos de la pantalla, para las pruebas que la usan."""

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("admin:siifweb_proyecto_programacion_financiera", args=(self.proy.pk,))
        self.guardar_url = reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,))
        self.matriz = reverse("admin:siifweb_proyecto_pf_matriz", args=(self.proy.pk,))
        self.elegir = reverse("admin:siifweb_proyecto_pf_elegir", args=(self.proy.pk,))

    def casilla(self, vigencia=ANIO, fuente=None, producto=None, entidad=None):
        """entidad=0: lo que no tiene entidad aportante."""
        e = self.entidad.pk if entidad is None else (entidad.pk if entidad else pf.SIN_ENTIDAD)
        return f"v-{vigencia}-{e}-{(fuente or self.fuente).pk}-{(producto or self.via).pk}"

    def estado(self, bloques=None, **extra):
        """Los campos ocultos de la pantalla: {vigencia: ([fuentes], [productos])}, con las fuentes
        de la entidad de la prueba; o {vigencia: ({entidad: [fuentes]}, [productos])} (entidad 0: sin
        entidad)."""
        bloques = {ANIO: ([self.fuente], [self.via])} if bloques is None else bloques
        datos = {"vigencias": list(bloques)}
        for v, (fuentes, productos) in bloques.items():
            por_entidad = fuentes if isinstance(fuentes, dict) else {self.entidad.pk: fuentes}
            datos[f"entidades-{v}"] = list(por_entidad)
            for e, de_la_entidad in por_entidad.items():
                datos[f"fuentes-{v}-{e}"] = [f.pk for f in de_la_entidad]
            datos[f"productos-{v}"] = [p.pk for p in productos]
        return {**datos, **extra}

    def guardar(self, valores, bloques=None):
        return self.client.post(self.guardar_url, self.estado(bloques, **valores))


class Pantalla(ConPantalla):
    def test_el_boton_esta_en_el_proyecto_y_el_detalle_muestra_el_total(self):
        self.programar("1500000")
        respuesta = self.client.get(reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,)))
        self.assertContains(respuesta, self.url)
        self.assertContains(respuesta, "Valor programado")
        self.assertContains(respuesta, "$1.500.000")             # como las demas columnas del proyecto

    def test_al_abrir_sin_nada_guardado_no_trae_vigencias(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Sin vigencias.")                 # no abre con el anio en curso
        self.assertNotContains(respuesta, f"Vigencia {ANIO}")
        nueva = self.client.get(self.matriz, {"agregar_vigencia": ANIO})
        self.assertContains(nueva, f"Vigencia {ANIO}")
        self.assertContains(nueva, "Sin entidades aportantes ni productos.")
        self.assertContains(respuesta, "Volver al detalle")
        self.assertContains(respuesta, reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,)))
        self.assertContains(respuesta, f'href="{reverse("admin:siifweb_proyecto_changelist")}"')

    def test_es_la_pantalla_de_regalias(self):
        """Las mismas plantillas parciales y los mismos botones: + Producto y + Indicador."""
        respuesta = self.client.get(self.matriz, self.estado({ANIO: ([self.fuente], [])}))
        self.assertContains(respuesta, "tipo=producto&en=")
        self.assertContains(respuesta, "Total producto")
        self.assertTemplateUsed(respuesta, "siifweb/_programacion_matriz.html")
        fisica = self.client.get(self.matriz, {"panel": "fisica", "vigencias": [ANIO]})
        self.assertContains(fisica, "tipo=indicador&en=")

    def test_al_abrir_con_valores_cada_vigencia_trae_lo_suyo(self):
        self.programar("10", producto=self.puente, vigencia=ANIO + 1)
        self.programar("20", fuente=self.otra)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, f'name="{self.casilla(ANIO + 1, producto=self.puente)}"')
        self.assertContains(respuesta, f'name="{self.casilla(ANIO, fuente=self.otra)}"')
        self.assertNotContains(respuesta, f'name="{self.casilla(ANIO, producto=self.puente)}"')
        self.assertNotContains(respuesta, f'name="{self.casilla(ANIO + 1)}"')
        self.assertContains(respuesta, "<b>9990101</b>")

    def test_agregar_no_guarda_y_conserva_lo_digitado(self):
        respuesta = self.client.get(self.matriz, self.estado({ANIO: ([], [self.via])}, en=ANIO,
                                                             entidad=self.entidad.pk, agregar_fuente=self.fuente.pk))
        self.assertContains(respuesta, f'name="{self.casilla()}"')
        respuesta = self.client.get(self.matriz, self.estado(None, **{self.casilla(): "5", "agregar_vigencia": ANIO + 1}))
        self.assertContains(respuesta, f"Vigencia {ANIO + 1}")
        self.assertContains(respuesta, 'value="5"')
        self.assertContains(respuesta, " cambio")
        self.assertNotContains(respuesta, 'id="pf-pendiente" hidden')
        self.assertFalse(ProgramacionFinanciera.objects.exists())

    def test_quitar_la_fuente_de_una_vigencia_no_toca_la_otra(self):
        """La misma fuente en dos vigencias: quitarla de una deja la otra con lo digitado."""
        bloques = {ANIO: ([self.fuente], [self.via]), ANIO + 1: ([self.fuente], [self.via])}
        respuesta = self.client.get(self.matriz, self.estado(bloques, **{
            self.casilla(): "1000", self.casilla(ANIO + 1): "2000", "quitar_fuente": self.fuente.pk, "en": ANIO + 1,
            "entidad": self.entidad.pk}))
        self.assertContains(respuesta, f'name="{self.casilla()}"')
        self.assertContains(respuesta, 'value="1000"')
        self.assertNotContains(respuesta, f'name="{self.casilla(ANIO + 1)}"')
        # Y al guardar queda la de la primera vigencia
        self.guardar({self.casilla(): "1000"}, {ANIO: ([self.fuente], [self.via]), ANIO + 1: ([], [self.via])})
        self.assertEqual(list(ProgramacionFinanciera.objects.values_list("vigencia", "valor")), [(ANIO, D("1000"))])

    def test_quitar_un_producto_solo_en_su_vigencia(self):
        bloques = {ANIO: ([self.fuente], [self.via]), ANIO + 1: ([self.fuente], [self.via])}
        respuesta = self.client.get(self.matriz, self.estado(bloques, quitar_producto=self.via.pk, en=ANIO))
        self.assertNotContains(respuesta, f'name="{self.casilla()}"')
        self.assertContains(respuesta, f'name="{self.casilla(ANIO + 1)}"')

    def test_guardar_crea_cambia_y_borra(self):
        respuesta = self.guardar({self.casilla(): "1500000.5", self.casilla(producto=self.puente): ""},
                                 {ANIO: ([self.fuente], [self.via, self.puente])})
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        self.assertContains(respuesta, 'hx-swap-oob="true"')            # el total del encabezado
        self.assertContains(respuesta, 'value="1500000.5"')
        self.assertContains(respuesta, "1.500.000,50")                  # el total, como en el CUIPO
        self.assertEqual(self.total(), D("1500000.5"))
        self.assertEqual(ProgramacionFinanciera.objects.get().producto, self.via)
        self.assertContains(self.guardar({self.casilla(): "2000000"}), "Guardado: 1 cambiados.")
        self.assertEqual(ProgramacionFinanciera.objects.get().valor, D("2000000"))
        self.assertContains(self.guardar({self.casilla(): "2000000"}), "Sin cambios.")
        self.assertContains(self.guardar({self.casilla(): ""}), "Guardado: 1 borrados.")
        self.assertEqual(self.total(), D(0))

    def test_con_un_error_no_se_guarda_nada(self):
        respuesta = self.guardar({self.casilla(): "100", self.casilla(fuente=self.otra): "-3"},
                                 {ANIO: ([self.fuente, self.otra], [self.via])})
        self.assertContains(respuesta, "1 casilla con error")
        self.assertContains(respuesta, 'aria-invalid="true"')
        self.assertContains(respuesta, 'value="-3"')                     # lo digitado no se pierde
        self.assertContains(respuesta, 'value="100"')
        self.assertFalse(ProgramacionFinanciera.objects.exists())

    def test_quitar_avisa_y_al_guardar_borra(self):
        self.programar("1")
        self.programar("2", fuente=self.otra)
        respuesta = self.client.get(self.matriz, self.estado({ANIO: ([self.fuente, self.otra], [self.via])},
                                                             quitar_fuente=self.otra.pk, en=ANIO,
                                                             entidad=self.entidad.pk))
        self.assertNotContains(respuesta, f'name="{self.casilla(fuente=self.otra)}"')
        self.assertContains(respuesta, "se borran 1 valor de lo que se quitó")
        self.assertEqual(ProgramacionFinanciera.objects.count(), 2)      # quitar no borra
        self.guardar({self.casilla(): "1"})
        self.assertEqual(list(ProgramacionFinanciera.objects.values_list("fuente", flat=True)), [self.fuente.pk])
        self.assertEqual(self.total(), D("1"))

    def test_quitar_todo_y_volver_a_abrir_no_trae_nada(self):
        self.programar("1")
        self.guardar({}, {ANIO: ([], [])})
        self.assertFalse(ProgramacionFinanciera.objects.exists())
        self.assertContains(self.client.get(self.url), "Sin vigencias.")

    def test_el_listado_busca_excluye_y_pasa_de_pagina(self):
        respuesta = self.client.get(self.elegir, self.estado(tipo="fuente", en=ANIO, entidad=self.entidad.pk,
                                                             q="Participaciones"))
        self.assertContains(respuesta, f"Agregar una fuente de Departamento de Sucre a {ANIO}")
        self.assertContains(respuesta, "Sistema General de Participaciones")
        resultados = self.client.get(self.elegir, self.estado({ANIO: ([self.otra], [])}, tipo="fuente", en=ANIO,
                                                              entidad=self.entidad.pk, q="Participaciones",
                                                              solo="resultados"))
        self.assertNotContains(resultados, "Sistema General de Participaciones")
        productos = self.client.get(self.elegir, self.estado({ANIO: ([], [])}, tipo="producto", en=ANIO,
                                                             solo="resultados"))
        self.assertContains(productos, "1–50 de")
        self.assertContains(productos, "Siguiente")
        segunda = self.client.get(self.elegir, self.estado({ANIO: ([], [])}, tipo="producto", en=ANIO,
                                                           solo="resultados", pagina=2))
        self.assertContains(segunda, "51–100 de")
        buscado = self.client.get(self.elegir, self.estado({ANIO: ([], [])}, tipo="producto", en=ANIO,
                                                           q="Puente construido", solo="resultados"))
        self.assertContains(buscado, "<b>9990102</b>")
        vigencias = self.client.get(self.elegir, self.estado(tipo="vigencia", solo="resultados"))
        self.assertContains(vigencias, f"<b>{ANIO + 1}</b>")
        self.assertNotContains(vigencias, f"<b>{ANIO}</b>")

    def test_los_productos_de_la_fisica_van_primero(self):
        """Al agregar un producto salen primero los de los indicadores de la fisica."""
        self.fisica("3", indicador=self.puentes)
        html = self.client.get(self.elegir, self.estado({ANIO: ([], [])}, tipo="producto", en=ANIO,
                                                        solo="resultados")).content.decode()
        self.assertTrue(html[html.index("<b>"):].startswith("<b>9990102</b>"))

    def test_un_indicador_que_no_esta_en_el_plan_se_programa(self):
        """La razon del cambio (30/11/2026): el indicador de prueba no esta homologado con el plan."""
        self.assertIsNone(self.km.indicador_pdd_id)
        respuesta = self.client.post(self.guardar_url, datos_fisica({self.km: {ANIO: "8"}}))
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        self.assertEqual(ProgramacionFisica.objects.get().indicador_programado.indicador, self.km)


class PorEntidadAportante(ConPantalla):
    """La financiera es la combinacion proyecto, vigencia, entidad aportante, fuente y producto."""

    def test_dos_entidades_ponen_recursos_a_la_misma_fuente_y_producto(self):
        bloques = {ANIO: ({self.entidad.pk: [self.fuente], self.nacion.pk: [self.fuente]}, [self.via])}
        respuesta = self.guardar({self.casilla(): "1000", self.casilla(entidad=self.nacion): "500"}, bloques)
        self.assertContains(respuesta, "Guardado: 2 nuevos.")
        self.assertEqual(sorted(ProgramacionFinanciera.objects.values_list("entidad_aportante__nombre", "valor")),
                         [("Departamento de Sucre", D("1000")), ("Ministerio de Transporte", D("500"))])
        self.assertEqual(self.total(), D("1500"))
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "<b>Departamento de Sucre</b>")
        self.assertContains(respuesta, "<b>Ministerio de Transporte</b>")

    def test_agregar_una_entidad_y_despues_su_fuente(self):
        respuesta = self.client.get(self.matriz, self.estado(None, en=ANIO, agregar_entidad=self.nacion.pk))
        self.assertContains(respuesta, f'name="entidades-{ANIO}" value="{self.nacion.pk}"')
        self.assertContains(respuesta, "Sin fuentes.")
        bloques = {ANIO: ({self.entidad.pk: [self.fuente], self.nacion.pk: []}, [self.via])}
        respuesta = self.client.get(self.matriz, self.estado(bloques, en=ANIO, entidad=self.nacion.pk,
                                                             agregar_fuente=self.otra.pk))
        self.assertContains(respuesta, f'name="{self.casilla(fuente=self.otra, entidad=self.nacion)}"')
        self.assertNotContains(respuesta, f'name="{self.casilla(fuente=self.otra)}"')    # no en la otra entidad
        self.assertFalse(ProgramacionFinanciera.objects.exists())

    def test_lo_programado_sin_entidad_hay_que_asignarselo(self):
        """Lo programado antes del campo: sale sin entidad y la pestana no se guarda hasta asignarla."""
        self.programar("1000", entidad=None)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Sin entidad aportante")
        self.assertContains(respuesta, "Asignar entidad")
        self.assertContains(respuesta, f"Hay valores sin entidad aportante en {ANIO}")
        sin_entidad = self.casilla(entidad=0)
        self.assertContains(respuesta, f'name="{sin_entidad}"')
        bloques = {ANIO: ({pf.SIN_ENTIDAD: [self.fuente]}, [self.via])}
        respuesta = self.guardar({sin_entidad: "1000"}, bloques)
        self.assertContains(respuesta, "1 casilla con error")
        self.assertContains(respuesta, "Asigne la entidad aportante antes de guardar.")
        self.assertIsNone(ProgramacionFinanciera.objects.get().entidad_aportante)
        # Asignarla no guarda; lo digitado pasa a la entidad y no cuenta como algo que se borra
        respuesta = self.client.get(self.matriz, self.estado(bloques, **{sin_entidad: "1000", "en": ANIO,
                                                                        "asignar_entidad": self.entidad.pk}))
        self.assertContains(respuesta, f'name="{self.casilla()}" id="pf-{self.casilla()}" value="1000"')
        self.assertNotContains(respuesta, "Sin entidad aportante")
        self.assertNotContains(respuesta, "se borran")
        self.assertIsNone(ProgramacionFinanciera.objects.get().entidad_aportante)
        respuesta = self.guardar({self.casilla(): "1000"})
        self.assertContains(respuesta, "Guardado: 1 nuevos, 1 borrados.")
        self.assertEqual(ProgramacionFinanciera.objects.get().entidad_aportante, self.entidad)
        self.assertEqual(self.total(), D("1000"))

    def test_vaciar_lo_que_no_tiene_entidad_lo_borra(self):
        self.programar("1000", entidad=None)
        respuesta = self.guardar({self.casilla(entidad=0): ""}, {ANIO: ({pf.SIN_ENTIDAD: [self.fuente]}, [self.via])})
        self.assertContains(respuesta, "Guardado: 1 borrados.")
        self.assertFalse(ProgramacionFinanciera.objects.exists())

    def test_la_ventana_de_entidades_agrega_o_asigna(self):
        respuesta = self.client.get(self.elegir, self.estado(tipo="entidad", en=ANIO))
        self.assertContains(respuesta, f"Agregar una entidad aportante a {ANIO}")
        self.assertContains(respuesta, "Ministerio de Transporte")
        self.assertNotContains(respuesta, "<span>Departamento de Sucre</span>")          # ya esta en la vigencia
        self.assertContains(respuesta, "agregar_entidad")
        self.assertContains(respuesta, reverse("admin:siifweb_entidadaportante_add"))
        bloques = {ANIO: ({pf.SIN_ENTIDAD: [self.fuente]}, [self.via])}
        respuesta = self.client.get(self.elegir, self.estado(bloques, tipo="entidad", en=ANIO, asignar="1"))
        self.assertContains(respuesta, f"Asignar la entidad aportante de lo programado en {ANIO}")
        self.assertContains(respuesta, "asignar_entidad")
        self.assertEqual(self.client.get(self.elegir, self.estado(tipo="fuente", en=ANIO)).status_code, 400)

    def test_los_listados_del_admin(self):
        self.programar("1")
        self.fisica("1")
        for nombre in ("siifweb_entidadaportante_changelist", "siifweb_programacionfinanciera_changelist",
                       "siifweb_programacionfisica_changelist", "siifweb_programacionindicador_changelist"):
            with self.subTest(nombre=nombre):
                respuesta = self.client.get(reverse(f"admin:{nombre}"))
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(self.client.get(reverse(f"admin:{nombre.replace('changelist', 'add')}")).status_code,
                                 200 if "entidad" in nombre or "financiera" in nombre else 403)
        self.assertContains(self.client.get(reverse("admin:siifweb_programacionfisica_changelist")), "999010100")
        self.assertContains(self.client.get(reverse("admin:siifweb_programacionindicador_changelist")), "999010100")
        self.assertContains(self.client.get(reverse("admin:siifweb_programacionfinanciera_changelist")), "9990101")


class Fisica(Base):
    """La pestana Fisica (17/12/2026, la misma de regalias): los indicadores del proyecto con su meta total, si
    acumulan y si se formulo con ellos, y el valor de cada vigencia. El detalle lo cubren las pruebas de regalias
    (regalias/tests/test_programacion.py), que usan la misma logica; aqui, que funcione con los modelos de SIIFWEB."""

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("admin:siifweb_proyecto_programacion_financiera", args=(self.proy.pk,))
        self.guardar_url = reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,))
        self.matriz = reverse("admin:siifweb_proyecto_pf_matriz", args=(self.proy.pk,))
        self.elegir = reverse("admin:siifweb_proyecto_pf_elegir", args=(self.proy.pk,))

    def guardar(self, valores, **extra):
        return self.client.post(self.guardar_url, datos_fisica(valores, **extra))

    def casilla(self, vigencia=ANIO, indicador=None):
        return f"v-{vigencia}-{(indicador or self.km).pk}"

    def test_las_pestanas(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "?panel=fisica")
        self.assertContains(respuesta, "Programación financiera")
        fisica = self.client.get(self.url, {"panel": "fisica"})
        for texto in ("Programación por vigencia", "Sin indicadores.", "Sin vigencias.", 'name="panel" value="fisica"',
                      "Verificar"):
            self.assertContains(fisica, texto)
        self.assertNotContains(fisica, "Valor programado (guardado)")      # el total es de la financiera

    def test_agregar_guardar_y_no_tocar_la_financiera(self):
        self.programar("1000")                                             # financiera
        respuesta = self.client.post(self.matriz, {**datos_fisica({}, [ANIO]), "en": "0",
                                                   "agregar_indicador": self.km.pk})
        self.assertContains(respuesta, f'name="{self.casilla()}"')
        self.assertContains(respuesta, "<td>9990101</td>")               # su producto
        respuesta = self.guardar({self.km: {ANIO: "12.5"}}, meta="20", acumula="0", formulado="0")
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        p = self.proy.indicadores_programados.get()
        self.assertEqual((p.indicador, p.meta_total, p.acumula, p.formulado), (self.km, D(20), False, False))
        self.assertEqual(list(p.vigencias.values_list("vigencia", "valor")), [(ANIO, D("12.5"))])
        self.assertEqual(ProgramacionFinanciera.objects.get().valor, D("1000"))
        self.assertEqual(self.total(), D("1000"))                        # el valor programado es solo financiero
        self.guardar({})
        self.assertFalse(ProgramacionIndicador.objects.exists())
        self.assertTrue(ProgramacionFinanciera.objects.exists())

    def test_el_cero_se_guarda_y_vacio_no(self):
        self.guardar({self.km: {ANIO: "0", ANIO + 1: ""}})
        self.assertEqual(list(ProgramacionFisica.objects.values_list("vigencia", "valor")), [(ANIO, D(0))])

    def test_quitar_una_vigencia_no_toca_la_otra(self):
        respuesta = self.client.post(self.matriz, {**datos_fisica({self.km: {ANIO: "3", ANIO + 1: "4"}}),
                                                   "quitar_vigencia": ANIO + 1})
        self.assertContains(respuesta, 'value="3"')
        self.assertNotContains(respuesta, f'name="{self.casilla(ANIO + 1)}"')

    def test_con_un_error_no_se_guarda_nada_y_avisa_al_salir(self):
        respuesta = self.guardar({self.km: {ANIO: "abc"}})
        self.assertContains(respuesta, "1 casilla con error")
        self.assertContains(respuesta, "data-pendiente")
        self.assertFalse(ProgramacionIndicador.objects.exists())

    def test_sin_acumula_o_sin_formulado_no_guarda(self):
        for falta in ("acumula", "formulado", "meta"):
            with self.subTest(falta=falta):
                self.assertContains(self.guardar({self.km: {ANIO: "3"}}, **{falta: ""}), "con error")
        self.assertFalse(ProgramacionIndicador.objects.exists())

    def test_verificar_dice_si_cuadra_sin_guardar(self):
        def verificar(meta):
            return self.client.post(self.matriz, {**datos_fisica({self.km: {ANIO: "4", ANIO + 1: "6"}}, meta=meta),
                                                  "verificar": "1"})
        self.assertContains(verificar("10"), "Las vigencias cuadran con la meta total de cada indicador.")
        self.assertContains(verificar("7"), "la suma de las vigencias (10) tiene que ser la meta total (7)")
        self.assertFalse(ProgramacionIndicador.objects.exists())

    def test_las_metas_pdd(self):
        metas = list(MetaIndicador.objects.order_by("pk")[:2])
        self.assertEqual(len(metas), 2)
        datos = {**datos_fisica({self.km: {ANIO: "3"}}), f"meta_pdd-{self.km.pk}": ",".join(str(m.pk) for m in metas)}
        self.assertContains(self.client.post(self.guardar_url, datos), "Guardado: 1 nuevos.")
        self.assertEqual(list(self.proy.indicadores_programados.get().metas_pdd.order_by("pk")), metas)
        ventana = self.client.post(self.elegir + f"?tipo=meta_pdd&indicador={self.km.pk}&panel=fisica", datos)
        self.assertEqual(ventana.status_code, 200)

    def test_al_abrir_trae_lo_guardado(self):
        self.fisica("7", indicador=self.puentes, vigencia=ANIO + 1)
        respuesta = self.client.get(self.url, {"panel": "fisica"})
        self.assertContains(respuesta, f"Vigencia {ANIO + 1}")
        self.assertContains(respuesta, f'name="{self.casilla(ANIO + 1, self.puentes)}"')
        self.assertContains(respuesta, 'value="7"')

    def test_los_indicadores_del_producto_financiero_van_primero(self):
        self.programar("1000", producto=self.puente)
        html = self.client.post(self.elegir, {**datos_fisica({}, [ANIO]), "tipo": "indicador", "en": "0",
                                              "solo": "resultados"}).content.decode()
        self.assertTrue(html[html.index("<b>"):].startswith("<b>999010200</b>"))


class DosPersonasALaVez(ConPantalla):
    """Revision de codigo (17/12/2026): guardar desde una pagina abierta de antes borraba lo que otra persona agrego."""

    def huella(self, panel):
        html = self.client.get(self.url, {"panel": panel}).content.decode()
        return re.search(r'name="huella" value="([^"]+)"', html)[1]

    def test_la_financiera_no_borra_lo_de_otra_persona(self):
        self.programar("1000")
        huella = self.huella("financiera")
        self.programar("2000", fuente=self.otra)                          # otra persona, mientras tanto
        respuesta = self.guardar({self.casilla(): "1500", "huella": huella})
        self.assertContains(respuesta, "No se guardó nada: otra persona cambió esta programación")
        self.assertContains(respuesta, 'value="1500"')                   # lo digitado no se pierde
        self.assertContains(respuesta, "data-pendiente")
        self.assertEqual(self.total(), D("3000"))
        # Insistir desde la misma pagina tampoco guarda: hay que volver a abrirla
        self.assertContains(self.guardar({self.casilla(): "1500", "huella": huella}), "otra persona cambió")

    def test_la_fisica_tampoco(self):
        self.fisica("5")
        huella = self.huella("fisica")
        self.fisica("3", indicador=self.puentes)
        respuesta = self.client.post(self.guardar_url, {**datos_fisica({self.km: {ANIO: "6"}}), "huella": huella})
        self.assertContains(respuesta, "No se guardó nada: otra persona cambió esta programación")
        self.assertEqual(self.proy.indicadores_programados.count(), 2)

    def test_la_misma_persona_guarda_varias_veces_seguidas(self):
        huella = self.huella("financiera")
        for valor, mensaje in (("1000", "1 nuevos"), ("2000", "1 cambiados"), ("3000", "1 cambiados")):
            respuesta = self.guardar({self.casilla(): valor, "huella": huella})
            self.assertContains(respuesta, f"Guardado: {mensaje}.")
            huella = re.search(r'name="huella" value="([^"]+)"', respuesta.content.decode())[1]

    def test_el_cambio_en_la_otra_pestana_no_estorba(self):
        huella = self.huella("financiera")
        self.fisica("5")
        self.assertContains(self.guardar({self.casilla(): "1000", "huella": huella}), "Guardado: 1 nuevos.")


class Coincidencia(Base):
    """La financiera y la fisica deben coincidir por producto en el proyecto, no en cada vigencia."""

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("admin:siifweb_proyecto_programacion_financiera", args=(self.proy.pk,))
        self.guardar_url = reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,))
        self.matriz = reverse("admin:siifweb_proyecto_pf_matriz", args=(self.proy.pk,))

    def test_la_fisica_avisa_el_producto_sin_indicador(self):
        self.programar("1000")
        respuesta = self.client.get(self.url, {"panel": "fisica"})
        self.assertContains(respuesta, "Sin vigencias.")
        self.assertContains(respuesta, "No coincide con la programación financiera")
        self.assertContains(respuesta, "productos sin indicador en la física 9990101")

    def test_la_financiera_trae_el_producto_de_la_fisica_y_avisa(self):
        self.fisica("5", indicador=self.puentes)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "indicadores sin valor financiero de su producto 999010200")
        nueva = self.client.get(self.matriz, {"agregar_vigencia": ANIO})                     # trae 9990102
        self.assertContains(nueva, "<b>9990102</b>")

    def test_cuando_coinciden_no_avisa(self):
        self.programar("1000")
        self.fisica("5")
        for panel in ("financiera", "fisica"):
            with self.subTest(panel=panel):
                self.assertNotContains(self.client.get(self.url, {"panel": panel}), "no coinciden")

    def test_quitar_en_una_no_borra_la_otra_y_al_guardar_avisa(self):
        """Si alguien quita por error un indicador en la fisica, la financiera queda intacta."""
        self.programar("1000")
        self.programar("2000", fuente=self.otra)
        self.fisica("5")
        respuesta = self.client.post(self.guardar_url, {"panel": "fisica", "vigencias": [ANIO]})
        self.assertContains(respuesta, "Guardado: 1 borrados.")
        self.assertContains(respuesta, "no coinciden en ninguna vigencia: productos sin indicador en la física 9990101")
        self.assertFalse(ProgramacionFisica.objects.exists())
        self.assertEqual(ProgramacionFinanciera.objects.count(), 2)
        self.assertEqual(self.total(), D("3000"))

    def test_quitar_una_vigencia_en_la_financiera_no_borra_la_fisica(self):
        self.programar("1000")
        self.fisica("5")
        respuesta = self.client.post(self.guardar_url, {"panel": "financiera"})
        self.assertFalse(ProgramacionFinanciera.objects.exists())
        self.assertTrue(ProgramacionFisica.objects.exists())
        self.assertContains(respuesta, "indicadores sin valor financiero de su producto 999010100")

    def test_guardar_sin_coincidir_guarda_y_avisa(self):
        """Se puede llenar primero cualquiera: guarda, pero advierte."""
        respuesta = self.client.post(self.guardar_url, datos_fisica({self.puentes: {ANIO: "4"}}))
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        self.assertContains(respuesta, "indicadores sin valor financiero de su producto 999010200")
        self.assertTrue(ProgramacionFisica.objects.exists())

    def test_guardar_coincidiendo_no_avisa(self):
        self.programar("1000")
        respuesta = self.client.post(self.guardar_url, datos_fisica({self.km: {ANIO: "4"}}))
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        self.assertNotContains(respuesta, "no coinciden")

    def test_lo_que_la_otra_guardo_mientras_tanto_no_se_borra(self):
        """Guardar la fisica sin haber visto un producto de la financiera no lo borra de alla."""
        self.programar("1000")
        self.client.post(self.guardar_url, {"panel": "fisica", "vigencias": [ANIO]})
        self.assertTrue(ProgramacionFinanciera.objects.exists())

    def test_agregar_una_vigencia_financiera_trae_los_productos_de_la_fisica(self):
        self.fisica("5", indicador=self.puentes, vigencia=ANIO + 1)
        respuesta = self.client.get(self.matriz, {"panel": "financiera", "vigencias": [ANIO], f"productos-{ANIO}": [],
                                                  "agregar_vigencia": ANIO + 1})
        self.assertContains(respuesta, f'name="productos-{ANIO + 1}" value="{self.puente.pk}"')
        self.assertNotContains(respuesta, f'name="productos-{ANIO}" value="{self.puente.pk}"')   # la que ya estaba

    def test_las_vigencias_de_las_dos_pestanas_no_tienen_que_coincidir(self):
        """El caso real: fuentes programadas en dos vigencias y la meta fisica en la de en medio."""
        self.programar("1000")
        self.programar("2000", vigencia=ANIO + 2)
        self.fisica("5", vigencia=ANIO + 1)
        self.assertEqual(pf.descuadres(self.proy), {})
        for panel, propias, ajenas in (("financiera", (ANIO, ANIO + 2), (ANIO + 1,)),
                                       ("fisica", (ANIO + 1,), (ANIO, ANIO + 2))):
            with self.subTest(panel=panel):
                respuesta = self.client.get(self.url, {"panel": panel})
                self.assertNotContains(respuesta, "no coinciden")
                for v in propias:
                    self.assertContains(respuesta, f'name="vigencias" value="{v}"')
                for v in ajenas:
                    self.assertNotContains(respuesta, f'name="vigencias" value="{v}"')
        respuesta = self.client.post(self.guardar_url, datos_fisica({self.km: {ANIO + 1: "6"}}, meta="5"))
        self.assertContains(respuesta, "Guardado: 1 cambiados.")
        self.assertNotContains(respuesta, "no coinciden")

    def test_descuadres(self):
        self.programar("1000")
        self.fisica("5", indicador=self.puentes)
        self.assertEqual(pf.descuadres(self.proy), {"sin_fisica": ["9990101"], "sin_financiera": ["999010200"]})
        self.fisica("6")
        self.programar("7", producto=self.puente)
        self.assertEqual(pf.descuadres(self.proy), {})


class Permisos(Base):
    def usuario(self, *codigos):
        u = get_user_model().objects.create_user("u" + "".join(codigos)[:20], "u@b.co", "clave", is_staff=True)
        u.user_permissions.add(*Permission.objects.filter(codename__in=codigos))
        self.client.force_login(u)
        return u

    def test_sin_permiso_no_entra_ni_ve_el_boton(self):
        self.usuario("view_proyecto")
        url = reverse("admin:siifweb_proyecto_programacion_financiera", args=(self.proy.pk,))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,))), url)

    def test_solo_la_fisica(self):
        """Con permiso solo de la fisica: entra, ve solo esa pestana y no edita sin permiso de cambio."""
        self.usuario("view_proyecto", "view_programacionfisica")
        url = reverse("admin:siifweb_proyecto_programacion_financiera", args=(self.proy.pk,))
        self.assertContains(self.client.get(reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,))), url)
        respuesta = self.client.get(url, {"panel": "financiera"})
        self.assertContains(respuesta, 'name="panel" value="fisica"')
        self.assertNotContains(respuesta, "?panel=financiera")
        guardar = reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,))
        self.assertEqual(self.client.post(guardar, {"panel": "fisica", "vigencias": [ANIO]}).status_code, 403)

    def test_sin_los_permisos_del_indicador_programado_no_guarda_la_fisica(self):
        """Guardar la fisica crea y borra indicadores programados: pide tambien sus permisos."""
        de = lambda modelo: [f"{a}_{modelo}" for a in ("add", "change", "delete", "view")]
        guardar = reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,))
        u = self.usuario("view_proyecto", *de("programacionfisica"))
        self.assertEqual(self.client.post(guardar, datos_fisica({self.km: {ANIO: "4"}})).status_code, 403)
        u.user_permissions.add(*Permission.objects.filter(codename__in=de("programacionindicador")))
        self.assertContains(self.client.post(guardar, datos_fisica({self.km: {ANIO: "4"}})), "Guardado: 1 nuevos.")

    def test_solo_ver_consulta_pero_no_edita(self):
        self.programar("10")
        self.usuario("view_proyecto", "view_programacionfinanciera")
        url = reverse("admin:siifweb_proyecto_programacion_financiera", args=(self.proy.pk,))
        respuesta = self.client.get(url)
        self.assertContains(respuesta, 'value="10"')
        self.assertNotContains(respuesta, "hx-post")
        self.assertNotContains(respuesta, ">Guardar<")
        guardar = reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,))
        casilla = f"v-{ANIO}-{self.entidad.pk}-{self.fuente.pk}-{self.via.pk}"
        respuesta = self.client.post(guardar, {"vigencias": [ANIO], f"entidades-{ANIO}": [self.entidad.pk],
                                               f"fuentes-{ANIO}-{self.entidad.pk}": [self.fuente.pk],
                                               f"productos-{ANIO}": [self.via.pk], casilla: "5"})
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(ProgramacionFinanciera.objects.get().valor, D("10"))
