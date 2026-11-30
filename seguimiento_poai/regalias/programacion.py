"""Programacion de un proyecto de regalias por vigencia: financiera y fisica.

Desde el 30/11/2026 es la misma logica de SIIFWEB (siifweb.programacion_financiera): las dos apps
programan por producto (financiera) e indicador (fisica) del catalogo PIIP. Aqui solo cambia el
orden de las fuentes en el buscador: primero las de regalias. Las vistas son las de
siifweb.programacion_admin; despues de guardar, el admin recalcula el proyecto (fuentes, valores,
indicador MGA) con servicios.guardar_proyecto, que deja el cambio en el historial con el usuario.
"""
from siifweb.models import Fuente
from siifweb.programacion_financiera import (CERO, PLURAL, POR_PAGINA, SIN_ENTIDAD, cambiar_estado,  # noqa: F401
                                             descuadres, digitados_de, en_casilla, estado_de, estado_guardado,
                                             guardar, guardar_fisica, leer_valor, marcadas, matriz, matriz_fisica,
                                             mensaje_descuadre, productos_de_la_fisica, productos_financieros,
                                             versiones_del_catalogo, vigencias_validas)
from siifweb.programacion_financiera import opciones as _opciones

FUENTES_PRIMERO = Fuente.Tipo.REGALIAS


def opciones(tipo, texto="", excluir=(), pagina=1, marcados=()):
    """El listado de la ventana para agregar, con las fuentes de regalias primero."""
    return _opciones(tipo, texto, excluir, pagina, marcados, fuentes_primero=FUENTES_PRIMERO)
