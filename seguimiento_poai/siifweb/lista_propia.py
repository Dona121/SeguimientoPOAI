"""Lo comun de las listas propias de proyectos: la de SIIFWEB y las tres de regalias (28/11/2026).

La lista sigue siendo la de Unfold: busqueda, filtros, paginas, acciones y permisos. Cambia la
tabla, que dibuja una plantilla que extiende `siifweb/lista/base.html`, y arriba pueden ir conteos
(`siifweb/lista/_conteos.html`). En las ventanas emergentes queda la tabla de Unfold.

Cada admin pone:
- `change_list_template`: su plantilla, con los bloques `cabecera` y `fila`;
- `ORDEN_POR_COLUMNA`: por que campos de `list_display` se ordena desde cada columna;
- `datos_de_la_lista(request, cl, proyectos)`: lo que cada fila muestra, como atributos de cada
  proyecto, y lo demas que necesite la plantilla;
- `conteos(filtrados)`, si quiere conteos arriba: [(nombre, cuantos)] de los proyectos que quedan
  con lo filtrado. Sin el, no van.

`list_display` ya no dibuja la tabla: da el orden de los encabezados y la tabla de las ventanas
emergentes.
"""
from decimal import Decimal

from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.db.models import F
from django.urls import reverse
from django.utils.formats import number_format
from unfold.templatetags.unfold_list import result_headers

from .models import ContratoImputacion, IndicadorProyecto, ProgramacionFisica, Proyecto


class ListaPropiaMixin:
    list_before_template = "siifweb/lista/_conteos.html"
    ORDEN_POR_COLUMNA = {}

    def changelist_view(self, request, extra_context=None):
        respuesta = super().changelist_view(request, extra_context)
        contexto = getattr(respuesta, "context_data", None) or {}
        cl = contexto.get("cl")
        # Las acciones responden con una redireccion y las ventanas emergentes usan la tabla de Unfold
        if cl is None or contexto.get("is_popup"):
            return respuesta
        proyectos = list(cl.result_list)
        filtros = {"preserved_filters": cl.preserved_filters, "opts": cl.opts}
        con_casilla = "action_checkbox" in cl.list_display
        for p in proyectos:
            p.url = add_preserved_filters(filtros, cl.url_for_result(p))
            p.casilla = self.action_checkbox(p) if con_casilla else ""
        contexto.update(self.datos_de_la_lista(request, cl, proyectos))
        contexto.update(proyectos=proyectos, orden=self.orden_por_columna(cl), conteos=self.conteos(cl.queryset))
        return respuesta

    def datos_de_la_lista(self, request, cl, proyectos):
        return {}

    def conteos(self, filtrados):
        return []

    def orden_por_columna(self, cl):
        """Los enlaces para ordenar de cada columna, con los de Unfold (los mismos parametros "o")."""
        encabezados = dict(zip(cl.list_display, result_headers(cl)))
        orden = {"casilla_todas": encabezados.get("action_checkbox", {}).get("text", "")}
        for columna, campos in self.ORDEN_POR_COLUMNA.items():
            orden[columna] = []
            for campo, nombre in campos:
                e = encabezados.get(campo)
                if e and e.get("sortable"):
                    # La flecha, solo en el orden principal: los demas quedan de desempate
                    principal = e["sorted"] and e.get("sort_priority") == 1
                    sentido = ("asc" if e["ascending"] else "desc") if principal else ""
                    orden[columna].append({"nombre": nombre, "sentido": sentido,
                                           "url": e["url_toggle"] if principal else e["url_primary"]})
        return orden


def fechas_en_columnas(objeto, fechas, por_columna=4):
    """Las fechas de una fila, en el orden en que ocurren y en columnas de `por_columna`.

    `fechas` son (atributo, nombre corto, nombre completo). Devuelve [[(corto, completo, fecha)]],
    solo con las que tienen fecha y sin columnas vacias. Regalias va en dos columnas de cuatro;
    SIIFWEB, en una sola, porque tiene una columna mas (la ficha PIIP) y asi cabe sin desplazarse."""
    columnas = [[(corto, completo, getattr(objeto, atributo)) for atributo, corto, completo
                 in fechas[i:i + por_columna] if getattr(objeto, atributo, None)]
                for i in range(0, len(fechas), por_columna)]
    return [c for c in columnas if c]


def nombres_cortos(nombres, maximo=3):
    """'Sincelejo, Corozal, Tolu y 2 mas': los primeros y cuantos faltan."""
    if len(nombres) <= maximo:
        return ", ".join(nombres)
    return f"{', '.join(nombres[:maximo])} y {len(nombres) - maximo} más"


def pesos_enteros(valor):
    """$ 19.692.001.937: sin decimales y con punto de miles, como las fichas. Vacio si no hay valor."""
    if valor is None:
        return ""
    return "$ " + number_format(Decimal(valor).quantize(Decimal(1)), use_l10n=True, force_grouping=True)


def cantidad(valor, decimales=3):
    """3,098, 3,5 o 1: con hasta tres decimales, sin ceros de sobra y con coma decimal. Con decimales=None,
    todos los que tenga el numero, sin redondear: 3,0495. Asi van desde el 6/12/2026 (pedido del usuario) las
    metas y los avances del seguimiento fisico de regalias y de las listas de proyectos de SIIFWEB y de
    regalias; el porcentaje de avance sigue con tres."""
    numero = Decimal(valor)
    if decimales is not None:
        numero = numero.quantize(Decimal(1).scaleb(-decimales))
    return number_format(numero.normalize(), use_l10n=True, force_grouping=True)


def _campo(nombre):
    return Proyecto._meta.get_field(nombre).verbose_name



class ListaDeProyectosSiifweb(ListaPropiaMixin):
    """La lista de los proyectos de SIIFWEB (ProyectoAdmin), como la de regalias (28/11/2026).

    Columnas: proyecto (con la carpeta del expediente y cuantos contratos de SIIFWEB tiene),
    contratos (el que inicio primero y el ultimo en terminar),
    valores (programado y la cadena CDP, RP, obligacion), fechas, indicadores con su programacion
    fisica (del catalogo PIIP desde el 30/11/2026, como regalias) e indicadores de la ficha PIIP con
    su meta por vigencia. Sin conteos arriba (decision del
    usuario, 28/11/2026). Los valores y las primeras fechas los anota ProyectoAdmin.get_queryset."""
    change_list_template = "siifweb/proyectos_lista.html"
    # Los BPIN mas nuevos primero, como en regalias; los proyectos sin BPIN, al final
    ORDEN_INICIAL = (F("bpin").desc(nulls_last=True),)
    ORDEN_POR_COLUMNA = {
        "proyecto": (("bpin", "BPIN"),),
        "valores": (("programado_fmt", "Programado"), ("disponibilidad_definitiva", "CDP"),
                    ("comprometido", "RP"), ("obligado", "Obligado")),
        "fechas": (("fecha_primer_cdp", "Primer CDP"), ("fecha_primer_rp", "Primer RP")),
    }
    FECHAS_DE_LA_LISTA = (
        ("fecha_radicacion", "Radicación", _campo("fecha_radicacion")),
        ("fecha_registro", "Registro", _campo("fecha_registro")),
        ("primer_cdp", "Primer CDP", "Fecha del primer CDP"),
        ("primer_rp", "Primer RP", "Fecha del primer registro presupuestal"),
        ("primera_obligacion", "Primera obligación", "Fecha de la primera obligación"),
        ("fecha_estudios_previos", "Estudios previos", _campo("fecha_estudios_previos")),
        ("fecha_radicado_contratacion", "Contratación", _campo("fecha_radicado_contratacion")),
        ("fecha_terminacion", "Terminación", _campo("fecha_terminacion")),
    )

    def datos_de_la_lista(self, request, cl, proyectos):
        ids = [p.pk for p in proyectos]
        # Los contratos de SIIFWEB de cada proyecto (por sus imputaciones), con sus fechas de inicio y final
        contratos = {}
        for c in (ContratoImputacion.objects.filter(proyecto_id__in=ids).order_by()
                  .values("proyecto_id", "contrato_id", "contrato__nro_contrato", "contrato__fecha_inicio",
                          "contrato__fecha_final").distinct()):
            contratos.setdefault(c["proyecto_id"], {})[c["contrato_id"]] = c
        # Los indicadores con lo programado en cada vigencia, a quien puede ver la programacion fisica
        ver_indicadores = request.user.has_perm("siifweb.view_programacionfisica")
        programado = {}
        if ver_indicadores:
            for f in (ProgramacionFisica.objects.filter(proyecto_id__in=ids)
                      .select_related("indicador__unidad_medida").order_by("indicador__codigo", "vigencia")):
                programado.setdefault(f.proyecto_id, {}).setdefault(f.indicador, []).append(
                    (f.vigencia, cantidad(f.valor, decimales=None)))   # sin redondear (6/12/2026)
        # Los indicadores de la formulacion en PIIP con la meta de cada vigencia, como el panel
        # Ficha PIIP del expediente (lo ve quien ve el proyecto)
        piip = {}
        for i in (IndicadorProyecto.objects.filter(formulacion__proyecto_id__in=ids)
                  .select_related("indicador", "formulacion").prefetch_related("metas").order_by("indicador__codigo")):
            piip.setdefault(i.formulacion.proyecto_id, []).append(
                (i.indicador.codigo, i.indicador.nombre, i.unidad_medida,
                 [(m.vigencia, cantidad(m.meta, decimales=None)) for m in i.metas.all()]))
        for p in proyectos:
            p.url_expediente = reverse("admin:siifweb_proyecto_ficha_ejecucion", args=(p.pk,))
            del_proyecto = contratos.get(p.pk, {})
            p.n_contratos = len(del_proyecto)
            # El contrato que inicio primero (fecha de inicio) y el ultimo en terminar (fecha final)
            p.primer_inicio = min((c for c in del_proyecto.values() if c["contrato__fecha_inicio"]),
                                  key=lambda c: c["contrato__fecha_inicio"], default=None)
            p.ultimo_fin = max((c for c in del_proyecto.values() if c["contrato__fecha_final"]),
                               key=lambda c: c["contrato__fecha_final"], default=None)
            p.clasificaciones_texto = nombres_cortos([c.nombre for c in p.clasificaciones.all()])
            p.programado_txt, p.cdp_txt, p.rp_txt, p.obligado_txt = (
                pesos_enteros(v) for v in (p.valor_programado or None, p.disp_def, p.comp, p.oblig))
            p.fechas = fechas_en_columnas(p, self.FECHAS_DE_LA_LISTA, por_columna=len(self.FECHAS_DE_LA_LISTA))
            p.programacion = [(i.codigo, i.nombre, i.unidad_medida, valores)
                              for i, valores in programado.get(p.pk, {}).items()]
            p.ficha_piip = piip.get(p.pk, [])
        return {"ver_indicadores": ver_indicadores}


def _cifra(valor):
    from .admin import cifra   # aqui y no arriba: siifweb.admin importa este modulo
    return cifra(valor)


class ListaDeMetas(ListaPropiaMixin):
    """La lista de las metas del plan (MetaIndicadorAdmin), como la de proyectos (28/11/2026).

    Columnas: meta (con la carpeta de su ficha y cuantos proyectos la programan), plan de
    desarrollo (linea estrategica, sector, programa e indicador PDD), cadena MGA (sector, programa, producto
    e indicador) y metas del cuatrienio y por vigencia. Sin la columna de proyectos programados
    (pedido del usuario). Las metas por vigencia y los proyectos los trae
    MetaIndicadorAdmin.get_queryset."""
    change_list_template = "siifweb/metas_lista.html"
    ORDEN_POR_COLUMNA = {
        "meta": (("codigo", "MT"),),
        "plan": (("programa_pdd", "Programa"),),
        "mga": (("producto", "Producto"), ("indicador", "Indicador")),
        "metas": (("meta_del_cuatrienio", "Cuatrienio"), ("meta_2024", "2024"), ("meta_2025", "2025"),
                  ("meta_2026", "2026"), ("meta_2027", "2027")),
    }

    def datos_de_la_lista(self, request, cl, metas):
        from django.db.models import prefetch_related_objects
        from django.utils.html import strip_tags

        # Las dos jerarquias llegan con la meta (MetaIndicadorAdmin.list_select_related); las
        # dependencias y los indicadores PDD, de toda la pagina de una vez
        prefetch_related_objects(metas, "dependencias_responsables", "indicadores_pdd")

        def nombre(objeto):
            if objeto is None:
                return ""
            texto = strip_tags(objeto.descripcion)
            return f"{objeto.codigo} - {texto}" if objeto.codigo else texto

        for m in metas:
            m.url_ficha = reverse("admin:siifweb_metaindicador_ficha", args=(m.pk,))
            m.n_proyectos = len({q.proyecto_id for q in m.programaciones_de_proyectos.all()})
            programa = m.programa_pdd
            sector = programa.sector_pdd if programa else None
            # Linea, sector y programa PDD, y el indicador PDD (una meta puede tener varios)
            m.plan = [(etiqueta, nombre(o)) for etiqueta, o in (
                ("Línea", sector.linea_estrategica if sector else None), ("Sector", sector), ("Programa", programa)) if o]
            m.plan += [("Indicador", nombre(i)) for i in m.indicadores_pdd.all()]
            indicador = m.indicador_mga
            producto = indicador.producto_mga if indicador else None
            programa_mga = producto.programa_mga if producto else None
            m.mga = [(etiqueta, nombre(o)) for etiqueta, o in (
                ("Sector", programa_mga.sector_mga if programa_mga else None), ("Programa", programa_mga),
                ("Producto", producto), ("Indicador", indicador)) if o]
            m.dependencias_texto = nombres_cortos([d.nombre for d in m.dependencias_responsables.all()])
            m.metas_por_vigencia = [("Cuatrienio", _cifra(m.meta_cuatrenio))] + [
                (str(anio), _cifra(getattr(m, f"valor_{anio}", None))) for anio in (2024, 2025, 2026, 2027)]
        return {}


class ListaDeProgramacion(ListaPropiaMixin):
    """La lista de los proyectos programados (ProgramacionProyectosAdmin), como la de proyectos
    (28/11/2026). Columnas: proyecto (con la carpeta del expediente de SIIFWEB si el BPIN esta
    alla), vigencias y seguimiento, y las metas que programa con su valor por vigencia."""
    change_list_template = "siifweb/programacion_lista.html"
    ORDEN_POR_COLUMNA = {
        "proyecto": (("bpin", "BPIN"), ("nombre_corto", "Nombre"), ("tipo_banco", "Tipo de banco")),
        "metas": (("n_metas", "Metas"),),
    }

    def datos_de_la_lista(self, request, cl, proyectos):
        from django.db.models import Prefetch, prefetch_related_objects

        from .models import MESES, ProgramacionMeta
        prefetch_related_objects(
            proyectos, "municipios", "observaciones", "seguimientos",
            Prefetch("programaciones", queryset=ProgramacionMeta.objects
                     .select_related("meta__indicador_mga__unidad_medida")
                     .order_by("meta__codigo", F("vigencia").asc(nulls_last=True))))
        expedientes = dict(Proyecto.objects.filter(bpin__in={p.bpin for p in proyectos if p.bpin})
                           .values_list("bpin", "pk"))
        mes = dict(MESES)
        for p in proyectos:
            pk = expedientes.get(p.bpin)
            p.url_expediente = reverse("admin:siifweb_proyecto_ficha_ejecucion", args=(pk,)) if pk else ""
            p.municipios_texto = nombres_cortos([m.nombre for m in p.municipios.all()])
            observaciones = [o for o in p.observaciones.all() if o.fecha]
            p.n_observaciones = len(p.observaciones.all())
            p.ultima_observacion = max((o.fecha for o in observaciones), default=None)
            ultimo = max(p.seguimientos.all(), key=lambda s: (s.vigencia, s.mes), default=None)
            p.ultimo_reporte = f"{mes.get(ultimo.mes, ultimo.mes)} {ultimo.vigencia}" if ultimo else ""
            por_meta = {}
            for q in p.programaciones.all():
                indicador = q.meta.indicador_mga
                _, _, _, valores = por_meta.setdefault(q.meta_id, (
                    q.meta.codigo, q.meta.descripcion, indicador.unidad_medida if indicador else None, []))
                if q.vigencia or q.meta_vigencia is not None:
                    # Sin valor: "2026 - sin meta" (el parcial no le pone la unidad)
                    valores.append((q.vigencia or "Sin vigencia",
                                    _cifra(q.meta_vigencia) if q.meta_vigencia is not None else None))
            p.metas_programadas = list(por_meta.values())
        return {}
