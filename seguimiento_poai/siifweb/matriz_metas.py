"""La matriz de las metas del plan: una fila por meta, de una linea, como la hoja de Excel del seguimiento
(17/12/2026). Es otra vista de la lista de metas, con sus permisos. No lleva la busqueda ni los
filtros de Unfold, para dejarle el alto a la tabla (pedido del usuario): se filtra en cada columna.

Trae todas las vigencias a la vez (pedido del usuario): de cada una, la meta del plan, lo reportado y el avance. Lo que
programa cada proyecto va en su detalle, y no sumado en la fila de la meta (pedido del usuario). Los grupos de columnas se prenden y se apagan en la pantalla, cada columna tiene su filtro, y el Excel sale con
las columnas y las metas que esten a la vista.
El detalle de los proyectos de una meta se trae al desplegarla. Cada proyecto abre el mismo modal de la ficha de la
meta, y lo que se guarda ahi actualiza la fila sin recargar la matriz.
"""
import re
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.http import Http404, HttpResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import escape, format_html, strip_tags
from django.utils.safestring import mark_safe

from .lista_propia import cantidad, nombres_cortos
from .models import ProgramacionMeta, ProgramacionProyectos, SeguimientoMeta

VIGENCIAS = (2024, 2025, 2026, 2027)

# Los grupos de columnas que se prenden y se apagan: (clave, nombre, a la vista al entrar)
GRUPOS = (("plan", "Plan de desarrollo", False), ("mga", "Cadena MGA", False), ("producto", "Producto", True),
          ("unidad", "Unidad de medida", True), ("dependencia", "Dependencia", True),
          ("seguimiento", "Reportado y avance", False))


def columnas():
    """[(clave, encabezado, tipo, grupo)], como las de reportes.a_excel. Sin grupo, la columna va siempre.

    Sin un avance del cuatrienio: en unas 30 metas las vigencias no se suman (26 cada año y 26 en el cuatrienio)."""
    # El indicador hace de nombre de la meta: son el mismo texto (la columna Meta se quito a pedido del usuario)
    # En el orden del Plan Indicativo en Excel (pedido del usuario). El indicador hace de nombre de la meta: son el
    # mismo texto, y por eso la columna Meta se quito
    salida = [("codigo", "Código", "entero", ""),
              ("linea", "Línea estratégica", "texto", "plan"), ("indicadores_pdd", "Indicadores PDD", "texto", "plan"),
              ("sector_pdd", "Sector PDD", "texto", "plan"), ("programa_pdd", "Programa PDD", "texto", "plan"),
              ("sector_mga", "Sector MGA", "texto", "mga"), ("programa_mga", "Programa MGA", "texto", "mga"),
              ("producto", "Producto", "texto", "producto"), ("indicador", "Indicador", "texto", ""),
              ("producto_descripcion", "Descripción del producto", "texto", "producto"),
              ("medido", "Medido a través de", "texto", "producto"),
              ("unidad", "Unidad de medida", "texto", "unidad"), ("cuatrienio", "Cuatrienio", "numero", ""),
              ("dependencia", "Dependencia", "texto", "dependencia")]
    salida += [(f"meta_{a}", f"Meta {a}", "numero", "") for a in VIGENCIAS]
    salida.append(("proyectos", "Proyectos", "numero", ""))
    for a in VIGENCIAS:
        salida += [(f"reportado_{a}", f"Reportado {a}", "numero", "seguimiento"),
                   (f"avance_{a}", f"Avance % {a}", "numero", "seguimiento")]
    return salida


def porcentaje(acumulado, meta):
    """Lo reportado sobre la meta. Vacio si nada se ha reportado o la meta es cero: no es lo mismo que 0 %."""
    if acumulado is None or not meta:
        return None
    return (acumulado * 100 / meta).quantize(Decimal("0.1"))


def _nombre(objeto):
    if objeto is None:
        return ""
    texto = strip_tags(objeto.descripcion or "")
    return f"{objeto.codigo} - {texto}" if objeto.codigo else texto


def _sumar(pares):
    """{vigencia: suma} de [(vigencia, valor)]. Lo que no tiene valor no suma, y si nada tiene, queda sin clave."""
    sumas = {}
    for vigencia, valor in pares:
        if valor is not None:
            sumas[vigencia] = sumas.get(vigencia, Decimal(0)) + valor
    return sumas


def filas_de_metas(metas):
    """Un dict por meta con las claves de `columnas`. Las metas vienen de MetaIndicadorAdmin.get_queryset, con
    sus proyectos y la meta de cada vigencia."""
    reportado = {}
    for meta, vigencia, valor in (SeguimientoMeta.objects.order_by().values_list("meta", "vigencia")
                                  .annotate(Sum("valor"))):
        reportado.setdefault(meta, {})[vigencia] = valor
    filas = []
    for m in metas:
        programa = m.programa_pdd
        sector = programa.sector_pdd if programa else None
        indicador = m.indicador_mga
        producto = indicador.producto_mga
        programa_mga = producto.programa_mga if producto else None
        suyas = list(m.programaciones_de_proyectos.all())
        suyo = reportado.get(m.pk, {})
        fila = {
            "id": m.pk, "codigo": m.codigo or "",
            "dependencia": ", ".join(d.nombre for d in m.dependencias_responsables.all()),
            "dependencia_v": "\n".join(d.nombre for d in m.dependencias_responsables.all()),
            "unidad": str(indicador.unidad_medida or ""),
            "linea": _nombre(sector.linea_estrategica if sector else None), "sector_pdd": _nombre(sector),
            "programa_pdd": _nombre(programa), "indicadores_pdd": "; ".join(_nombre(i) for i in m.indicadores_pdd.all()),
            "indicadores_pdd_v": "\n".join(_nombre(i) for i in m.indicadores_pdd.all()),
            "sector_mga": _nombre(programa_mga.sector_mga if programa_mga else None),
            "programa_mga": _nombre(programa_mga), "producto": _nombre(producto),
            "producto_descripcion": strip_tags(producto.descripcion_producto).strip() if producto else "",
            "medido": str(producto.medido_a_traves_de or "") if producto else "", "indicador": _nombre(indicador),
            "cuatrienio": m.meta_cuatrenio, "proyectos": len({p.proyecto_id for p in suyas}),
        }
        for a in VIGENCIAS:
            esperado = getattr(m, f"valor_{a}")
            fila.update({f"meta_{a}": esperado, f"reportado_{a}": suyo.get(a), f"avance_{a}": porcentaje(suyo.get(a), esperado)})
        # Uno que reporto sin estar programado tambien se despliega
        fila["desplegable"] = bool(suyas or suyo)
        filas.append(fila)
    return filas


def detalle_de_proyectos(meta):
    """(proyectos, vigencias): los proyectos de la meta, programados o con reporte, con lo programado en cada vigencia y
    sus reportes. Las vigencias son las del plan y cualquier otra en que esten programados, para que no se pierda."""
    programado, reportes = {}, {}
    for p in ProgramacionMeta.objects.filter(meta=meta):
        programado.setdefault(p.proyecto_id, []).append((p.vigencia, p.meta_vigencia))
    vigencias = sorted({*VIGENCIAS, *(v for pares in programado.values() for v, _ in pares if v)})
    for s in SeguimientoMeta.objects.filter(meta=meta).order_by("vigencia", "mes"):
        reportes.setdefault(s.proyecto_id, []).append(s)
    filas = []
    for p in (ProgramacionProyectos.objects.filter(pk__in={*programado, *reportes}).select_related("tipo_banco")
              .prefetch_related("municipios").order_by("nombre")):
        sumas, suyos = _sumar(programado.get(p.pk, [])), reportes.get(p.pk, [])
        # Programado en una vigencia pero sin el valor: se dice, para no confundirlo con no estar programado
        sin_valor = {v for v, _ in programado.get(p.pk, [])} - set(sumas)
        municipios = [m.nombre for m in p.municipios.all()]
        filas.append({
            "pk": p.pk, "proyecto": p, "bpin": p.bpin or "Sin BPIN", "tipo_banco": str(p.tipo_banco or ""),
            "municipios": nombres_cortos(municipios), "municipios_todos": ", ".join(municipios),
            "programado": ["Sin valor" if v in sin_valor else _texto(sumas.get(v)) for v in vigencias],
            "sin_vigencia": "Sin valor" if None in sin_valor else _texto(sumas.get(None)),
            "reportado": _texto(sum((s.valor for s in suyos), Decimal(0)) if suyos else None),
            "reportes": [(f"{s.get_mes_display()[:3]} {s.vigencia}", _texto(s.valor), s.observacion) for s in suyos],
        })
    return filas, vigencias


def _texto(valor):
    return "" if valor is None else cantidad(valor, decimales=None)


def _clase(clave, tipo, grupo):
    return " ".join(c for c in (f"c-{clave}", f"g-{grupo}" if grupo else "", "num" if tipo == "numero" else "") if c)


# El codigo de estas va en su propio renglon, encima del nombre
CON_CODIGO = ("producto", "sector_mga", "programa_mga", "indicador")


def celdas(fila, cols, primera):
    """Los <td> de la fila. Se arman aqui y no en la plantilla: son mas de diez mil y tardaba el doble.

    `primera` es el contenido de la del codigo, que lleva enlaces. Los numeros llevan en data-v el valor con punto
    decimal, para ordenar y filtrar; y las de CON_VARIOS, un valor por linea, porque los nombres traen comas."""
    salida = []
    for clave, _, tipo, grupo in cols:
        valor = fila.get(clave)
        if clave == "codigo":
            atributo, contenido = f' data-v="{escape(valor)}"', primera
        elif tipo == "numero":
            atributo = "" if valor is None else f' data-v="{valor:f}"' if isinstance(valor, Decimal) else f' data-v="{valor}"'
            contenido = _texto(valor)
        else:
            codigo, nombre = "", valor or ""
            if clave in CON_CODIGO and (partes := re.match(r"(\d+) - (.+)", nombre, re.S)):
                codigo, nombre = partes.groups()
            # Con el codigo aparte, el texto entero va en data-v: por el se filtra y se ordena
            aparte = fila.get(clave + "_v") or (valor if codigo else "")
            atributo = f' data-v="{escape(aparte)}"' if aparte else ""
            # El texto completo al pasar el cursor, por si no cabe en sus renglones
            texto = escape(nombre)
            contenido = ((f'<div class="cod">{codigo}</div>' if codigo else "")
                         + (f'<div class="tx" title="{texto}">{texto}</div>' if texto else ""))
        clase = _clase(clave, tipo, grupo)
        if valor == 0 and clave.startswith("meta_"):
            clase += " cero"          # la vigencia sin meta, en gris
        salida.append(f'<td class="{clase}"{atributo}>{contenido}</td>')
    return mark_safe("".join(salida))


# Las columnas en que una meta puede tener varios valores: en la lista del filtro va cada uno
CON_VARIOS = ("dependencia", "indicadores_pdd")


def encabezados(cols):
    """Titulo y clase de cada columna. La lista de valores de su filtro la arma la pagina con las filas."""
    salida = []
    for clave, titulo, tipo, grupo in cols:
        # Las de cada vigencia van bajo un titulo comun: "Meta" sobre los años, y cada año sobre lo reportado y el avance.
        # `comun` es ese titulo y cuantas columnas abarca, en la primera de ellas
        nombre, anio = titulo.rsplit(" ", 1) if clave.rsplit("_", 1)[-1].isdigit() else (titulo, "")
        comun = (("Meta", len(VIGENCIAS)) if clave == f"meta_{VIGENCIAS[0]}"
                 else (anio, 2) if clave.startswith("reportado_") else None)
        salida.append({"titulo": titulo, "nombre": anio if clave.startswith("meta_") else nombre, "anio": anio,
                       "comun": comun, "clase": _clase(clave, tipo, grupo), "clave": clave, "numero": tipo == "numero",
                       "varios": clave in CON_VARIOS})
    return salida


class MatrizDeMetas:
    """Para MetaIndicadorAdmin, antes de ListaDeMetas."""

    def get_urls(self):
        # Antes de las del admin: '<path:object_id>/' la capturaria
        return [path("matriz/", self.admin_site.admin_view(self.matriz), name="siifweb_metaindicador_matriz"),
                path("matriz/<int:meta_id>/proyectos/", self.admin_site.admin_view(self.matriz_proyectos),
                     name="siifweb_metaindicador_matriz_proyectos")] + super().get_urls()

    def _filas_de_la_matriz(self, request, **filtro):
        return filas_de_metas(self.get_queryset(request).filter(**filtro).order_by("codigo").select_related(
            "indicador_mga__unidad_medida", "indicador_mga__producto_mga__programa_mga__sector_mga",
            "indicador_mga__producto_mga__medido_a_traves_de", "programa_pdd__sector_pdd__linea_estrategica")
            .prefetch_related("dependencias_responsables", "indicadores_pdd"))

    @staticmethod
    def _celdas_de(f, cols):
        abrir = format_html(
            '<button type="button" class="abrir" data-url="{}" aria-expanded="false" title="Proyectos de la meta">+</button>',
            reverse("admin:siifweb_metaindicador_matriz_proyectos", args=(f["id"],))
        ) if f["desplegable"] else mark_safe('<span class="abrir"></span>')
        return celdas(f, cols, format_html('{}<a href="{}" title="Ficha de la meta">{}</a>', abrir,
                                           reverse("admin:siifweb_metaindicador_ficha", args=(f["id"],)),
                                           f["codigo"] or "Sin código"))

    def matriz(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        filas = self._filas_de_la_matriz(request)
        cols = columnas()
        if request.GET.get("descargar") == "xlsx":
            # Con las columnas y, si hay filtros, las metas que estan a la vista: los dos se aplican en la pantalla
            grupos = request.GET.get("grupos", "").split(",")
            if "metas" in request.GET:
                elegidas = set(request.GET["metas"].split(","))
                filas = [f for f in filas if str(f["id"]) in elegidas]
            return self._matriz_en_excel(filas, [c for c in cols if not c[3] or c[3] in grupos])
        for f in filas:
            f["celdas"] = self._celdas_de(f, cols)
        contexto = {
            **self.admin_site.each_context(request), "opts": self.opts, "title": "Matriz de metas",
            "cl": {"model_admin": self},          # de aqui toma Unfold que la pagina va a todo el ancho
            "filas": filas, "grupos": GRUPOS,
            "columnas": encabezados(cols),
            "url_lista": reverse("admin:siifweb_metaindicador_changelist"),
            **self.formularios_del_modal(request),
        }
        return TemplateResponse(request, "siifweb/metas_matriz.html", contexto)

    def _matriz_en_excel(self, filas, cols):
        from .reportes import a_excel
        libro = a_excel(filas, columnas=cols, hoja="Metas", tabla="MatrizMetas", con_formato=False,
                        anchos_col={"indicador": 60, "unidad": 18, "producto_descripcion": 80})
        respuesta = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        respuesta["Content-Disposition"] = 'attachment; filename="matriz_metas.xlsx"'
        libro.save(respuesta)
        return respuesta

    def matriz_proyectos(self, request, meta_id):
        """La tabla de detalle de los proyectos de una meta, que va debajo de su fila. Con ?fila=1 trae tambien la
        fila de la meta, para actualizarla despues de guardar en el modal."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        meta = self.model.objects.filter(pk=meta_id).first()
        if meta is None:
            raise Http404("No hay meta con ese id.")
        proyectos, vigencias = detalle_de_proyectos(meta)
        datos, _, _ = self.datos_del_modal(request, meta, [p["pk"] for p in proyectos])
        for p in proyectos:      # el enlace del modal lee la programacion; aqui hay una fila por proyecto, sin vigencia
            p["modal"] = {**datos[p["pk"]], "programacion": ProgramacionMeta(proyecto=p["proyecto"], meta=meta)}
        contexto = {"proyectos": proyectos, "vigencias": vigencias,
                    # Estas columnas, solo si algun proyecto las llena
                    "sin_vigencia": any(p["sin_vigencia"] for p in proyectos),
                    "con_reportes": any(p["reportes"] for p in proyectos)}
        if request.GET.get("fila"):
            contexto["celdas"] = self._celdas_de(self._filas_de_la_matriz(request, pk=meta_id)[0], columnas())
        return TemplateResponse(request, "siifweb/_matriz_proyectos.html", contexto)
