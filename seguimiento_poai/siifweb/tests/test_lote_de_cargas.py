# -*- coding: utf-8 -*-
"""Todos los reportes de la rutina de cargue procesados juntos, con la accion "Procesar" del admin.

Pedido del usuario (12/12/2026): comprobar que los consolidados (disponibilidades, compromisos,
obligaciones y reservas), el historial, SECOP II y la ficha del PIIP se pueden subir y procesar en
una sola tanda. Las pruebas de OrdenDeProceso (test_admin_y_sistema.py) solo anotan el orden con el
procesamiento simulado; aqui cada archivo se procesa de verdad y se revisa que todo quede enlazado
con el mismo proyecto.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase

from siifweb import cargas
from siifweb.models import (BpinProceso, CargaReporte, CdpImputacion, CompromisoImputacion, ContratoActa,
                            ContratoImputacion, FormulacionProyecto, ObligacionImputacion, Proyecto,
                            ReservaImputacion)

from . import fabricas
from .fabricas import libro_plano, subir
from .test_formulacion_piip import fila as fila_piip

BPIN = "202500000000001"
SIN_SIIFWEB = "202500000000099"       # esta en el PIIP pero no tiene documentos en SIIFWEB
IMPUTACION = {"IDENTIFICACION_PRESUPUESTAL": "2.3.2.02.02.008", "NOMBRE_RUBRO": "Servicios de construccion",
              "FONDO": 1, "NOMBRE_FONDO": "Recursos propios", "PROYECTO": int(BPIN)}

CDP_2024 = {"NRO_CDP": 10, "FECHA_DISP": "10/11/2024", "OBJETO_CERT": "Obra de la reserva", "ID_CENTROCOSTO": 16,
            "SOLICITANTE": "Secretaria De Infraestructura", "VALOR_CERTIFICADO": "500000",
            "VALOR_DISPONIBILIDAD_DEF": "500000", "SALDO_CERTF": "0", **IMPUTACION}
CDP_2025 = {**CDP_2024, "NRO_CDP": 1, "FECHA_DISP": "15/01/2025", "OBJETO_CERT": "Obra de la vigencia",
            "VALOR_CERTIFICADO": "1000000", "VALOR_DISPONIBILIDAD_DEF": "1000000"}
RP_2025 = {"NRO_RP": 5, "FECHA_REG": "20/01/2025", "ACTO_ADMON": "Contrato de obra 1", "OBJETO_REG": "Obra",
           "CCOSTO": 16, "SOLICITANTE": "Secretaria De Infraestructura", "NRODOC_CDP": 1,
           "VALOR_REGISTRO": "1000000", "VALOR_COMPROMISO_DEF": "1000000", "SALDO_RP": "600000", **IMPUTACION}
OBLIGACION_2025 = {"NRO_OBLIGACION": 7, "FECHA_OBLI": "20/03/2025", "OBJETO_OBLIG": "Primer pago", "NIT": "900123456",
                   "BENEFICIARIO": "Constructora de prueba", "TIPO_ORDEN_GASTO": "Orden de pago",
                   "NRO_ORDEN_GASTO": 70, "PREFIJO_ORDEN": "OP", "ORDEN_PAGO": 70, "CCOSTO": 16,
                   "NOMBRE_CCOSTO": "Secretaria De Infraestructura", "NRO_RP": 5, "VALOR_OBLI_DEF": "400000",
                   "SALDO_OBLI": "0", "PAGOS": "400000", **IMPUTACION}
RESERVA_2025 = {"NRO_RESERVA": 3, "FECHA_RESERVA": "02/01/2025", "NIT": "900123456",
                "BENEFICIARIO": "Constructora de prueba", "OBJETO_RESERVA": "Obra de la reserva",
                "ACTO_ADMON": "Contrato 2024", "NUMERO_CDP": 10, "VALOR_RESERVA": "500000",
                "VALOR_RESERVA_DEF": "500000", "OBLIGACIONES_RESERVA": "0", "PAGOS_RESERVA": "0",
                "SALDO_RESERVA": "500000", **IMPUTACION}
# El historial: la fila de la imputacion (el RP 5 de 2025) y la de un pago del mismo contrato
CONTRATO = {"TIPO_CONTRATO": "Contrato de obra", "NRO_CONTRATO": "CO-001-2025", "FECHA_FIRMA": "20/01/2025",
            "TERCERO": "900123456", "CONTRATISTA": "Constructora de prueba", "INTERVENTOR": "Interventoria",
            "DESCRIPCION": "Obra de prueba", "VALOR_CONTRATO": "1000000", "FECHA_INICIO": "01/02/2025",
            "FECHA_FINAL1": "30/11/2025", "DIVISION2": 16, "NOMBRE": "Secretaria De Infraestructura",
            "VALOR_PAGO": "0", "NRO_ORDEN": None, "TIPO_ORDEN": None, "CONCEPTO": None, "FECHA_PAGO": None,
            "NRODOC_ACTA": None, "NRO_COMPROBANTEPPTAL": None, "PREFIJO": None, "NRODOC": None,
            "RUBRO": "2.3.2.02.02.008", "NOMBRERUBRO": "Servicios de construccion", "RECURSO": 1,
            "NOMBRE_RECURSO": "Recursos propios", "PROYECTO": int(BPIN), "NOMBRE_PROYECTO": "Vía de prueba",
            "ID_CENTROCOSTO": 16, "NOMBRE_CC": "Secretaria De Infraestructura"}
HISTORIAL = [{**CONTRATO, "NRO_COMPROBANTEPPTAL": "55", "PREFIJO": "2025", "NRODOC": "5"},
             {**CONTRATO, "VALOR_PAGO": "400000", "NRO_ORDEN": "70", "TIPO_ORDEN": "Orden de pago",
              "CONCEPTO": "Primer pago", "FECHA_PAGO": "25/03/2025", "NRODOC_ACTA": "1"}]


class LoteCompleto(TestCase):
    """Los ocho archivos de una rutina (dos vigencias de CDP por la reserva) subidos al reves y procesados
    juntos: cada uno termina Procesado y la cadena queda enlazada con el mismo proyecto."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_superuser("lote", "lote@sucre.gov.co", "clave")
        # Al reves del orden que exigen los FK: la accion tiene que ordenarlos sola
        datos_piip = fabricas.libro([fila_piip(BPIN=BPIN), fila_piip(BPIN=SIN_SIIFWEB)], tabla="InfoGeneral",
                                    hoja="IndicadoresPIIP", columnas=cargas.COLUMNAS_PIIP).getvalue()
        for tipo, vigencia, datos in (("piip", None, datos_piip),
                                      ("secop", None, fabricas.libro([fabricas.fila(BPIN=BPIN)]).getvalue()),
                                      ("historial", None, libro_plano(HISTORIAL)),
                                      ("reservas", 2025, libro_plano([RESERVA_2025])),
                                      ("obligaciones", 2025, libro_plano([OBLIGACION_2025])),
                                      ("compromisos", 2025, libro_plano([RP_2025])),
                                      ("cdp", 2025, libro_plano([CDP_2025])),
                                      ("cdp", 2024, libro_plano([CDP_2024]))):
            subir(tipo, vigencia, datos, procesar=False)
        cls.orden = fabricas.procesar_con_la_accion(cls.usuario)

    def test_todas_quedan_procesadas_en_el_orden_de_los_fk(self):
        self.assertEqual(self.orden, [("cdp", 2024), ("cdp", 2025), ("compromisos", 2025), ("obligaciones", 2025),
                                      ("reservas", 2025), ("historial", None), ("secop", None), ("piip", None)])
        for carga in CargaReporte.objects.all():
            self.assertEqual(carga.estado, CargaReporte.Estado.PROCESADO, f"{carga.tipo_reporte}: {carga.mensaje}")

    def test_la_cadena_queda_enlazada_con_el_mismo_proyecto(self):
        proyecto = Proyecto.objects.get(bpin=BPIN)
        self.assertEqual(proyecto.nombre, "Vía de prueba")          # el nombre llega por el historial
        cdp = CdpImputacion.objects.get(proyecto=proyecto, cdp__vigencia=2025)
        rp = CompromisoImputacion.objects.get(proyecto=proyecto)
        self.assertEqual(rp.cdp, cdp.cdp)
        self.assertEqual(ObligacionImputacion.objects.get(proyecto=proyecto).compromiso, rp.compromiso)
        reserva = ReservaImputacion.objects.get(proyecto=proyecto)
        self.assertEqual(reserva.cdp_origen, CdpImputacion.objects.get(cdp__vigencia=2024).cdp)
        contrato = ContratoImputacion.objects.get(proyecto=proyecto)
        self.assertEqual(contrato.compromiso, rp.compromiso)
        self.assertEqual(ContratoActa.objects.filter(contrato=contrato.contrato).count(), 1)
        self.assertEqual(BpinProceso.objects.get(bpin=BPIN).proyecto, proyecto)

    def test_la_ficha_se_enlaza_al_proyecto_que_crearon_los_consolidados(self):
        self.assertEqual(FormulacionProyecto.objects.get(bpin=BPIN).proyecto, Proyecto.objects.get(bpin=BPIN))
        self.assertIsNone(FormulacionProyecto.objects.get(bpin=SIN_SIIFWEB).proyecto)
        piip = CargaReporte.objects.get(tipo_reporte="piip")
        self.assertIn("2 proyectos (1 con documentos en SIIFWEB)", piip.mensaje)
        self.assertIn(f"1 BPIN del PIIP sin documentos en SIIFWEB: {SIN_SIIFWEB}", piip.mensaje)

    def test_procesar_el_lote_otra_vez_deja_lo_mismo(self):
        """Volver a seleccionar todo y procesar (por ejemplo, tras un corte a los 2 minutos) no duplica nada."""
        def filas():
            return {m.__name__: m.objects.count()
                    for m in (CdpImputacion, CompromisoImputacion, ObligacionImputacion, ReservaImputacion,
                              ContratoImputacion, BpinProceso, FormulacionProyecto, Proyecto)}

        antes = filas()
        fabricas.procesar_con_la_accion(self.usuario)
        self.assertEqual(filas(), antes)
        self.assertFalse(CargaReporte.objects.exclude(estado=CargaReporte.Estado.PROCESADO).exists())

