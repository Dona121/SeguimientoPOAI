"""Las listas propias de convocatorias y de sus proyectos (30/11/2026), como las de proyectos de
SIIFWEB y regalias: la misma tabla y estilos (siifweb.lista_propia, siifweb/lista/), con sus
columnas en convocatorias/*_lista.html. Se conserva lo de Unfold: busqueda, filtros, paginas y
acciones. Arriba, cuantas convocatorias hay en cada estado y cuantos proyectos en cada etapa.
"""
from collections import Counter
from decimal import Decimal

from django.db.models import prefetch_related_objects
from django.urls import reverse
from django.utils.formats import number_format

from siifweb.lista_propia import ListaPropiaMixin, cantidad, nombres_cortos

from .models import Convocatoria, ProyectoConvocatoria


def valor_con_moneda(valor, moneda):
    """'COP 1.500.000' o 'USD 25.000,50': sin decimales si es entero; vacio si no hay valor."""
    if valor is None:
        return ""
    valor = Decimal(valor)
    decimales = 0 if valor == valor.to_integral_value() else 2
    return f"{moneda} {number_format(valor, decimal_pos=decimales, use_l10n=True, force_grouping=True)}"


class ListaDeConvocatorias(ListaPropiaMixin):
    """Columnas: convocatoria (carpeta de la ficha, nombre, convocantes, dependencias y enlace), fechas y estado, monto,
    clasificacion (segmentos, sectores y paises) y proyectos (cuantos y cuales)."""
    change_list_template = "convocatorias/convocatorias_lista.html"
    ORDEN_POR_COLUMNA = {
        "convocatoria": (("nombre", "Nombre"),),
        "fechas": (("fecha_apertura", "Apertura"), ("fecha_cierre", "Cierre")),
        "monto": (("monto", "Monto"),),
        "proyectos": (("n_proyectos", "Proyectos"),),
    }

    def datos_de_la_lista(self, request, cl, convocatorias):
        prefetch_related_objects(convocatorias, "convocantes", "dependencias", "segmentos", "sectores", "paises",
                                 "proyectos")
        for c in convocatorias:
            c.estado_texto = c.estado()
            c.dias = c.dias_para_el_cierre() if c.estado_texto == Convocatoria.ABIERTA else None
            c.url_ficha = reverse("admin:convocatorias_convocatoria_ficha", args=(c.pk,))
            c.convocantes_texto = nombres_cortos([a.nombre for a in c.convocantes.all()])
            c.dependencias_texto = nombres_cortos([d.nombre for d in c.dependencias.all()])
            c.monto_texto = valor_con_moneda(c.monto, c.moneda)
            c.clasificacion = [(nombre, nombres_cortos(lista)) for nombre, lista in (
                ("Segmentos", [s.nombre for s in c.segmentos.all()]),
                ("Sectores", [s.descripcion for s in c.sectores.all()]),
                ("Países", [p.nombre for p in c.paises.all()])) if lista]
            proyectos = sorted(c.proyectos.all(), key=lambda p: p.nombre)
            c.n_postulados = sum(1 for p in proyectos if p.etapa != ProyectoConvocatoria.SIN_POSTULAR)
            c.lista_proyectos = [(p.nombre, reverse("admin:convocatorias_proyectoconvocatoria_change", args=(p.pk,)))
                                 for p in proyectos[:3]]
            c.mas_proyectos = max(len(proyectos) - 3, 0)
        return {}

    def conteos(self, filtradas):
        """Cuantas convocatorias hay en cada estado (sale de las fechas, no se guarda)."""
        cuantas = Counter(c.estado() for c in filtradas.select_related(None).only("fecha_apertura", "fecha_cierre"))
        return [(estado, cuantas[estado]) for estado in Convocatoria.ESTADOS if cuantas[estado]]


class ListaDeProyectosConvocatoria(ListaPropiaMixin):
    """Columnas: proyecto (BPIN, carpeta de la ficha, nombre y convocatoria), dependencia y responsable, trazabilidad
    (fechas y etapa), beneficiarios, indicadores MGA (meta del plan por vigencia) y fuentes."""
    change_list_template = "convocatorias/proyectos_lista.html"
    ORDEN_POR_COLUMNA = {
        "proyecto": (("nombre", "Nombre"), ("bpin", "BPIN")),
        "fechas": (("fecha_postulacion", "Postulación"),),
    }
    FECHAS = (("fecha_postulacion", "Postulación", "Envío de la postulación"),
              ("fecha_solicitud_subsanacion", "Subsanación", "Solicitud de subsanación"),
              ("fecha_envio_subsanacion", "Envío", "Envío de las subsanaciones"),
              ("fecha_publicacion_resultados", "Resultados", "Publicación de resultados"))

    def datos_de_la_lista(self, request, cl, proyectos):
        prefetch_related_objects(proyectos, "beneficiarios__tipo", "metas__meta__indicador_mga__unidad_medida",
                                 "fuentes__fuente")
        for p in proyectos:
            p.url_convocatoria = reverse("admin:convocatorias_convocatoria_change", args=(p.convocatoria_id,))
            p.url_ficha = reverse("admin:convocatorias_proyectoconvocatoria_ficha", args=(p.pk,))
            # Debajo de la etapa, solo los pasos con fecha: (nombre corto, nombre completo, fecha)
            p.fechas = [(corto, completo, getattr(p, campo)) for campo, corto, completo in self.FECHAS
                        if getattr(p, campo)]
            p.beneficiarios_texto = [(b.tipo.nombre, number_format(b.numero, use_l10n=True, force_grouping=True))
                                     for b in p.beneficiarios.all()]
            # Como la programacion en las otras listas: "codigo - nombre" y "vigencia - valor unidad"
            por_meta = {}
            for m in p.metas.all():
                unidad = m.meta.indicador_mga.unidad_medida
                por_meta.setdefault(m.meta_id, (m.meta.codigo, m.meta.descripcion, unidad, []))[3].append(
                    (m.vigencia, cantidad(m.valor)))
            p.metas_texto = list(por_meta.values())
            p.fuentes_texto = [(f.fuente.etiqueta, f.fuente.nombre, f.vigencia,
                                valor_con_moneda(f.valor_comprometido, f.moneda),
                                valor_con_moneda(f.valor_pagado, f.moneda)) for f in p.fuentes.all()]
        return {}

    def conteos(self, filtrados):
        """Cuantos proyectos hay en cada etapa (el ultimo paso con fecha)."""
        campos = [campo for campo, _ in ProyectoConvocatoria.PASOS]
        cuantos = Counter(p.etapa for p in filtrados.select_related(None).only(*campos))
        etapas = [nombre for _, nombre in reversed(ProyectoConvocatoria.PASOS)]
        return [(e, cuantos[e]) for e in [ProyectoConvocatoria.SIN_POSTULAR, *etapas] if cuantos[e]]
