"""Programacion de un proyecto de regalias por vigencia: financiera y fisica.

Es la misma logica de SIIFWEB (siifweb.programacion_financiera y siifweb.programacion_fisica, donde esta explicada). La
fisica nacio aqui (4/12/2026) y paso alla el 17/12/2026, cuando SIIFWEB la tomo. La financiera de regalias no va por
producto (el equipo determino que no hace falta, 30/11/2026): la logica lo sabe por el modelo (con_producto). Las
vistas son las de siifweb.programacion_admin; despues de guardar, el admin recalcula el proyecto (fuentes, valores,
indicador MGA) con servicios.guardar_proyecto, que deja el cambio en el historial con el usuario.

Lo propio de regalias: el orden de las fuentes en el buscador (primero las de regalias) y las metas PDD del filtro
de las listas.
"""
from siifweb.models import Fuente
from siifweb.programacion_fisica import *  # noqa: F401,F403
from siifweb.programacion_fisica import etiqueta_meta_pdd, metas_del_pdd  # noqa: F401
from siifweb.programacion_financiera import opciones as _opciones

FUENTES_PRIMERO = Fuente.Tipo.REGALIAS


def opciones(tipo, texto="", excluir=(), pagina=1, marcados=()):
    """El listado de la ventana para agregar, con las fuentes de regalias primero."""
    return _opciones(tipo, texto, excluir, pagina, marcados, fuentes_primero=FUENTES_PRIMERO)


def metas_pdd_de(proyectos):
    """Las metas PDD elegidas en algun indicador de esos proyectos, en el orden del plan."""
    return metas_del_pdd().filter(indicadores_regalias__proyecto__in=proyectos).distinct()
