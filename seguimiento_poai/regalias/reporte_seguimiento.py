"""Reporte de seguimiento fisico de regalias (pedido del usuario, 2/12/2026), en la pagina Reportes.

Una fila por indicador programado del proyecto en cada vigencia (programacion fisica) y por cada avance
que se reporto sobre esa programacion: vigencia y mes del reporte y el valor reportado. Desde el 5/12/2026
(pedido del usuario) trae el tipo de acumulacion del indicador programado: Acumulativo o No acumulativo. Un indicador
programado sin reportes sale una vez, con el reporte vacio. Un avance cuyo indicador ya no esta programado
en su vigencia programada tambien sale, con la meta vacia, para que no se pierda. Desde el 7/12/2026 el avance
va contra el indicador programado del proyecto: su tipo de acumulacion sale de ahi. Desde el 8/12/2026 (pedido del
usuario) dice si el proyecto se formulo con el indicador (Indicador de la Formulación: Sí o No).

Sale como los otros reportes: Tabla de Excel sin formato propio (siifweb.reportes.a_excel).
"""
from django.utils.functional import cached_property

from siifweb import registro_reportes
from siifweb.models import DependenciaResponsable, listado_vigencias

from .models import (AvanceIndicadorRegalias, ClasificacionRegalias, Mes, ProgramacionFisicaRegalias,
                     ProyectoDepartamento, ProyectoDescentralizada, ProyectoMunicipio)

G = "Seguimiento físico"
COLUMNAS = [
    ("bpin",                "BPIN",                  "texto",  G),
    ("entidad",             "Entidad o Secretaría",  "texto",  G),
    # Cada una en su columna (pedido del usuario, 6/12/2026): antes la ejecutora iba en la de la
    # secretaria cuando esta faltaba
    ("entidad_ejecutora",   "Entidad Ejecutora",     "texto",  G),
    ("nombre_proyecto",     "Nombre del Proyecto",   "texto",  G),
    ("codigo_producto",     "Código Producto",       "texto",  G),
    ("producto",            "Producto",              "texto",  G),
    ("ump",                 "UMP",                   "texto",  G),
    ("codigo_indicador",    "Código Indicador",      "texto",  G),
    ("indicador",           "Indicador",             "texto",  G),
    ("umi",                 "UMI",                   "texto",  G),
    ("tipo_indicador",      "Tipo de Indicador",     "texto",  G),
    # Si el proyecto se formulo con el indicador o se agrego aparte (pedido del usuario, 8/12/2026)
    ("formulado",           "Indicador de la Formulación", "texto", G),
    ("tipo_acumulacion",    "Tipo de Acumulación",   "texto",  G),
    # La meta del plan de desarrollo que el equipo eligio para el indicador (pedido del usuario, 7/12/2026)
    ("codigo_meta_pdd",     "Código Meta PDD",       "texto",  G),
    ("vigencia_programada", "Vigencia Programada",   "entero", G),
    ("meta_vigencia",       "Meta Vigencia",         "numero", G),
    ("vigencia_reportada",  "Vigencia Reportada",    "entero", G),
    ("mes_reportado",       "Mes Reportado",         "texto",  G),
    # El numero del mes, de apoyo para ordenar y filtrar (pedido del usuario, 2/12/2026)
    ("numero_mes",          "Número Mes Reportado",  "entero", G),
    ("avance_ejecutado",    "Avance Ejecutado",      "numero", G),
]
ANCHOS = {"nombre_proyecto": 60, "producto": 50, "indicador": 50}
ACUMULACION = {True: "Acumulativo", False: "No acumulativo"}
FORMULADO = {True: "Sí", False: "No"}

# Cada hoja de la matriz es un permiso aparte: el reporte trae solo las que el usuario ve
HOJAS = (ProyectoDepartamento, ProyectoDescentralizada, ProyectoMunicipio)


def clasificaciones_visibles(usuario):
    """Los codigos de clasificacion (departamento, descentralizada, municipio) que el usuario ve."""
    visibles = []
    for modelo in HOJAS:
        nombre = modelo._meta.model_name
        if usuario.has_perm(f"regalias.view_{nombre}") or usuario.has_perm(f"regalias.change_{nombre}"):
            visibles.append(modelo.CLASIFICACION)
    return visibles


def datos_del_proyecto(proyecto):
    """El BPIN, el nombre, la entidad o secretaria y la entidad ejecutora, cada una en su columna (tambien para el
    reporte de indicadores). Con select_related de dependencia y entidad_ejecutora."""
    return {"bpin": proyecto.bpin, "nombre_proyecto": proyecto.nombre,
            "entidad": str(proyecto.dependencia) if proyecto.dependencia else None,
            "entidad_ejecutora": str(proyecto.entidad_ejecutora) if proyecto.entidad_ejecutora else None}


def codigo_meta_pdd(programado):
    """Los codigos de las metas PDD del indicador programado, "MT047, MT050" (vacio si aun no se homologa). Con
    prefetch_related de metas_pdd."""
    return ", ".join(c for c in programado.codigos_meta_pdd() if c) or None


def _datos_del_indicador(indicador):
    producto = indicador.producto
    return {
        "codigo_producto": producto.codigo if producto else None,
        "producto": producto.nombre if producto else None,
        "ump": producto.medido_a_traves_de.nombre if producto and producto.medido_a_traves_de_id else None,
        "codigo_indicador": indicador.codigo,
        "indicador": indicador.nombre,
        "umi": indicador.unidad_medida.nombre if indicador.unidad_medida_id else None,
        "tipo_indicador": "Principal" if indicador.principal else "Secundario",
    }


def _datos_del_avance(avance):
    if avance is None:
        return {"vigencia_reportada": None, "mes_reportado": None, "numero_mes": None, "avance_ejecutado": None}
    s = avance.seguimiento
    return {"vigencia_reportada": s.vigencia, "mes_reportado": Mes(s.mes).label, "numero_mes": s.mes,
            "avance_ejecutado": avance.avance_fisico}


def construir(clasificaciones, vigencias=None, bpines=None, nombre=None, entidad=None, clasificacion=None):
    """Las filas del reporte, ordenadas por BPIN, producto, indicador, vigencia programada y reporte.
    `clasificaciones`: los codigos que el usuario puede ver; `clasificacion`: la que eligio en el filtro.
    Sin `vigencias` (ninguna vigencia programada elegida) trae todas."""

    def filtrar(qs, prefijo):
        qs = qs.filter(**{f"{prefijo}clasificacion__codigo__in": clasificaciones})
        if clasificacion:
            qs = qs.filter(**{f"{prefijo}clasificacion_id": clasificacion})
        if vigencias:
            campo = "seguimiento__vigencia_programada" if prefijo.startswith("seguimiento__") else "vigencia"
            qs = qs.filter(**{f"{campo}__in": vigencias})
        if bpines:
            qs = qs.filter(**{f"{prefijo}bpin__in": bpines})
        if nombre:
            qs = qs.filter(**{f"{prefijo}nombre__icontains": nombre})
        if entidad:
            qs = qs.filter(**{f"{prefijo}dependencia_id": entidad})
        return qs

    relacionados = ("indicador__producto__medido_a_traves_de", "indicador__unidad_medida")
    # El proyecto y el indicador de la programacion fisica estan en su indicador programado (4/12/2026). Las
    # vigencias en cero salen con meta 0: tambien se les reporta avance (5/12/2026)
    programadas = filtrar(
        ProgramacionFisicaRegalias.objects.select_related(
            "indicador_programado__proyecto__dependencia", "indicador_programado__proyecto__entidad_ejecutora",
            *(f"indicador_programado__{r}" for r in relacionados)).prefetch_related("indicador_programado__metas_pdd"),
        "indicador_programado__proyecto__")
    avances = filtrar(
        AvanceIndicadorRegalias.objects.select_related(
            "seguimiento__proyecto__dependencia", "seguimiento__proyecto__entidad_ejecutora",
            *(f"indicador_programado__{r}" for r in relacionados)).prefetch_related("indicador_programado__metas_pdd"),
        "seguimiento__proyecto__")

    # Los avances por (indicador programado, vigencia programada), del reporte mas antiguo al mas reciente
    por_programacion = {}
    for a in avances.order_by("seguimiento__vigencia", "seguimiento__mes"):
        llave = (a.indicador_programado_id, a.seguimiento.vigencia_programada)
        por_programacion.setdefault(llave, []).append(a)

    filas = []
    for p in programadas:
        base = {**datos_del_proyecto(p.proyecto), **_datos_del_indicador(p.indicador),
                "formulado": FORMULADO[p.indicador_programado.formulado],
                "tipo_acumulacion": ACUMULACION[p.indicador_programado.acumula],
                "codigo_meta_pdd": codigo_meta_pdd(p.indicador_programado),
                "vigencia_programada": p.vigencia, "meta_vigencia": p.valor}
        for avance in por_programacion.pop((p.indicador_programado_id, p.vigencia), [None]):
            filas.append({**base, **_datos_del_avance(avance)})
    # Lo que queda: avances sobre una vigencia que ya no esta programada para su indicador
    for lista in por_programacion.values():
        for a in lista:
            s = a.seguimiento
            filas.append({**datos_del_proyecto(s.proyecto), **_datos_del_indicador(a.indicador),
                          "formulado": FORMULADO[a.indicador_programado.formulado],
                          "tipo_acumulacion": ACUMULACION[a.indicador_programado.acumula],
                          "codigo_meta_pdd": codigo_meta_pdd(a.indicador_programado),
                          "vigencia_programada": s.vigencia_programada, "meta_vigencia": None,
                          **_datos_del_avance(a)})

    filas.sort(key=lambda f: (f["bpin"], f["codigo_producto"] or "", f["codigo_indicador"],
                              f["vigencia_programada"], f["vigencia_reportada"] or 0, f["numero_mes"] or 0))
    return filas


def opciones_de_clasificacion(clasificaciones):
    return ClasificacionRegalias.objects.filter(codigo__in=clasificaciones).order_by("nombre")


def responsables():
    """Las entidades o secretarias con proyectos de regalias, para el filtro de los dos reportes."""
    return DependenciaResponsable.objects.filter(proyectos_regalias__isnull=False).distinct().order_by("nombre")


def vigencias_del_sistema():
    return [v for v, _ in listado_vigencias()]


class Reporte(registro_reportes.Reporte):
    """En la pagina Reportes (siifweb/registro_reportes.py). Solo las hojas de la matriz (departamento,
    descentralizadas, municipios) que el usuario ve. Rango de Excel, sin formato de tabla (pedido del usuario,
    2/12/2026)."""
    clave, ruta, titulo, archivo = ("regalias_fisico", "seguimiento-fisico-regalias", "Seguimiento físico de regalías",
                                    "seguimiento_fisico_regalias")
    excel = {"hoja": "Seguimiento físico", "como_tabla": False, "anchos_col": ANCHOS}

    @cached_property
    def hojas(self):
        return clasificaciones_visibles(self.usuario)

    def permiso(self):
        return bool(self.hojas) and self.usuario.has_perm("regalias.view_seguimientofisicoregalias")

    def filtros(self):
        return [
            # Todas las vigencias del sistema, no solo las ya programadas (pedido del usuario)
            self.selector_de_vigencias(vigencias_del_sistema(), "Vigencia programada"),
            self.opciones("clasificacion", "Clasificación", opciones_de_clasificacion(self.hojas)),
            self.opciones("entidad", "Entidad o secretaría", responsables()),
            *self.bpin_y_nombre(),
        ]

    def columnas(self):
        return COLUMNAS

    def construir(self):
        return construir(self.hojas, vigencias=self.vigencias(vigencias_del_sistema()), bpines=self.lista("bpin"),
                         nombre=self.nombre(), entidad=self.entero("entidad"), clasificacion=self.entero("clasificacion"))
