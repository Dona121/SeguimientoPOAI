# -*- coding: utf-8 -*-
"""La ficha de ejecucion: los dos paneles, lo que consulta cada uno y lo que dibuja."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from siifweb.models import BpinProceso, ContratoSecop, ProcesoSecop

from .fabricas import cadena, carga_secop, contrato_siifweb, fila, proyecto, sin_contrato



def estilos_de_la_ficha():
    """Desde el 5/12/2026 los estilos de la ficha estan en un archivo aparte (revision de codigo)."""
    with open(finders.find("css/ficha_proyecto.css"), encoding="utf-8") as archivo:
        return archivo.read()


class FichaBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")

    def setUp(self):
        self.client.force_login(self.usuario)

    def url(self, proy, panel=None):
        base = reverse("admin:siifweb_proyecto_ficha_ejecucion", args=(proy.pk,))
        return base + (f"?panel={panel}" if panel else "")

    def html(self, respuesta):
        return respuesta.content.decode("utf8", "replace")


class Paneles(FichaBase):
    def setUp(self):
        super().setUp()
        self.proy = proyecto()

    def test_sin_panel_muestra_siifweb(self):
        respuesta = self.client.get(self.url(self.proy))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["panel"], "siifweb")
        self.assertIn("Ejecución por vigencia", self.html(respuesta))
        self.assertNotIn("Cadena de ejecucion", self.html(respuesta))   # 2/12/2026, pedido del usuario

    def test_panel_secop(self):
        respuesta = self.client.get(self.url(self.proy, "secop"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["panel"], "secop")
        self.assertIn("Contratos en SECOP II", self.html(respuesta))

    def test_un_panel_desconocido_cae_en_siifweb(self):
        respuesta = self.client.get(self.url(self.proy, "inventado"))
        self.assertEqual(respuesta.context["panel"], "siifweb")

    def test_cada_panel_solo_calcula_lo_suyo(self):
        """El de SECOP no paga las quince consultas del de SIIFWEB, ni al reves."""
        secop = self.client.get(self.url(self.proy, "secop")).context
        siifweb = self.client.get(self.url(self.proy, "siifweb")).context
        self.assertIn("secop_contratos", secop)
        self.assertNotIn("filas", secop)
        self.assertNotIn("calendario", secop)
        self.assertIn("filas", siifweb)
        self.assertNotIn("secop_contratos", siifweb)

    def test_las_dos_pestanas_estan_en_los_dos_paneles(self):
        for panel in ("siifweb", "secop"):
            with self.subTest(panel=panel):
                html = self.html(self.client.get(self.url(self.proy, panel)))
                self.assertIn("?panel=siifweb", html)
                self.assertIn("?panel=secop", html)

    def test_proyecto_inexistente(self):
        base = reverse("admin:siifweb_proyecto_ficha_ejecucion", args=(999999,))
        self.assertEqual(self.client.get(base).status_code, 404)


class PanelSecop(FichaBase):
    def setUp(self):
        super().setUp()
        self.proy = proyecto()
        carga_secop([
            fila(),
            fila(**{"ID Proceso": "CO1.REQ.2", "ID Contrato": "CO1.PCCNTR.2",
                    "Referencia del Contrato": "CPS-002-2025", "ID Portafolio": "CO1.BDOS.2",
                    "Proceso de Compra": "CO1.BDOS.2", "Valor del Contrato": 1000000}),
            sin_contrato(**{"ID Proceso": "CO1.REQ.3", "ID Portafolio": "CO1.BDOS.3"}),
        ])

    def test_trae_los_contratos_del_proyecto(self):
        contexto = self.client.get(self.url(self.proy, "secop")).context
        self.assertEqual(contexto["secop_contratos"].count(), 2)
        self.assertEqual(contexto["secop_en_tramite"].count(), 1)

    def test_las_tarjetas_van_en_orden_del_tramite(self):
        tarjetas = self.client.get(self.url(self.proy, "secop")).context["secop_tarjetas"]
        self.assertEqual([t[0] for t in tarjetas],
                         ["Procesos en tramite", "Contratos en SECOP",
                          "Valor contratado", "Comprometido en SIIFWEB"])
        self.assertEqual(tarjetas[0][1], 1)                       # procesos en tramite
        self.assertEqual(tarjetas[1][1], 2)                       # contratos
        self.assertEqual(tarjetas[2][1], Decimal("10000000"))     # 9.000.000 + 1.000.000

    def test_el_contrato_de_dos_bpin_se_cuenta_una_vez_por_proyecto(self):
        """El contrato que financia dos BPIN no puede contarse dos veces."""
        proyecto(bpin="202500000000002", nombre="Otro")
        carga_secop([fila(), fila(**{"BPIN": "202500000000002"})])
        tarjetas = self.client.get(self.url(self.proy, "secop")).context["secop_tarjetas"]
        self.assertEqual(tarjetas[1][1], 1)
        self.assertEqual(tarjetas[2][1], Decimal("9000000"))

    def test_el_valor_no_se_multiplica_si_un_contrato_tiene_dos_filas_del_proyecto(self):
        """Defensa del grano: filtrar y sumar sobre la relacion multiplicaria el valor.

        Se arma a mano el caso que el join duplicaria (dos filas del mismo proyecto
        apuntando al mismo contrato); la vista resuelve por subconsulta de ids y por
        eso el contrato sigue contando una sola vez.
        """
        contrato = ContratoSecop.objects.get(referencia="CPS-001-2025")
        otro_proceso = ProcesoSecop.objects.create(id_proceso="CO1.REQ.99")
        BpinProceso.objects.create(bpin=self.proy.bpin, proyecto=self.proy,
                                   proceso=otro_proceso, contrato_secop=contrato)
        contexto = self.client.get(self.url(self.proy, "secop")).context
        self.assertEqual(contexto["secop_contratos"].count(), 2)
        self.assertEqual(contexto["secop_tarjetas"][2][1], Decimal("10000000"))

    def test_contraste_con_lo_comprometido_en_siifweb(self):
        cadena(self.proy, valor=Decimal("7000000.00"))
        tarjetas = self.client.get(self.url(self.proy, "secop")).context["secop_tarjetas"]
        self.assertEqual(tarjetas[3][1], Decimal("7000000.00"))

    def test_los_procesos_van_antes_que_los_contratos(self):
        html = self.html(self.client.get(self.url(self.proy, "secop")))
        self.assertLess(html.index("Procesos en tramite ("), html.index("Contratos en SECOP II ("))

    def test_dibuja_los_datos_del_contrato(self):
        html = self.html(self.client.get(self.url(self.proy, "secop")))
        self.assertIn("CPS-001-2025", html)
        self.assertIn("CO1.REQ.3", html)                      # el proceso en tramite
        self.assertIn("community.secop.gov.co", html)         # enlace al proceso

    def test_un_proyecto_sin_secop_muestra_los_mensajes_de_vacio(self):
        otro = proyecto(bpin="202600000000009", nombre="Sin contratacion")
        html = self.html(self.client.get(self.url(otro, "secop")))
        self.assertIn("no tiene contratos en SECOP II", html)
        self.assertIn("No hay procesos pendientes de adjudicar", html)

    def test_solo_muestra_lo_del_proyecto_que_se_esta_viendo(self):
        otro = proyecto(bpin="202600000000009", nombre="Sin contratacion")
        contexto = self.client.get(self.url(otro, "secop")).context
        self.assertEqual(contexto["secop_contratos"].count(), 0)
        self.assertEqual(contexto["secop_en_tramite"].count(), 0)


class PanelSiifweb(FichaBase):
    def setUp(self):
        super().setUp()
        self.proy = proyecto()
        _, self.rp, _ = cadena(self.proy)

    def test_el_modal_del_contrato_trae_su_calendario_de_pagos(self):
        """Las actas de cada contrato, una vez cada una aunque tenga dos imputaciones."""
        import json
        import re
        from datetime import date
        from html import unescape
        from django.utils.formats import date_format
        contrato_siifweb(self.proy, imputaciones=2, actas=2, compromiso=self.rp)
        contrato_siifweb(self.proy, imputaciones=1, actas=1, nro="77", valor_acta=Decimal("250000.00"))
        respuesta = self.client.get(self.url(self.proy, "siifweb"))
        por_numero = {c.nro_contrato: json.loads(c.actas_json) for c in respuesta.context["contratos"]}
        self.assertEqual(len(por_numero["2666"]), 2)
        self.assertEqual(len(por_numero["77"]), 1)
        primera = por_numero["2666"][0]
        self.assertEqual((primera["fecha"], primera["acta"], primera["valor"]),
                         (date_format(date(2025, 12, 1)), "1", "500.000"))
        botones = re.findall(r'data-siifweb-actas-detalle="([^"]*)"', self.html(respuesta))
        self.assertEqual(sorted(len(json.loads(unescape(b))) for b in botones), [1, 2])

    def test_el_pagado_del_contrato_no_se_duplica(self):
        """Dos imputaciones del proyecto por dos actas: el pagado son 1.000.000, no 2.000.000."""
        contrato_siifweb(self.proy, imputaciones=2, actas=2,
                         valor_acta=Decimal("500000.00"), compromiso=self.rp)
        contratos = self.client.get(self.url(self.proy, "siifweb")).context["contratos"]
        self.assertEqual(len(contratos), 1)
        self.assertEqual(contratos[0].pagado, Decimal("1000000.00"))
        self.assertEqual(contratos[0].n_actas, 2)

    def test_ya_no_hay_seccion_de_calendario_de_pagos(self):
        """El calendario va en el modal de cada contrato."""
        contrato_siifweb(self.proy, compromiso=self.rp)
        respuesta = self.client.get(self.url(self.proy, "siifweb"))
        self.assertNotIn("calendario", respuesta.context)
        # Solo queda el titulo de la seccion del modal, que arma el JavaScript
        self.assertNotIn('">Calendario de pagos', self.html(respuesta))

    def test_la_cadena_por_vigencia(self):
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        self.assertEqual(len(contexto["filas"]), 1)
        self.assertEqual(contexto["totales"]["obligado"], Decimal("10000000.00"))
        self.assertEqual([t[0] for t in contexto["totales_tarjetas"]],
                         ["Disponibilidad definitiva", "Comprometido", "Obligado", "Pagado"])

    def test_sin_textos_de_ayuda_en_tarjetas_ni_encabezados(self):
        """Pedido del usuario (1/12/2026): sin la nota bajo cada cifra, sin la linea bajo Contratos y
        Reservas, y sin el globo de ayuda de Indicadores de producto."""
        textos = ["cupo apartado en CDP", "contratado en firme", "recibido a satisfaccion",
                  "girado por tesoreria", "incluidos los convenios", "Lo que quedo comprometido al cierre",
                  "Como leer los indicadores", "Que es la cadena de ejecucion", "causad"]
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertIn("Disponibilidad definitiva", html)
        for texto in textos:
            self.assertNotIn(texto, html)
        html = self.html(self.client.get(self.url(self.proy, "secop")))
        self.assertIn("Comprometido en SIIFWEB", html)
        for texto in ["sin contrato adjudicado", "contratos electronicos adjudicados",
                      "suma del valor de esos contratos", "contraste: RP"]:
            self.assertNotIn(texto, html)

    def test_sin_la_nota_de_fechas_y_las_descargas_en_gris(self):
        """Pedido del usuario (2/12/2026): sin "CDPs por fecha de disponibilidad..." junto al filtro, y los
        botones de Excel y PDF en gris, sin cambio al pasar el mouse."""
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertNotIn("por fecha de disponibilidad", html)
        self.assertIn("Descargar Excel", html)
        css = estilos_de_la_ficha()
        estilo = css.split(".btn-pdf {", 1)[1].split("}", 1)[0]
        self.assertIn("color: var(--color-base-500)", estilo)
        self.assertNotIn("primary", estilo)
        self.assertIn(".btn-pdf:hover { color: var(--color-base-500); background: none; }", css)

    def test_el_objeto_del_registro_del_rp_se_muestra(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertIn("Objeto del registro", html)

    def test_la_seccion_de_obligaciones(self):
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        obligaciones = list(contexto["obligaciones_por_proyecto"])
        self.assertEqual(len(obligaciones), 1)
        obligacion = obligaciones[0]
        self.assertEqual(obligacion.vigencia, 2025)
        self.assertEqual(obligacion.nro_obligacion, "1")
        self.assertEqual(obligacion.valor_obli, Decimal("10000000.00"))
        self.assertEqual(obligacion.tipo_orden_gasto.nombre, "CONTRATO")
        self.assertEqual(obligacion.objeto_oblig, "Objeto de la obligacion")
        self.assertEqual(obligacion.beneficiario.nombre, "Contratista de prueba")
        self.assertEqual(obligacion.beneficiario.codigo, "1005639763")
        self.assertEqual(contexto["obligaciones_por_proyecto_total"], Decimal("10000000.00"))
        # El pagado sale de la columna PAGOS del consolidado: la cadena paga la mitad
        self.assertEqual(obligacion.pagado_obli, Decimal("5000000.00"))
        self.assertEqual(contexto["obligaciones_por_proyecto_pagado"], Decimal("5000000.00"))
        # Saldo = valor - pagado, de la columna SALDO_OBLI
        self.assertEqual(obligacion.saldo_oblig, Decimal("5000000.00"))
        self.assertEqual(contexto["obligaciones_por_proyecto_saldo"], Decimal("5000000.00"))

    def test_el_beneficiario_se_dibuja_con_su_nit(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertIn("Contratista de prueba", html)
        self.assertIn("1005639763", html)

    def test_el_objeto_propio_manda_sobre_el_del_rp(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertIn("Objeto de la obligacion", html)

    def test_si_la_obligacion_no_trae_objeto_se_muestra_el_del_rp(self):
        """Las cargas anteriores a la columna OBJETO_OBLIG no tienen objeto propio."""
        from siifweb.models import Obligacion
        Obligacion.objects.update(objeto_oblig="")
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        obligacion = list(contexto["obligaciones_por_proyecto"])[0]
        self.assertEqual(obligacion.objeto_oblig, "")
        self.assertEqual(obligacion.objeto_rp, "Objeto del registro")
        # Aparece dos veces: en la fila del RP y, por el respaldo, en la de la obligacion
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertEqual(html.count("Objeto del registro"), 2)

    def test_cdps_rps_y_obligaciones_muestran_su_centro_de_costo(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        tablas = html[html.index("CDPs ("):html.index("Fuentes de financiación")]
        self.assertEqual(tablas.count("Centro de costo"), 3)
        self.assertEqual(tablas.count("Infraestructura"), 3)

    def test_la_seccion_de_obligaciones_se_dibuja_debajo_de_los_rps(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertIn("Obligaciones (1)", html)
        self.assertLess(html.index("RPs ("), html.index("Obligaciones (1)"))
        self.assertLess(html.index("Obligaciones (1)"), html.index("Fuentes de financiación"))
        for encabezado in ("Número obligación", "Fecha obligación", "Objeto", "Beneficiario",
                           "NIT", "Tipo de orden de gasto", "Valor obligación definitiva",
                           "Pagado"):
            with self.subTest(columna=encabezado):
                self.assertIn(encabezado, html)

    def test_el_valor_de_la_obligacion_no_se_multiplica(self):
        """Dos imputaciones del proyecto en la misma obligacion se suman, no se duplican."""
        from siifweb.models import ObligacionImputacion
        imputacion = ObligacionImputacion.objects.get()
        ObligacionImputacion.objects.create(
            obligacion=imputacion.obligacion, compromiso=imputacion.compromiso,
            rubro=imputacion.rubro, fuente=imputacion.fuente, proyecto=self.proy,
            valor_obligacion=Decimal("2000000.00"), saldo_obli=Decimal("2000000.00"),
            pagos=Decimal("0.00"))
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        obligaciones = list(contexto["obligaciones_por_proyecto"])
        self.assertEqual(len(obligaciones), 1)
        self.assertEqual(obligaciones[0].valor_obli, Decimal("12000000.00"))
        # El pagado tampoco: 5.000.000 de la primera imputacion mas 0 de la segunda
        self.assertEqual(obligaciones[0].pagado_obli, Decimal("5000000.00"))
        # Y el saldo: 5.000.000 de la primera mas 2.000.000 de la segunda
        self.assertEqual(obligaciones[0].saldo_oblig, Decimal("7000000.00"))

    def test_no_muestra_las_obligaciones_de_otro_proyecto(self):
        otro = proyecto(bpin="202600000000009", nombre="Otro")
        cadena(otro, valor=Decimal("3000000.00"), nro="2")
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        self.assertEqual(len(list(contexto["obligaciones_por_proyecto"])), 1)
        self.assertEqual(contexto["obligaciones_por_proyecto_total"], Decimal("10000000.00"))
        self.assertEqual(contexto["obligaciones_por_proyecto_pagado"], Decimal("5000000.00"))

    def test_el_saldo_va_entre_el_valor_y_el_pagado(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        tabla = html[html.index("Obligaciones (1)"):html.index("Fuentes de financiación")]
        valor = tabla.index("Valor obligación definitiva")
        saldo = tabla.index(">Saldo</th>")
        pagado = tabla.index(">Pagado</th>")
        self.assertLess(valor, saldo)
        self.assertLess(saldo, pagado)

    def test_el_pagado_de_la_obligacion_se_dibuja_en_su_fila(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        tabla = html[html.index("Obligaciones (1)"):html.index("Fuentes de financiación")]
        self.assertRegex(tabla, r"5[.,]000[.,]000")

    def test_mas_contratos_no_significan_mas_consultas(self):
        """El modal muestra dependencia e interventor: sin select_related seria N+1."""
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        contrato_siifweb(self.proy, compromiso=self.rp)
        with CaptureQueriesContext(connection) as una:
            self.client.get(self.url(self.proy, "siifweb"))

        for numero in ("3000", "3001", "3002"):
            contrato_siifweb(self.proy, compromiso=self.rp, nro=numero)
        with CaptureQueriesContext(connection) as cuatro:
            self.client.get(self.url(self.proy, "siifweb"))

        self.assertEqual(len(cuatro.captured_queries), len(una.captured_queries))


class TablaDeReservas(FichaBase):
    """Una reserva con dos imputaciones del proyecto y una de otro proyecto."""

    def setUp(self):
        super().setUp()
        from datetime import date

        from siifweb.models import Reserva, ReservaImputacion

        from .fabricas import catalogos, tercero
        self.proy = proyecto()
        cdp, _, _ = cadena(self.proy, vigencia=2024)
        rubro, fuente, _ = catalogos()
        reserva = Reserva.objects.create(vigencia=2025, nro_reserva="12", fecha_reserva=date(2025, 1, 2),
                                         beneficiario=tercero(), objeto_reserva="Objeto de la reserva",
                                         acto_admon="CONTRATO 45")

        def imputar(proy, definitivo, obligado, pagado):
            ReservaImputacion.objects.create(
                reserva=reserva, cdp_origen=cdp, rubro=rubro, fuente=fuente, proyecto=proy,
                valor_reserva=definitivo, valor_reserva_def=definitivo, obligaciones_reserva=obligado,
                pagos_reserva=pagado, saldo_reserva=definitivo - obligado)

        imputar(self.proy, Decimal("1000000"), Decimal("600000"), Decimal("500000"))
        imputar(self.proy, Decimal("400000"), Decimal("100000"), Decimal("100000"))
        imputar(proyecto(bpin="202500000000002"), Decimal("9000000"), Decimal("0"), Decimal("0"))

    def test_una_fila_por_reserva_con_lo_del_proyecto(self):
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        reservas = list(contexto["reservas"])
        self.assertEqual(len(reservas), 1)
        r = reservas[0]
        self.assertEqual((r.definitivo, r.obligado, r.pagado, r.saldo),
                         (Decimal("1400000"), Decimal("700000"), Decimal("600000"), Decimal("700000")))
        self.assertEqual(contexto["reservas_total"]["definitivo"], Decimal("1400000"))

    def test_dibuja_las_columnas_pedidas(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        tabla = html[html.index("Reservas (1)"):]
        for texto in ("Vigencia", "Número reserva", "Fecha reserva", "Beneficiario", "Objeto",
                      "Acto administrativo", "Valor reserva definitivo", "Obligaciones", "Pagos",
                      "Saldo reserva", "Contratista de prueba", "Objeto de la reserva", "CONTRATO 45",
                      "1.400.000", "700.000", "600.000"):
            with self.subTest(texto=texto):
                self.assertIn(texto, tabla)

    def test_el_numero_abre_el_modal_con_cdp_rubro_y_fuente(self):
        import json
        from html import unescape
        import re
        respuesta = self.client.get(self.url(self.proy, "siifweb"))
        reserva = respuesta.context["reservas"][0]
        lineas = json.loads(reserva.lineas_json)
        self.assertEqual(len(lineas), 2)   # la del otro proyecto no entra
        self.assertEqual({l["cdp"] for l in lineas}, {"1/2024"})
        self.assertEqual(sorted(l["definitivo"] for l in lineas), ["1.000.000", "400.000"])
        self.assertTrue(all(l["rubro"] and l["rubro_nombre"] and l["fuente"] for l in lineas))
        # El atributo va escapado en el HTML: se busca asi y se desescapa su valor
        boton = re.search(r'<button[^>]*data-tipo="reserva"[^>]*>', self.html(respuesta), re.S).group(0)
        self.assertIn('data-titulo="Reserva 12/2025"', boton)
        self.assertIn('class="ver-detalle', boton)   # el ojo avisa que hay detalle
        self.assertIn(reverse("admin:siifweb_reserva_change", args=(reserva.pk,)), boton)
        valor = re.search(r'data-reserva-lineas="([^"]*)"', boton).group(1)
        self.assertEqual(json.loads(unescape(valor)), lineas)

    def test_sin_reservas_lo_dice(self):
        html = self.html(self.client.get(self.url(proyecto(bpin="202500000000003"), "siifweb")))
        self.assertIn("Este proyecto no dejo reservas.", html)


class Plantilla(FichaBase):
    """Detalles de la plantilla que ya fallaron una vez."""

    def test_el_encabezado_trae_el_responsable_sin_ejecuta(self):
        """Sin "Ejecuta:" desde el 28/11/2026 (pedido del usuario), como el PDF."""
        from siifweb.models import DependenciaResponsable
        proy = proyecto(bpin="202500000000009",
                        dependencia_responsable=DependenciaResponsable.objects.create(nombre="Hacienda"))
        html = self.html(self.client.get(self.url(proy, "siifweb")))
        self.assertNotIn("Ejecuta:", html)
        self.assertIn("<div>Responsable: Hacienda</div>", html)

    def setUp(self):
        super().setUp()
        self.proy = proyecto()
        carga_secop([fila(), sin_contrato(**{"ID Proceso": "CO1.REQ.3"})])
        contrato_siifweb(self.proy)

    def test_los_comentarios_no_se_imprimen(self):
        for panel in ("siifweb", "secop"):
            with self.subTest(panel=panel):
                html = self.html(self.client.get(self.url(self.proy, panel)))
                self.assertNotIn("Dos fuentes, dos paneles", html)
                self.assertNotIn("{#", html)
                self.assertNotIn("{%", html)

    def test_el_modal_esta_una_sola_vez_en_cada_panel(self):
        for panel in ("siifweb", "secop"):
            with self.subTest(panel=panel):
                html = self.html(self.client.get(self.url(self.proy, panel)))
                self.assertEqual(html.count('id="modal-detalle"'), 1)
                self.assertEqual(html.count('id="modal-detalle-cuerpo"'), 1)
                self.assertIn("css/ficha_proyecto.css", html)   # los estilos de las celdas, desde el 5/12/2026 aparte
                self.assertIn("#modal-detalle .celda", estilos_de_la_ficha())

    def test_cada_panel_alimenta_el_modal_con_sus_datos(self):
        secop = self.html(self.client.get(self.url(self.proy, "secop")))
        self.assertIn("data-contrato-valor", secop)
        self.assertIn("data-proceso-publicacion", secop)
        self.assertNotIn('data-tipo="siifweb"', secop)

        siifweb = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertIn('data-tipo="siifweb"', siifweb)
        self.assertIn("data-siifweb-pagado", siifweb)
        self.assertIn("data-siifweb-interventor", siifweb)
        self.assertNotIn("data-contrato-valor", siifweb)

    def test_las_ayudas_estan_en_los_dos_paneles(self):
        secop = self.html(self.client.get(self.url(self.proy, "secop")))
        siifweb = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertEqual(secop.count('class="ayuda'), 2)
        # 6 desde el 1/12/2026: sin el globo de la cadena de ejecucion (pedido del usuario)
        self.assertEqual(siifweb.count('class="ayuda'), 6)
        self.assertEqual(secop.count('class="globo'), 2)
        self.assertEqual(siifweb.count('class="globo'), 6)
        self.assertIn("se reciben las ofertas y se adjudica", secop)
        self.assertIn("aparta el cupo antes de contratar", siifweb)

    def test_las_tablas_largas_se_limitan_en_alto(self):
        secop = self.html(self.client.get(self.url(self.proy, "secop")))
        siifweb = self.html(self.client.get(self.url(self.proy, "siifweb")))
        self.assertEqual(secop.count('style="max-height:26rem"'), 2)
        # CDPs, RPs y obligaciones, y mas aun las reservas, son mas altas que las demas
        self.assertEqual(siifweb.count('style="max-height:26rem"'), 1)
        self.assertEqual(siifweb.count('style="max-height:30rem"'), 3)
        self.assertEqual(siifweb.count('style="max-height:34rem"'), 1)
        self.assertEqual(secop.count("position:sticky;top:0"), 2)
        self.assertEqual(siifweb.count("position:sticky;top:0"), 5)

    def test_el_texto_del_cruce_por_bpin(self):
        html = self.html(self.client.get(self.url(self.proy, "secop")))
        self.assertIn("SECOP no cuenta con una columna que especifique", html)
        self.assertIn("solo se hace el cruce a nivel de BPIN", html)


class FiltroDeFechas(FichaBase):
    """La cadena de prueba: CDP del 15/01, RP del 01/02 y obligacion del 01/03 de 2025."""

    def setUp(self):
        super().setUp()
        self.proy = proyecto()
        cadena(self.proy)

    def ficha(self, **fechas):
        return self.client.get(self.url(self.proy), {"panel": "siifweb", **fechas})

    def cuantos(self, contexto):
        return (len(contexto["cdps_proyecto"]), len(contexto["rps_por_proyecto"]),
                len(contexto["obligaciones_por_proyecto"]))

    def test_sin_fechas_trae_todo(self):
        self.assertEqual(self.cuantos(self.ficha().context), (1, 1, 1))

    def test_cada_tabla_se_corta_por_su_propia_fecha(self):
        # Desde el 20/01 queda fuera el CDP (15/01), pero no el RP ni la obligacion
        self.assertEqual(self.cuantos(self.ficha(desde="2025-01-20").context), (0, 1, 1))
        # Hasta el 15/02 queda fuera la obligacion (01/03)
        self.assertEqual(self.cuantos(self.ficha(hasta="2025-02-15").context), (1, 1, 0))
        # Entre el 20/01 y el 15/02 solo queda el RP
        self.assertEqual(self.cuantos(self.ficha(desde="2025-01-20", hasta="2025-02-15").context),
                         (0, 1, 0))

    def test_los_limites_del_rango_se_incluyen(self):
        contexto = self.ficha(desde="2025-01-15", hasta="2025-03-01").context
        self.assertEqual(self.cuantos(contexto), (1, 1, 1))

    def test_los_totales_de_las_tablas_siguen_al_filtro(self):
        contexto = self.ficha(desde="2025-01-20", hasta="2025-02-15").context
        self.assertEqual(contexto["cdps_proyecto_total"], 0)
        self.assertEqual(contexto["rps_por_proyecto_total"], Decimal("10000000.00"))
        self.assertEqual(contexto["obligaciones_por_proyecto_total"], 0)
        self.assertEqual(contexto["obligaciones_por_proyecto_pagado"], 0)
        self.assertEqual(contexto["obligaciones_por_proyecto_saldo"], 0)

    def test_las_tarjetas_y_la_cadena_por_vigencia_no_se_filtran(self):
        contexto = self.ficha(desde="2026-01-01").context
        self.assertEqual(self.cuantos(contexto), (0, 0, 0))
        self.assertEqual(contexto["totales"]["obligado"], Decimal("10000000.00"))
        self.assertEqual(len(contexto["filas"]), 1)

    def test_una_fecha_invalida_se_ignora(self):
        respuesta = self.ficha(desde="no-es-fecha", hasta="2025-13-45")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.cuantos(respuesta.context), (1, 1, 1))

    def test_el_formulario_conserva_las_fechas_y_el_panel(self):
        html = self.html(self.ficha(desde="2025-01-20", hasta="2025-02-15"))
        self.assertIn('name="desde" id="ficha-desde" class="in" value="2025-01-20"', html)
        self.assertIn('value="2025-02-15"', html)
        self.assertIn('<input type="hidden" name="panel" value="siifweb">', html)
        self.assertIn('href="?panel=siifweb"', html)       # Limpiar
        self.assertLess(html.index('id="filtro-fechas"'), html.index("CDPs ("))

    def test_el_panel_de_secop_no_muestra_el_filtro(self):
        html = self.html(self.client.get(self.url(self.proy, "secop")))
        self.assertNotIn('id="filtro-fechas"', html)


class FormatoDeFechas(FichaBase):
    def test_la_fecha_de_la_obligacion_va_en_el_mismo_formato_que_cdp_y_rp(self):
        from datetime import date
        from django.utils.formats import date_format
        proy = proyecto()
        cadena(proy)   # CDP del 15/01, RP del 01/02 y obligacion del 01/03 de 2025
        html = self.html(self.client.get(self.url(proy, "siifweb")))
        cdps = html[html.index("CDPs ("):html.index("RPs (")]
        rps = html[html.index("RPs ("):html.index("Obligaciones (")]
        obligaciones = html[html.index("Obligaciones ("):html.index("Fuentes de financiación")]
        self.assertIn(date_format(date(2025, 1, 15)), cdps)
        self.assertIn(date_format(date(2025, 2, 1)), rps)
        self.assertIn(date_format(date(2025, 3, 1)), obligaciones)
        self.assertNotIn("2025-03-01", obligaciones)

    def test_la_firma_del_contrato_de_siifweb_va_en_el_mismo_formato(self):
        from datetime import date
        from django.utils.formats import date_format
        proy = proyecto()
        _, rp, _ = cadena(proy)
        contrato_siifweb(proy, compromiso=rp)   # firmado el 31/10/2025
        html = self.html(self.client.get(self.url(proy, "siifweb")))
        contratos = html[html.index("Contratos ("):html.index("Reservas (")]
        self.assertIn(date_format(date(2025, 10, 31)), contratos)
        self.assertNotIn("2025-10-31", contratos)


class FuentesDeFinanciacion(FichaBase):
    """Cada fuente con lo comprometido, lo obligado y lo pagado del proyecto."""

    def setUp(self):
        super().setUp()
        from siifweb.models import Obligacion, ObligacionImputacion
        self.proy = proyecto(bpin="202500000000011")
        _, rp, obligacion = cadena(self.proy)   # 10.000.000 obligado, 5.000.000 pagado
        # Una segunda obligacion del mismo RP: si comprometido y obligado se sumaran en
        # un mismo join, el comprometido saldria doble
        imputacion = obligacion.obligaciones_imputadas.get()
        segunda = Obligacion.objects.create(
            centro_costo=obligacion.centro_costo, tipo_orden_gasto=obligacion.tipo_orden_gasto,
            vigencia=2025, nro_obligacion="9", fecha_obli=obligacion.fecha_obli)
        ObligacionImputacion.objects.create(
            obligacion=segunda, compromiso=rp, rubro=imputacion.rubro, fuente=imputacion.fuente,
            proyecto=self.proy, valor_obligacion=Decimal("2000000.00"),
            saldo_obli=Decimal("0.00"), pagos=Decimal("2000000.00"))
        # Lo de otro proyecto no entra
        cadena(proyecto(bpin="202500000000012", nombre="Otro"), valor=Decimal("3000000.00"), nro="2")

    def test_suma_comprometido_obligado_y_pagado_sin_duplicar(self):
        contexto = self.client.get(self.url(self.proy, "siifweb")).context
        [fuente] = contexto["fuentes_por_proyecto"]
        self.assertEqual(fuente.valor_comprometido, Decimal("10000000.00"))
        self.assertEqual(fuente.valor_obligado, Decimal("12000000.00"))
        self.assertEqual(fuente.valor_pagado, Decimal("7000000.00"))
        self.assertEqual(contexto["fuentes_por_proyecto_total"],
                         {"comprometido": Decimal("10000000.00"), "obligado": Decimal("12000000.00"),
                          "pagado": Decimal("7000000.00")})

    def test_la_tabla_trae_las_columnas_y_el_total(self):
        html = self.html(self.client.get(self.url(self.proy, "siifweb")))
        tabla = html[html.index("Fuentes de financiación ("):]
        tabla = tabla[:tabla.index("</table>")]
        self.assertLess(tabla.index("Valor comprometido"), tabla.index("Valor obligado"))
        self.assertLess(tabla.index("Valor obligado"), tabla.index("Valor pagado"))
        pie = tabla[tabla.index("<tfoot"):]
        for valor in ("10", "12", "7"):
            self.assertRegex(pie, valor + r"[.,]000[.,]000")
