"""Programacion de un proyecto por vigencia: financiera y fisica. La misma para SIIFWEB
(siifweb.Proyecto) y regalias (regalias.ProyectoRegalias) desde el 30/11/2026; antes regalias tenia
una copia adaptada y SIIFWEB programaba por meta del plan de desarrollo.

Trabaja con proyecto.programacion_financiera y proyecto.programacion_fisica, que se llaman igual
en los dos (siifweb.ProgramacionFinanciera y ProgramacionFisica, regalias.ProgramacionFinancieraRegalias
y ProgramacionFisicaRegalias). Las dos son pestanas de la misma pantalla (programacion_admin):

- Financiera: un bloque por vigencia con sus entidades aportantes, las fuentes de cada una (filas)
  y sus productos del catalogo PIIP (columnas), y el valor en cada cruce. En regalias no va por
  producto desde el 30/11/2026 (el equipo determino que no hace falta): una sola casilla por
  fuente. Lo dice el modelo (con_producto). Lo programado antes de que existiera la entidad
  (27/11/2026) sale como "Sin entidad aportante", con un boton para asignarla, y mientras tenga
  valor la pestana no se guarda.
- Fisica: un bloque por vigencia con sus indicadores del catalogo PIIP y un valor por indicador
  (sin totales: cada indicador tiene su unidad).

Por el catalogo PIIP y no por las metas del plan, porque hay proyectos formulados con indicadores
que no estan en el plan (decision del usuario, 30/11/2026).

Digitar, agregar o quitar no toca la base: lo que se ve viaja en la pagina (campos ocultos
"vigencias", "entidades-<v>", "fuentes-<v>-<entidad>", "productos-<v>", "indicadores-<v>" y una
casilla por cruce: v-<vigencia>-<entidad>-<fuente>-<producto> en la financiera (sin el producto
en regalias), v-<vigencia>-<indicador> en la fisica). Guardar deja la pestana como se ve: crea o cambia los
valores y borra los vacios o en cero. Con una casilla con error no se guarda nada.

Entre las dos pestanas (lo que sigue es por producto: en regalias, sin producto en la financiera,
las dos pestanas no se cruzan):
- Las vigencias no tienen que coincidir: un proyecto puede tener fuentes en 2025 y 2027 y la meta
  fisica en 2026 (decision del usuario, 27/11/2026). Cada pestana muestra solo sus vigencias, y la
  relacion entre las dos es por producto, en todo el proyecto.
- Espejo: una vigencia nueva de la financiera empieza con los productos de los indicadores que
  tiene la fisica (en cualquier vigencia); se pueden quitar. Al agregar un producto o un
  indicador salen primero (marcados) los que tiene la otra pestana.
- Aviso de descuadre (no bloquea): productos con valor financiero sin ningun indicador con valor
  fisico, e indicadores con valor fisico cuyo producto no tiene valor financiero, en ninguna
  vigencia.

Los numeros se escriben como en las casillas del CUIPO: sin separador de miles y con punto
decimal (1500000.50); se leen con siifweb.cargas.decimal.
"""
import re
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, F, IntegerField, Q, Sum, Value, When, prefetch_related_objects

from .models import EntidadAportante, Fuente, IndicadorCatalogo, ProductoCatalogo, listado_vigencias

CERO = Decimal(0)
ENTEROS = 15
DECIMALES = 5
POR_PAGINA = 50
PLURAL = {"entidad": "entidades", "fuente": "fuentes", "producto": "productos", "indicador": "indicadores"}
SIN_ENTIDAD = 0            # la entidad de lo programado antes de que existiera el campo


# ---------------------------------------------------------------------------
# Numeros
# ---------------------------------------------------------------------------

def leer_valor(texto):
    """'1500000.5' -> Decimal('1500000.5'). Vacio -> cero. Lo que no se puede leer, ValueError.

    Se lee igual que las casillas del CUIPO (siifweb.cargas.decimal): el punto es el decimal."""
    from .cargas import decimal
    limpio = re.sub(r"[\s$]", "", texto or "")
    if not limpio:
        return CERO
    try:
        valor = decimal(limpio)
    except (ValueError, ArithmeticError):
        valor = None
    if valor is None or not valor.is_finite():
        raise ValueError("El valor tiene que ser un número (por ejemplo 1500000.50).")
    if valor < 0:
        raise ValueError("El valor no puede ser negativo.")
    if valor.as_tuple().exponent < -DECIMALES:
        raise ValueError(f"El valor admite hasta {DECIMALES} decimales.")
    if valor.adjusted() >= ENTEROS:
        raise ValueError(f"El valor admite hasta {ENTEROS} dígitos enteros.")
    return valor


def leer_o_none(texto):
    try:
        return leer_valor(texto)
    except ValueError:
        return None


def en_casilla(valor):
    """Decimal('1500000.50000') -> '1500000.5': como se escribe en la casilla, sin ceros de mas.
    Cero o None, vacio."""
    if not valor:
        return ""
    valor = Decimal(valor)
    valor = valor.quantize(Decimal(1)) if valor == valor.to_integral_value() else valor.normalize()
    return format(valor, "f")


def vigencias_validas():
    return [v for v, _ in listado_vigencias()]


def ids_de(valores, validos=None):
    """Enteros sin repetir, en el orden en que llegan (y solo los validos, si se dicen)."""
    vistos = []
    for v in valores or ():
        if str(v).isdecimal() and int(v) not in vistos and (validos is None or int(v) in validos):
            vistos.append(int(v))
    return vistos


def _bloque_vacio(fisica):
    return {"indicadores": []} if fisica else {"entidades": [], "fuentes": {}, "productos": []}


# ---------------------------------------------------------------------------
# Lo guardado
# ---------------------------------------------------------------------------

def con_producto(proyecto):
    """Si la financiera del proyecto va por producto: en SIIFWEB si; en regalias no, desde el
    30/11/2026 (el equipo determino que no hace falta). Lo dice el modelo de la programacion."""
    return any(campo.name == "producto" for campo in proyecto.programacion_financiera.model._meta.fields)


def _clave_financiera(por_producto):
    """La casilla de un valor guardado: (vigencia, entidad, fuente) y el producto si va por producto."""
    def clave(r):
        base = (r.vigencia, r.entidad_aportante_id or SIN_ENTIDAD, r.fuente_id)
        return base + (r.producto_id,) if por_producto else base
    return clave


def productos_financieros(proyecto):
    """Los productos con valor financiero, en cualquier vigencia (ninguno si no va por producto)."""
    if not con_producto(proyecto):
        return set()
    return set(proyecto.programacion_financiera.values_list("producto_id", flat=True))


def productos_de_la_fisica(proyecto):
    """Los productos de los indicadores con valor fisico, en cualquier vigencia."""
    return set(proyecto.programacion_fisica.values_list("indicador__producto_id", flat=True))


def marcadas(proyecto, tipo):
    """Lo que la ventana de agregar muestra primero y marcado, por lo que tiene la otra pestana."""
    if tipo == "producto":
        return productos_de_la_fisica(proyecto)
    if tipo == "indicador":
        return set(IndicadorCatalogo.objects.filter(producto_id__in=productos_financieros(proyecto))
                   .values_list("pk", flat=True))
    return set()


def _bloque_nuevo(proyecto, fisica):
    """Una vigencia nueva. En la financiera por producto empieza con los productos de la fisica."""
    bloque = _bloque_vacio(fisica)
    if not fisica and con_producto(proyecto):
        bloque["productos"] = sorted(productos_de_la_fisica(proyecto))
    return bloque


def estado_guardado(proyecto, fisica=False):
    """Lo que se ve al abrir: lo guardado en la pestana, con sus propias vigencias. Sin nada,
    ninguna vigencia: el usuario agrega la que necesita (28/11/2026)."""
    estado = {}
    if fisica:
        for v, i in proyecto.programacion_fisica.values_list("vigencia", "indicador_id"):
            bloque = estado.setdefault(v, _bloque_vacio(True))
            if i not in bloque["indicadores"]:
                bloque["indicadores"].append(i)
    else:
        campos = ("vigencia", "entidad_aportante_id", "fuente_id") + (("producto_id",) if con_producto(proyecto) else ())
        for v, e, f, *p in proyecto.programacion_financiera.values_list(*campos):
            e = e or SIN_ENTIDAD
            bloque = estado.setdefault(v, _bloque_vacio(False))
            if e not in bloque["entidades"]:
                bloque["entidades"].append(e)
            fuentes = bloque["fuentes"].setdefault(e, [])
            if f not in fuentes:
                fuentes.append(f)
            if p and p[0] not in bloque["productos"]:
                bloque["productos"].append(p[0])
    return estado


def estado_de(datos, fisica=False):
    """Lo que se ve, leido del formulario (campos ocultos)."""
    validas = set(vigencias_validas())
    vigencias = ids_de(datos.getlist("vigencias"), validas)
    if fisica:
        return {v: {"indicadores": ids_de(datos.getlist(f"indicadores-{v}"))} for v in vigencias}
    estado = {}
    for v in vigencias:
        entidades = ids_de(datos.getlist(f"entidades-{v}"))
        estado[v] = {"entidades": entidades,
                     "fuentes": {e: ids_de(datos.getlist(f"fuentes-{v}-{e}")) for e in entidades},
                     "productos": ids_de(datos.getlist(f"productos-{v}"))}
    return estado


def agregar_o_quitar(lista, datos, tipo, agregar=True):
    """Agrega o quita de la lista el id de agregar_<tipo> o quitar_<tipo>. La usa tambien convocatorias: sin
    guion bajo desde el 6/12/2026, como orden_de_fuente (revision de codigo, punto 26)."""
    for x in ids_de([datos.get(f"agregar_{tipo}")]) if agregar else ():
        if x not in lista:
            lista.append(x)
    for x in ids_de([datos.get(f"quitar_{tipo}")]):
        if x in lista:
            lista.remove(x)


def cambiar_estado(estado, datos, proyecto=None, fisica=False, digitados=None):
    """Aplica lo que pide el boton: agregar o quitar una vigencia; en una vigencia (`en`), un
    indicador, o en la financiera una entidad aportante, un producto (si va por producto) o una
    fuente de una entidad (`entidad`); o asignar la entidad a lo que no la tiene.

    Al agregar una vigencia en la financiera por producto trae los productos de la fisica, de
    cualquier vigencia (si se da el proyecto). Al asignar la entidad, lo digitado sin entidad pasa a ella
    (si se dan los `digitados`, que se cambian en el sitio)."""
    for v in ids_de([datos.get("agregar_vigencia")], set(vigencias_validas())):
        if v not in estado:
            estado[v] = _bloque_nuevo(proyecto, fisica) if proyecto is not None else _bloque_vacio(fisica)
    for v in ids_de([datos.get("quitar_vigencia")]):
        estado.pop(v, None)
    en = ids_de([datos.get("en")])
    if not (en and en[0] in estado):
        return estado
    v, bloque = en[0], estado[en[0]]
    if fisica:
        agregar_o_quitar(bloque["indicadores"], datos, "indicador")
        return estado
    agregar_o_quitar(bloque["productos"], datos, "producto")
    for e in ids_de([datos.get("agregar_entidad")]):
        if e != SIN_ENTIDAD and e not in bloque["entidades"]:
            bloque["entidades"].append(e)
            bloque["fuentes"].setdefault(e, [])
    for e in ids_de([datos.get("quitar_entidad")]):
        if e in bloque["entidades"]:
            bloque["entidades"].remove(e)
            bloque["fuentes"].pop(e, None)
    for e in ids_de([datos.get("asignar_entidad")]):
        if e != SIN_ENTIDAD and SIN_ENTIDAD in bloque["entidades"] and e not in bloque["entidades"]:
            bloque["entidades"][bloque["entidades"].index(SIN_ENTIDAD)] = e
            bloque["fuentes"][e] = bloque["fuentes"].pop(SIN_ENTIDAD, [])
            for clave in [c for c in (digitados or {}) if len(c) >= 3 and c[0] == v and c[1] == SIN_ENTIDAD]:
                digitados[(v, e) + clave[2:]] = digitados.pop(clave)
    entidad = ids_de([datos.get("entidad")])
    if entidad and entidad[0] in bloque["entidades"]:
        # a lo que no tiene entidad no se le agregan fuentes: solo se le quitan
        agregar_o_quitar(bloque["fuentes"].setdefault(entidad[0], []), datos, "fuente",
                          agregar=entidad[0] != SIN_ENTIDAD)
    return estado


def digitados_de(datos):
    """Las casillas: {(vigencia, entidad, fuente, producto): texto} en la financiera ((vigencia,
    entidad, fuente) sin producto) y {(vigencia, indicador): texto} en la fisica."""
    digitados = {}
    for clave in datos:
        partes = clave.split("-")
        if len(partes) in (3, 4, 5) and partes[0] == "v" and all(p.isdecimal() for p in partes[1:]):
            digitados[tuple(int(p) for p in partes[1:])] = datos.get(clave, "")
    return digitados


# ---------------------------------------------------------------------------
# Coincidencia entre las dos pestanas
# ---------------------------------------------------------------------------

def descuadres(proyecto):
    """{"sin_fisica": [productos], "sin_financiera": [indicadores]} de lo guardado, en todo el
    proyecto y sin mirar la vigencia; vacio si las dos pestanas coinciden. Sin producto en la
    financiera (regalias) no hay con que cruzarlas: vacio."""
    if not con_producto(proyecto):
        return {}
    financieros = productos_financieros(proyecto)
    fisicas = set(proyecto.programacion_fisica.values_list("indicador_id", "indicador__producto_id"))
    con_fisica = {p for _, p in fisicas}
    sin_fisica = sorted(ProductoCatalogo.objects.filter(pk__in=financieros - con_fisica).values_list("codigo", flat=True))
    sin_financiera = sorted(IndicadorCatalogo.objects.filter(pk__in={i for i, p in fisicas if p not in financieros})
                            .values_list("codigo", flat=True))
    if not (sin_fisica or sin_financiera):
        return {}
    return {"sin_fisica": sin_fisica, "sin_financiera": sin_financiera}


def mensaje_descuadre(proyecto):
    """La advertencia al guardar cuando las dos pestanas no coinciden, o vacio."""
    d = descuadres(proyecto)
    if not d:
        return ""
    detalle = []
    if d["sin_fisica"]:
        detalle.append("productos sin indicador en la física " + ", ".join(d["sin_fisica"]))
    if d["sin_financiera"]:
        detalle.append("indicadores sin valor financiero de su producto " + ", ".join(d["sin_financiera"]))
    return ("La programación financiera y la física no coinciden en ninguna vigencia: " + "; ".join(detalle)
            + ". Complete la otra pestaña o corrija esta.")


def _comun(bloques, guardados, visibles, errores, proyecto):
    por_borrar = [clave for clave in guardados if clave not in visibles]
    return {"bloques": bloques, "por_borrar": len(por_borrar), "errores": len(errores),
            "descuadre": descuadres(proyecto)}


# ---------------------------------------------------------------------------
# La pestana financiera
# ---------------------------------------------------------------------------

def _fuentes_del_estado(estado):
    return {x for b in estado.values() for fuentes in b["fuentes"].values() for x in fuentes}


def orden_de_fuente(fuente):
    """Las SIIFWEB por codigo y despues las que no lo tienen (regalias y otras), por nombre."""
    return fuente.codigo is None, (fuente.codigo or "").zfill(5), fuente.nombre


def _sin_lo_asignado(guardados, visibles):
    """Lo guardado, sin los valores sin entidad que ya se ven con una (asignada y aun sin
    guardar): esos no cuentan como valores que se van a borrar."""
    con_entidad = {(c[0],) + c[2:] for c in visibles if c[1] != SIN_ENTIDAD}
    return {clave: valor for clave, valor in guardados.items()
            if not (clave[1] == SIN_ENTIDAD and (clave[0],) + clave[2:] in con_entidad)}


def matriz(proyecto, estado=None, digitados=None, errores=None):
    """Un bloque por vigencia con sus entidades aportantes, las fuentes de cada una (filas), sus
    productos (columnas), los valores y totales. Sin estado (al abrir) sale de lo guardado; con
    estado (al agregar, quitar o guardar con errores) se muestra ese, con lo digitado; una casilla
    que no coincide con lo guardado queda como cambio pendiente. Lo que no tiene entidad va
    primero, para asignarsela. Sin producto (regalias) hay una sola columna, sin producto (None):
    el valor de cada fuente."""
    estado = estado_guardado(proyecto) if estado is None else estado
    por_producto = con_producto(proyecto)
    clave_de = _clave_financiera(por_producto)
    guardados = {clave_de(r): r.valor for r in proyecto.programacion_financiera.all()}
    entidades_por_id = {e.pk: e for e in EntidadAportante.objects.filter(
        pk__in={x for b in estado.values() for x in b["entidades"]})}
    fuentes_por_id = {f.pk: f for f in Fuente.objects.filter(pk__in=_fuentes_del_estado(estado))}
    productos_por_id = {p.pk: p for p in ProductoCatalogo.objects.filter(
        pk__in={x for b in estado.values() for x in b["productos"]})} if por_producto else {}
    de_la_fisica = productos_de_la_fisica(proyecto) if por_producto else set()
    digitados, errores = digitados or {}, errores or {}

    bloques, visibles = [], set()
    for v in sorted(estado):
        if por_producto:
            productos = sorted((productos_por_id[x] for x in estado[v]["productos"] if x in productos_por_id),
                               key=lambda p: p.codigo)
        else:
            productos = [None]
        entidades = sorted((e for e in estado[v]["entidades"] if e == SIN_ENTIDAD or e in entidades_por_id),
                           key=lambda e: (e != SIN_ENTIDAD, entidades_por_id[e].nombre if e in entidades_por_id else ""))
        grupos, por_columna = [], {_columna(p): CERO for p in productos}
        for e in entidades:
            fuentes = sorted((fuentes_por_id[x] for x in estado[v]["fuentes"].get(e, []) if x in fuentes_por_id),
                             key=orden_de_fuente)
            filas, total_grupo = [], CERO
            for f in fuentes:
                celdas, total_fila = [], CERO
                for p in productos:
                    clave = (v, e, f.pk) + (() if p is None else (p.pk,))
                    visibles.add(clave)
                    guardado = guardados.get(clave)
                    texto = digitados[clave] if clave in digitados else en_casilla(guardado)
                    leido = leer_o_none(texto)
                    celdas.append({"producto": p, "texto": texto, "nombre": "v-" + "-".join(map(str, clave)),
                                   "con": bool(leido), "cambio": leido is None or leido != (guardado or CERO),
                                   "error": errores.get(clave, "")})
                    por_columna[_columna(p)] += leido or CERO
                    total_fila += leido or CERO
                filas.append({"fuente": f, "celdas": celdas, "total": total_fila})
                total_grupo += total_fila
            grupos.append({"id": e, "entidad": entidades_por_id.get(e), "filas": filas,
                           "fuentes": [f.pk for f in fuentes], "total": total_grupo})
        bloques.append({
            "vigencia": v, "grupos": grupos, "productos": [p.pk for p in productos if p is not None],
            "columnas": [{"producto": p, "total": por_columna[_columna(p)], "en_fisica": _columna(p) in de_la_fisica}
                         for p in productos],
            "total": sum(por_columna.values(), CERO),
            "sin_entidad": any(g["id"] == SIN_ENTIDAD for g in grupos),
        })

    comun = _comun(bloques, _sin_lo_asignado(guardados, visibles), visibles, errores, proyecto)
    total_proyecto = proyecto.programacion_financiera.aggregate(t=Sum("valor"))["t"] or CERO
    return {
        **comun, "con_producto": por_producto, "total": sum((b["total"] for b in bloques), CERO),
        "pendiente": bool(comun["por_borrar"])
                     or any(c["cambio"] for b in bloques for g in b["grupos"] for f in g["filas"] for c in f["celdas"]),
        "sin_entidad": [b["vigencia"] for b in bloques if b["sin_entidad"]],
        "total_proyecto": total_proyecto,
    }


def _columna(producto):
    """La columna de un producto en la matriz; None, la unica columna sin producto."""
    return None if producto is None else producto.pk


def guardar(proyecto, estado, digitados):
    """Deja la programacion financiera como se ve. Devuelve ({casilla: error}, mensaje). Con algun
    error no cambia nada. Un valor sin entidad aportante es un error: hay que asignarsela
    (vaciarlo si lo borra). La fisica no se toca. Sin producto (regalias), un valor por fuente."""
    por_producto = con_producto(proyecto)
    entidades_validas = set(EntidadAportante.objects.filter(
        pk__in={x for b in estado.values() for x in b["entidades"]}).values_list("pk", flat=True)) | {SIN_ENTIDAD}
    fuentes_validas = set(Fuente.objects.filter(pk__in=_fuentes_del_estado(estado)).values_list("pk", flat=True))
    productos_validos = set(ProductoCatalogo.objects.filter(pk__in={x for b in estado.values() for x in b["productos"]})
                            .values_list("pk", flat=True)) if por_producto else {None}
    valores, errores = {}, {}
    for v, bloque in estado.items():
        for e in (e for e in bloque["entidades"] if e in entidades_validas):
            for f in bloque["fuentes"].get(e, []):
                for p in bloque["productos"] if por_producto else [None]:
                    if f in fuentes_validas and p in productos_validos:
                        clave = (v, e, f) + (() if p is None else (p,))
                        try:
                            valor = leer_valor(digitados.get(clave, ""))
                        except ValueError as error:
                            errores[clave] = str(error)
                            continue
                        if valor and e == SIN_ENTIDAD:
                            errores[clave] = "Asigne la entidad aportante antes de guardar."
                        else:
                            valores[clave] = valor
    if errores:
        return errores, ""
    def crear(clave, valor):
        producto = {"producto_id": clave[3]} if por_producto else {}
        proyecto.programacion_financiera.create(vigencia=clave[0], entidad_aportante_id=clave[1], fuente_id=clave[2],
                                                valor=valor, **producto)

    with transaction.atomic():
        cuentas = _sincronizar(list(proyecto.programacion_financiera.all()), valores, _clave_financiera(por_producto),
                               crear)
    return {}, mensaje_de_guardado(*cuentas)


# ---------------------------------------------------------------------------
# La pestana fisica
# ---------------------------------------------------------------------------

def matriz_fisica(proyecto, estado=None, digitados=None, errores=None):
    """Un bloque por vigencia con una fila por indicador, su unidad y su valor."""
    estado = estado_guardado(proyecto, fisica=True) if estado is None else estado
    guardados = {(r.vigencia, r.indicador_id): r.valor for r in proyecto.programacion_fisica.all()}
    todos = {i.pk: i for i in IndicadorCatalogo.objects.filter(
        pk__in={x for b in estado.values() for x in b["indicadores"]}).select_related("producto", "unidad_medida")}
    financieros = productos_financieros(proyecto)
    digitados, errores = digitados or {}, errores or {}
    bloques, visibles = [], set()
    for v in sorted(estado):
        filas = []
        for i in sorted((todos[x] for x in estado[v]["indicadores"] if x in todos), key=lambda i: i.codigo):
            clave = (v, i.pk)
            visibles.add(clave)
            guardado = guardados.get(clave)
            texto = digitados[clave] if clave in digitados else en_casilla(guardado)
            leido = leer_o_none(texto)
            filas.append({"indicador": i, "texto": texto, "nombre": f"v-{v}-{i.pk}", "con": bool(leido),
                          "cambio": leido is None or leido != (guardado or CERO), "error": errores.get(clave, ""),
                          "del_producto": i.producto_id in financieros})
        bloques.append({"vigencia": v, "filas": filas, "indicadores": [f["indicador"].pk for f in filas]})
    comun = _comun(bloques, guardados, visibles, errores, proyecto)
    return {**comun, "pendiente": bool(comun["por_borrar"]) or any(f["cambio"] for b in bloques for f in b["filas"])}


def guardar_fisica(proyecto, estado, digitados):
    """Deja la programacion fisica como se ve. Devuelve ({casilla: error}, mensaje). Con algun
    error no cambia nada; vacio o cero borra. La financiera no se toca."""
    validos = set(IndicadorCatalogo.objects.filter(pk__in={x for b in estado.values() for x in b["indicadores"]})
                  .values_list("pk", flat=True))
    valores, errores = {}, {}
    for v, bloque in estado.items():
        for i in bloque["indicadores"]:
            if i in validos:
                try:
                    valores[(v, i)] = leer_valor(digitados.get((v, i), ""))
                except ValueError as e:
                    errores[(v, i)] = str(e)
    if errores:
        return errores, ""
    with transaction.atomic():
        cuentas = _sincronizar(list(proyecto.programacion_fisica.all()), valores, lambda r: (r.vigencia, r.indicador_id),
                               lambda clave, valor: proyecto.programacion_fisica.create(
                                   vigencia=clave[0], indicador_id=clave[1], valor=valor))
    return {}, mensaje_de_guardado(*cuentas)


def _sincronizar(registros, valores, clave_de, crear):
    """Deja los registros como dicen los valores. Devuelve (creados, cambiados, borrados)."""
    valores = dict(valores)
    creados = cambiados = borrados = 0
    for r in registros:
        nuevo = valores.pop(clave_de(r), CERO)
        if not nuevo:
            r.delete()                      # uno por uno: en SIIFWEB la senal recalcula el total del proyecto
            borrados += 1
        elif nuevo != r.valor:
            r.valor = nuevo
            r.save(update_fields=["valor", "fecha_actualizacion"])
            cambiados += 1
    for clave, valor in valores.items():
        if valor:
            crear(clave, valor)
            creados += 1
    return creados, cambiados, borrados


def mensaje_de_guardado(creados, cambiados, borrados):
    partes = [f"{n} {texto}" for n, texto in ((creados, "nuevos"), (cambiados, "cambiados"), (borrados, "borrados")) if n]
    return ("Guardado: " + ", ".join(partes) + ".") if partes else "Sin cambios."


# ---------------------------------------------------------------------------
# El listado de la ventana para agregar
# ---------------------------------------------------------------------------

def versiones_del_catalogo(objeto):
    """"2021, 2025, 2026": las versiones del catalogo MGA en que esta un indicador o, en un
    producto, alguno de sus indicadores. Necesita versiones (o indicadores__versiones) precargado."""
    if isinstance(objeto, IndicadorCatalogo):
        versiones = objeto.versiones.all()
    else:
        versiones = {v for indicador in objeto.indicadores.all() for v in indicador.versiones.all()}
    return ", ".join(str(anio) for anio in sorted({v.fecha.year for v in versiones}))


def opciones(tipo, texto="", excluir=(), pagina=1, marcados=(), fuentes_primero=Fuente.Tipo.SIIFWEB):
    """Una pagina del listado de vigencias, entidades, fuentes, productos o indicadores que coinciden con el
    texto, sin los que ya estan. Los `marcados` (por la otra pestana) van primero.

    Las fuentes son el listado unico (29/11/2026): primero las del tipo `fuentes_primero` (SIIFWEB en
    los proyectos de SIIFWEB, regalias en los de regalias), luego las SIIFWEB y al final las otras.
    Devuelve {"lista": [(id, codigo, nombre, marcado, versiones)], "pagina", "paginas", "total", "desde",
    "hasta"}. `versiones` ("2021, 2025, 2026") solo en productos e indicadores: el catalogo PIIP trae todas
    las versiones del catalogo MGA y el buscador las ofrece todas (29/11/2026)."""
    texto = (texto or "").strip()
    presentes = ids_de(excluir)
    marcados = set(marcados)
    primero = Case(When(pk__in=marcados, then=Value(0)), default=Value(1), output_field=IntegerField())
    if tipo == "vigencia":
        todas = [(v, str(v), "", False, "") for v in reversed(vigencias_validas())
                 if v not in presentes and texto in str(v)]
    elif tipo == "fuente":
        orden = Case(When(tipo=fuentes_primero, then=Value(0)), When(tipo=Fuente.Tipo.SIIFWEB, then=Value(1)),
                     default=Value(2), output_field=IntegerField())
        todas = (Fuente.objects.exclude(pk__in=presentes).annotate(orden=orden)
                 .order_by("orden", F("codigo").asc(nulls_last=True), "nombre"))
        if texto:
            todas = todas.filter(Q(nombre__icontains=texto) | Q(codigo__icontains=texto))
    elif tipo == "entidad":
        todas = EntidadAportante.objects.exclude(pk__in=presentes).order_by("nombre")
        if texto:
            todas = todas.filter(Q(nombre__icontains=texto) | Q(nit__icontains=texto))
    elif tipo == "producto":
        todas = ProductoCatalogo.objects.exclude(pk__in=presentes)
        if texto:
            todas = todas.filter(Q(codigo__icontains=texto) | Q(nombre__icontains=texto))
        todas = todas.annotate(orden=primero).order_by("orden", "codigo")
    else:
        todas = IndicadorCatalogo.objects.exclude(pk__in=presentes).select_related("producto")
        if texto:
            todas = todas.filter(Q(codigo__icontains=texto) | Q(nombre__icontains=texto)
                                 | Q(producto__codigo__icontains=texto))
        todas = todas.annotate(orden=primero).order_by("orden", "codigo")
    total = len(todas) if isinstance(todas, list) else todas.count()
    paginas = max(1, -(-total // POR_PAGINA))
    pagina = min(max(int(pagina) if str(pagina).isdecimal() else 1, 1), paginas)
    tramo = todas[(pagina - 1) * POR_PAGINA:pagina * POR_PAGINA]
    if tipo == "fuente":
        lista = [(f.pk, f.etiqueta, f.nombre, False, "") for f in tramo]
    elif tipo == "entidad":
        lista = [(x.pk, x.nit, x.nombre, False, "") for x in tramo]
    elif tipo in ("producto", "indicador"):
        tramo = list(tramo)
        prefetch_related_objects(tramo, "versiones" if tipo == "indicador" else "indicadores__versiones")
        lista = [(x.pk, x.codigo, x.nombre, x.pk in marcados, versiones_del_catalogo(x)) for x in tramo]
    else:
        lista = list(tramo)
    return {"lista": lista, "pagina": pagina, "paginas": paginas, "total": total,
            "desde": (pagina - 1) * POR_PAGINA + 1 if total else 0, "hasta": (pagina - 1) * POR_PAGINA + len(lista)}
