"""Las fichas de la convocatoria y del proyecto (30/11/2026): una pantalla de solo lectura con lo
diligenciado en el formulario, como la ficha de ejecucion de SIIFWEB.

Las secciones son las del formulario (los fieldsets del admin), en su orden, con todos sus campos:
los vacios salen con guion. La ficha de la convocatoria suma sus proyectos (el detalle de cada uno en
una ventana, sin salir de la pagina) y sus comentarios; la del proyecto, su programacion
(beneficiarios, indicadores MGA y fuentes) y sus comentarios.
"""
from django.db import models
from django.db.models import prefetch_related_objects
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import number_format
from django.utils.text import capfirst

from siifweb.lista_propia import cantidad

from .lista import valor_con_moneda
from .models import Convocatoria


def _campos(fieldsets):
    """Los campos de cada seccion, sin las tuplas de los que van en el mismo renglon."""
    for titulo, opciones in fieldsets:
        campos = []
        for campo in opciones["fields"]:
            campos += list(campo) if isinstance(campo, (list, tuple)) else [campo]
        yield titulo, campos


def _fecha(valor):
    return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M") if valor else ""


def valor_de(obj, campo):
    """(texto, enlace) de un campo como se muestra en la ficha; texto vacio si no se diligencio."""
    f = obj._meta.get_field(campo)
    if f.many_to_many:
        return ", ".join(str(x) for x in getattr(obj, campo).all()), ""
    valor = getattr(obj, campo)
    if valor in (None, "") or (isinstance(f, models.FileField) and not valor):
        return "", ""
    if f.choices:
        return getattr(obj, f"get_{campo}_display")(), ""
    if isinstance(f, models.DateTimeField):
        return _fecha(valor), ""
    if isinstance(f, models.URLField):
        return valor, valor
    if isinstance(f, models.EmailField):
        return valor, f"mailto:{valor}"
    if isinstance(f, models.FileField):
        return valor.name.rsplit("/", 1)[-1], valor.url
    return str(valor), ""


def secciones(obj, fieldsets, especiales=None, extra=None):
    """[(titulo, [(etiqueta, texto, enlace)])]. especiales: {campo: funcion(obj) -> fila o None (no va)}.
    extra: {titulo: [filas]} que se agregan al final de esa seccion."""
    especiales, extra = especiales or {}, extra or {}
    resultado = []
    for titulo, campos in _campos(fieldsets):
        filas = []
        for campo in campos:
            if campo in especiales:
                fila = especiales[campo](obj)
                if fila:
                    filas.append(fila)
                continue
            filas.append((capfirst(obj._meta.get_field(campo).verbose_name), *valor_de(obj, campo)))
        resultado.append((titulo, filas + extra.get(titulo, [])))
    return resultado


def comentarios(obj, sin_autor):
    """[(encabezado, texto)] del mas reciente al mas antiguo."""
    filas = []
    for c in obj.comentarios.select_related("usuario"):
        autor = (c.usuario.get_full_name() or c.usuario.get_username()) if c.usuario else sin_autor
        filas.append((f"{autor} - {_fecha(c.fecha_creacion)}", c.texto))
    return filas


# ---------- Convocatoria ----------

def _monto(c):
    if c.estado_monto != Convocatoria.EstadoMonto.ESPECIFICA:
        return None
    return ("Valor del monto", valor_con_moneda(c.monto, c.moneda), "")


def _estado(c):
    estado = c.estado()
    if estado == Convocatoria.ABIERTA:
        dias = c.dias_para_el_cierre()
        estado += " - cierra hoy" if dias == 0 else f" - {dias} día{'s' if dias != 1 else ''} para el cierre"
    return ("Estado", estado, "")


def ficha_convocatoria(convocatoria, fieldsets, fieldsets_proyecto, ver_programacion):
    prefetch_related_objects([convocatoria], "convocantes", "dependencias", "aliados", "segmentos", "sectores",
                             "paises", "quienes_pueden_participar", "publico_priorizado")
    proyectos = list(convocatoria.proyectos.select_related("dependencia", "responsable").order_by("nombre"))
    for p in proyectos:
        ficha = ficha_proyecto(p, fieldsets_proyecto, ver_programacion)
        p.secciones, p.programacion = ficha["secciones"], ficha["programacion"]
        p.etapa_texto = p.etapa
        p.url_ficha = reverse("admin:convocatorias_proyectoconvocatoria_ficha", args=(p.pk,))
        p.url_detalle = reverse("admin:convocatorias_proyectoconvocatoria_change", args=(p.pk,))
    return {
        "secciones": secciones(convocatoria, fieldsets, especiales={"monto": _monto, "moneda": lambda c: None},
                               extra={"Fechas": [_estado(convocatoria)]}),
        "proyectos": proyectos,
    }


# ---------- Proyecto ----------

def programacion(proyecto):
    """Beneficiarios, indicadores MGA y fuentes, como en la pantalla de programacion."""
    beneficiarios = [(b.tipo.nombre, number_format(b.numero, use_l10n=True, force_grouping=True))
                     for b in proyecto.beneficiarios.select_related("tipo").order_by("tipo__nombre")]
    metas = [(m.vigencia, m.meta.codigo, m.meta.descripcion,
              f"{cantidad(m.valor)} {m.meta.indicador_mga.unidad_medida or ''}".strip())
             for m in proyecto.metas.select_related("meta__indicador_mga__unidad_medida").order_by("vigencia", "meta__codigo")]
    fuentes = [(f.vigencia, f.fuente.etiqueta, f.fuente.nombre, valor_con_moneda(f.valor_comprometido, f.moneda),
                valor_con_moneda(f.valor_pagado, f.moneda))
               for f in proyecto.fuentes.select_related("fuente").order_by("vigencia", "fuente__nombre")]
    return {"beneficiarios": beneficiarios, "metas": metas, "fuentes": fuentes}


def _convocatoria(p):
    """La convocatoria lleva a su ficha (enlace de la misma pagina: empieza por /)."""
    return ("Convocatoria", p.convocatoria.nombre, reverse("admin:convocatorias_convocatoria_ficha",
                                                         args=(p.convocatoria_id,)))


def ficha_proyecto(proyecto, fieldsets, ver_programacion):
    prefetch_related_objects([proyecto], "municipios", "aliados")
    return {
        "secciones": secciones(proyecto, fieldsets, especiales={"convocatoria": _convocatoria},
                               extra={"Trazabilidad": [("Etapa", proyecto.etapa, "")]}),
        "programacion": programacion(proyecto) if any(ver_programacion.values()) else None,
    }
