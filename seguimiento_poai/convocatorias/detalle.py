"""Beneficiarios, indicadores MGA y fuentes de un proyecto de convocatoria (30/11/2026): una pantalla
propia con tres pestanas, como la programacion de SIIFWEB y regalias (antes eran pestanas en
linea del formulario). Las vistas estan en ProyectoConvocatoriaAdmin y usan las plantillas de la
programacion para la ventana de agregar y los estilos.

- Beneficiarios: un numero por tipo de beneficiario.
- Indicadores MGA: un bloque por vigencia con sus metas del plan y un valor por meta.
- Fuentes: un bloque por vigencia con sus fuentes, y por fuente el valor comprometido, el pagado
  y la moneda.

Como en la programacion, digitar, agregar o quitar no toca la base: lo que se ve viaja en la
pagina (campos ocultos "tipos", "vigencias", "metas-<v>" y "fuentes-<v>", y una casilla por valor:
v-<tipo>, v-<vigencia>-<meta>, c-, p- y m-<vigencia>-<fuente>). Guardar deja la pestana como se ve:
crea o cambia y borra lo vacio o en cero y lo quitado. Con una casilla con error no se guarda nada.
"""
from django.db import transaction
from django.db.models import Q

from siifweb import programacion_financiera as pf
from siifweb.models import Fuente, MetaIndicador

from .models import Moneda, TipoBeneficiario

PANELES = (("beneficiarios", "Beneficiarios", "beneficiarioproyecto"),
           ("metas", "Indicadores MGA", "metaproyectoconvocatoria"),
           ("fuentes", "Fuentes de financiación", "fuenteproyectoconvocatoria"))
CERO = pf.CERO
_ids = pf._ids


def _leer_o_none(texto):
    try:
        return pf.leer_valor(texto)
    except ValueError:
        return None


def leer_numero(texto):
    """'1250' -> 1250. Vacio -> 0. Un entero sin puntos ni comas; si no, ValueError."""
    limpio = (texto or "").strip()
    if not limpio:
        return 0
    if not limpio.isdigit():
        raise ValueError("Escriba un número entero, sin puntos ni comas.")
    return int(limpio)


def _sincronizar(registros, valores, clave_de, crear, cambiar):
    """Deja los registros como dicen los valores ({clave: valores}; None borra). Devuelve
    (creados, cambiados, borrados)."""
    valores = dict(valores)
    creados = cambiados = borrados = 0
    for r in registros:
        nuevo = valores.pop(clave_de(r), None)
        if nuevo is None:
            r.delete()
            borrados += 1
        elif cambiar(r, nuevo):
            cambiados += 1
    for clave, nuevo in valores.items():
        if nuevo is not None:
            crear(clave, nuevo)
            creados += 1
    return creados, cambiados, borrados


def _mensaje(creados, cambiados, borrados):
    return pf._mensaje(creados, cambiados, borrados)


# ---------------------------------------------------------------------------
# Beneficiarios
# ---------------------------------------------------------------------------

def beneficiarios_guardados(proyecto):
    return [b.tipo_id for b in proyecto.beneficiarios.select_related("tipo")]


def vista_beneficiarios(proyecto, tipos=None, digitados=None, errores=None):
    guardados = {b.tipo_id: b.numero for b in proyecto.beneficiarios.all()}
    tipos = beneficiarios_guardados(proyecto) if tipos is None else tipos
    por_id = {t.pk: t for t in TipoBeneficiario.objects.filter(pk__in=tipos)}
    digitados, errores = digitados or {}, errores or {}
    filas = []
    for t in sorted((por_id[x] for x in tipos if x in por_id), key=lambda t: t.nombre):
        clave = f"v-{t.pk}"
        guardado = guardados.get(t.pk)
        texto = digitados[clave] if clave in digitados else (str(guardado) if guardado else "")
        try:
            leido = leer_numero(texto)
        except ValueError:
            leido = None
        filas.append({"tipo": t, "texto": texto, "nombre": clave, "con": bool(leido),
                      "cambio": leido is None or leido != (guardado or 0), "error": errores.get(clave, "")})
    por_borrar = sum(1 for t in guardados if t not in {f["tipo"].pk for f in filas})
    return {"filas": filas, "tipos": [f["tipo"].pk for f in filas], "por_borrar": por_borrar,
            "errores": len(errores), "pendiente": bool(por_borrar) or any(f["cambio"] for f in filas)}


def guardar_beneficiarios(proyecto, tipos, digitados):
    validos = set(TipoBeneficiario.objects.filter(pk__in=tipos).values_list("pk", flat=True))
    valores, errores = {}, {}
    for t in (t for t in tipos if t in validos):
        clave = f"v-{t}"
        try:
            numero = leer_numero(digitados.get(clave, ""))
        except ValueError as error:
            errores[clave] = str(error)
            continue
        valores[t] = numero or None
    if errores:
        return errores, ""

    def cambiar(r, numero):
        if r.numero == numero:
            return False
        r.numero = numero
        r.save(update_fields=["numero", "fecha_actualizacion"])
        return True

    with transaction.atomic():
        cuentas = _sincronizar(list(proyecto.beneficiarios.all()), valores, lambda r: r.tipo_id,
                               lambda t, numero: proyecto.beneficiarios.create(tipo_id=t, numero=numero), cambiar)
    return {}, _mensaje(*cuentas)


# ---------------------------------------------------------------------------
# Indicadores MGA y fuentes: bloques por vigencia, {vigencia: [ids]}
# ---------------------------------------------------------------------------

def estado_guardado(proyecto, panel):
    estado = {}
    filas = (proyecto.metas.values_list("vigencia", "meta_id") if panel == "metas"
             else proyecto.fuentes.values_list("vigencia", "fuente_id"))
    for v, x in filas:
        lista = estado.setdefault(v, [])
        if x not in lista:
            lista.append(x)
    return estado


def estado_de(datos, panel):
    """Lo que se ve, leido del formulario: {vigencia: [ids]}; en beneficiarios, [tipos]."""
    if panel == "beneficiarios":
        return _ids(datos.getlist("tipos"))
    return {v: _ids(datos.getlist(f"{panel}-{v}"))
            for v in _ids(datos.getlist("vigencias"), set(pf.vigencias_validas()))}


def cambiar_estado(estado, datos, panel):
    """Aplica lo que pide el boton: agregar o quitar un tipo de beneficiario, una vigencia, o una
    meta o una fuente de una vigencia (en)."""
    if panel == "beneficiarios":
        pf._agregar_o_quitar(estado, datos, "tipo")
        return estado
    for v in _ids([datos.get("agregar_vigencia")], set(pf.vigencias_validas())):
        estado.setdefault(v, [])
    for v in _ids([datos.get("quitar_vigencia")]):
        estado.pop(v, None)
    en = _ids([datos.get("en")])
    if en and en[0] in estado:
        pf._agregar_o_quitar(estado[en[0]], datos, "meta" if panel == "metas" else "fuente")
    return estado


def digitados_de(datos):
    """Las casillas del formulario (v-, c-, p- y m-), con su texto."""
    return {clave: datos.get(clave, "") for clave in datos
            if clave[:2] in ("v-", "c-", "p-", "m-") and all(p.isdigit() for p in clave[2:].split("-"))}


def _bloques(estado, objetos, orden):
    return [(v, sorted((objetos[x] for x in estado[v] if x in objetos), key=orden)) for v in sorted(estado)]


def vista_metas(proyecto, estado=None, digitados=None, errores=None):
    estado = estado_guardado(proyecto, "metas") if estado is None else estado
    guardados = {(r.vigencia, r.meta_id): r.valor for r in proyecto.metas.all()}
    metas = {m.pk: m for m in MetaIndicador.objects.filter(pk__in={x for ids in estado.values() for x in ids})
             .select_related("indicador_mga__unidad_medida")}
    digitados, errores = digitados or {}, errores or {}
    bloques, visibles = [], set()
    for v, lista in _bloques(estado, metas, lambda m: m.codigo or ""):
        filas = []
        for m in lista:
            clave = f"v-{v}-{m.pk}"
            visibles.add((v, m.pk))
            guardado = guardados.get((v, m.pk))
            texto = digitados[clave] if clave in digitados else pf.en_casilla(guardado)
            leido = _leer_o_none(texto)
            filas.append({"meta": m, "unidad": m.indicador_mga.unidad_medida, "texto": texto, "nombre": clave,
                          "con": bool(leido), "cambio": leido is None or leido != (guardado or CERO),
                          "error": errores.get(clave, "")})
        bloques.append({"vigencia": v, "filas": filas, "ids": [f["meta"].pk for f in filas]})
    por_borrar = sum(1 for clave in guardados if clave not in visibles)
    return {"bloques": bloques, "por_borrar": por_borrar, "errores": len(errores),
            "pendiente": bool(por_borrar) or any(f["cambio"] for b in bloques for f in b["filas"])}


def guardar_metas(proyecto, estado, digitados):
    validas = set(MetaIndicador.objects.filter(pk__in={x for ids in estado.values() for x in ids})
                  .values_list("pk", flat=True))
    valores, errores = {}, {}
    for v, ids in estado.items():
        for m in (m for m in ids if m in validas):
            clave = f"v-{v}-{m}"
            try:
                valor = pf.leer_valor(digitados.get(clave, ""))
            except ValueError as error:
                errores[clave] = str(error)
                continue
            valores[(v, m)] = valor or None
    if errores:
        return errores, ""

    def cambiar(r, valor):
        if r.valor == valor:
            return False
        r.valor = valor
        r.save(update_fields=["valor", "fecha_actualizacion"])
        return True

    with transaction.atomic():
        cuentas = _sincronizar(list(proyecto.metas.all()), valores, lambda r: (r.vigencia, r.meta_id),
                               lambda clave, valor: proyecto.metas.create(vigencia=clave[0], meta_id=clave[1], valor=valor),
                               cambiar)
    return {}, _mensaje(*cuentas)


def vista_fuentes(proyecto, estado=None, digitados=None, errores=None):
    estado = estado_guardado(proyecto, "fuentes") if estado is None else estado
    guardados = {(r.vigencia, r.fuente_id): r for r in proyecto.fuentes.all()}
    fuentes = {f.pk: f for f in Fuente.objects.filter(pk__in={x for ids in estado.values() for x in ids})}
    digitados, errores = digitados or {}, errores or {}
    bloques, visibles = [], set()
    for v, lista in _bloques(estado, fuentes, pf._orden_de_fuente):
        filas = []
        for f in lista:
            visibles.add((v, f.pk))
            g = guardados.get((v, f.pk))
            casillas = []
            for letra, campo, etiqueta in (("c", "valor_comprometido", "valor comprometido"),
                                           ("p", "valor_pagado", "valor pagado")):
                clave = f"{letra}-{v}-{f.pk}"
                guardado = getattr(g, campo) if g else None
                texto = digitados[clave] if clave in digitados else pf.en_casilla(guardado)
                leido = _leer_o_none(texto)
                casillas.append({"texto": texto, "nombre": clave, "etiqueta": etiqueta, "con": bool(leido),
                                 "cambio": leido is None or leido != (guardado or CERO), "error": errores.get(clave, "")})
            clave = f"m-{v}-{f.pk}"
            guardada = g.moneda if g else Moneda.COP
            moneda = digitados.get(clave, guardada)
            filas.append({"fuente": f, "casillas": casillas,
                          "moneda": {"valor": moneda, "nombre": clave, "cambio": bool(g) and moneda != guardada}})
        bloques.append({"vigencia": v, "filas": filas, "ids": [f["fuente"].pk for f in filas]})
    por_borrar = sum(1 for clave in guardados if clave not in visibles)
    cambios = any(c["cambio"] for b in bloques for f in b["filas"] for c in (*f["casillas"], f["moneda"]))
    return {"bloques": bloques, "por_borrar": por_borrar, "errores": len(errores), "monedas": Moneda.choices,
            "pendiente": bool(por_borrar) or cambios}


def guardar_fuentes(proyecto, estado, digitados):
    validas = set(Fuente.objects.filter(pk__in={x for ids in estado.values() for x in ids}).values_list("pk", flat=True))
    monedas = set(Moneda.values)
    valores, errores = {}, {}
    for v, ids in estado.items():
        for f in (f for f in ids if f in validas):
            leidos = []
            for letra in ("c", "p"):
                clave = f"{letra}-{v}-{f}"
                try:
                    leidos.append(pf.leer_valor(digitados.get(clave, "")) or None)
                except ValueError as error:
                    errores[clave] = str(error)
            moneda = digitados.get(f"m-{v}-{f}", Moneda.COP)
            if moneda not in monedas:
                errores[f"m-{v}-{f}"] = "Elija la moneda de la lista."
            if len(leidos) == 2 and moneda in monedas:
                valores[(v, f)] = (leidos[0], leidos[1], moneda) if any(leidos) else None
    if errores:
        return errores, ""

    def cambiar(r, nuevo):
        if (r.valor_comprometido, r.valor_pagado, r.moneda) == nuevo:
            return False
        r.valor_comprometido, r.valor_pagado, r.moneda = nuevo
        r.save(update_fields=["valor_comprometido", "valor_pagado", "moneda", "fecha_actualizacion"])
        return True

    with transaction.atomic():
        cuentas = _sincronizar(list(proyecto.fuentes.all()), valores, lambda r: (r.vigencia, r.fuente_id),
                               lambda clave, nuevo: proyecto.fuentes.create(
                                   vigencia=clave[0], fuente_id=clave[1], valor_comprometido=nuevo[0],
                                   valor_pagado=nuevo[1], moneda=nuevo[2]),
                               cambiar)
    return {}, _mensaje(*cuentas)


# ---------------------------------------------------------------------------
# La ventana para agregar
# ---------------------------------------------------------------------------

def opciones(tipo, texto="", excluir=(), pagina=1):
    """Una pagina del listado de vigencias, tipos de beneficiario, metas o fuentes, sin los que ya
    estan. Vigencias y fuentes, como en la programacion (las fuentes SIIFWEB primero). Devuelve lo
    mismo que siifweb.programacion_financiera.opciones."""
    if tipo in ("vigencia", "fuente"):
        return pf.opciones(tipo, texto, excluir, pagina)
    texto = (texto or "").strip()
    presentes = _ids(excluir)
    if tipo == "tipo":
        todas = TipoBeneficiario.objects.exclude(pk__in=presentes)
        if texto:
            todas = todas.filter(nombre__icontains=texto)
        a_tupla = lambda t: (t.pk, t.nombre, "", False, "")      # noqa: E731
    else:
        todas = MetaIndicador.objects.filter(estado=True).exclude(pk__in=presentes).order_by("codigo")
        if texto:
            todas = todas.filter(Q(codigo__icontains=texto) | Q(descripcion__icontains=texto)
                                 | Q(indicador_mga__codigo__icontains=texto))
        a_tupla = lambda m: (m.pk, m.codigo, m.descripcion, False, "")      # noqa: E731
    total = todas.count()
    paginas = max(1, -(-total // pf.POR_PAGINA))
    pagina = min(max(int(pagina) if str(pagina).isdigit() else 1, 1), paginas)
    lista = [a_tupla(x) for x in todas[(pagina - 1) * pf.POR_PAGINA:pagina * pf.POR_PAGINA]]
    return {"lista": lista, "pagina": pagina, "paginas": paginas, "total": total,
            "desde": (pagina - 1) * pf.POR_PAGINA + 1 if total else 0, "hasta": (pagina - 1) * pf.POR_PAGINA + len(lista)}
