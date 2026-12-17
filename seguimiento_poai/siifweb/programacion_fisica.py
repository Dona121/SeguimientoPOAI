"""La pestana Fisica de la programacion de un proyecto. La misma para SIIFWEB (siifweb.Proyecto, desde el 17/12/2026)
y regalias (regalias.ProyectoRegalias, donde nacio el 4/12/2026): trabaja con proyecto.indicadores_programados y sus
vigencias, que se llaman igual en los dos. La financiera y lo comun estan en siifweb/programacion_financiera.py; las
vistas, en siifweb/programacion_admin.py, que usa este modulo para las dos pestanas.

- Como en las plataformas del gobierno: primero los indicadores del proyecto con su meta total y si acumulan
  (ProgramacionIndicador) y despues la programacion por vigencia. Cada vigencia muestra todos los indicadores del
  proyecto. Al guardar, un indicador necesita Acumula y meta total. Sin valores en ninguna vigencia se guarda igual:
  queda por programar.
- El cuadre de las vigencias con la meta total (la suma si acumula; si no, el maximo o el promedio) no se exige al
  guardar desde el 7/12/2026 (pedido del usuario): hay proyectos viejos de los que no se sabe con exactitud lo
  programado en vigencias pasadas, y se programa con lo que se tiene mientras se consigue el dato. Se revisa a mano
  con el boton Verificar (matriz_fisica con verificar=True), que no guarda. Una casilla que no es un numero sale con
  su error y ese indicador no se da por cuadrado (revision de codigo, 17/12/2026).
- El cero se guarda (pedido del usuario, 5/12/2026): marca una vigencia que no se programo. Una casilla vacia
  no deja fila; un 0 escrito si. En el cuadre el cero no cuenta (ni en la suma ni en el promedio).
- Cada indicador lleva las metas del plan de desarrollo a las que aporta (pedido del usuario, 7/12/2026 y
  10/12/2026): las elige el equipo, a mano, en la misma ventana con buscador de agregar un indicador
  (tipo=meta_pdd&indicador=<id>). Son opcionales y nada las asigna ni las sugiere (tampoco por el indicador MGA).
  Viajan en el campo oculto meta_pdd-<indicador> separadas por comas; elegir una la agrega
  (meta_pdd_mas-<indicador>) y la x de cada una la quita (meta_pdd_menos-<indicador>).
- Cada indicador dice si el proyecto se formulo con el (pedido del usuario, 8/12/2026): Si o No, obligatorio al
  guardar como Acumula. No es para los que se agregan porque el proyecto tambien los cumple sin estar en su
  formulacion oficial. Un indicador ya guardado conserva lo suyo si su casilla no llega (pestana abierta desde
  antes de la columna); uno nuevo sin casilla no se guarda.
- Un indicador con avances en el seguimiento fisico no se quita del listado (decision del usuario, 7/12/2026:
  el avance va contra el indicador programado). La pestana no le muestra el boton de quitar y Guardar no
  guarda si llega sin el. Sus vigencias si se cambian o se quitan libremente.

En el estado de la pestana fisica, la clave INDICADORES (0, que no es una vigencia) es el bloque de
indicadores del proyecto; las demas claves son las vigencias. La ventana de agregar un indicador va con
en=0. En la pagina viajan los campos ocultos "indicadores" y "vigencias", y las casillas acumula-<indicador>
y formulado-<indicador> ("1" o "0"), meta-<indicador> y v-<vigencia>-<indicador>; en los digitados,
("acumula", indicador), ("formulado", indicador), ("meta", indicador) y (vigencia, indicador).
"""
from django.db import transaction
from django.db.models import Q
from django.utils.html import strip_tags

from . import programacion_financiera as _financiera
from .comun import bloquear
from .models import IndicadorCatalogo, IndicadorProgramadoBase, MetaIndicador
from .programacion_financiera import (CERO, PLURAL, POR_PAGINA, SIN_ENTIDAD, cambiar_estado, con_producto,  # noqa: F401
                                      descuadres, en_casilla, guardar, huella_de, ids_de, leer_o_none, leer_valor,
                                      marcadas, matriz, mensaje_de_guardado, mensaje_descuadre, opciones,
                                      productos_de_la_fisica, productos_financieros, versiones_del_catalogo,
                                      vigencias_validas)

VERIFICAR_FISICA = True     # la pestana fisica tiene el boton Verificar (siifweb.programacion_admin.pf_matriz)
INDICADORES = 0
QUITAR = "quitar"      # la clave del error de un indicador con avances que se quito
ACUMULA = {"1": True, "0": False}     # tambien para formulado: Si o No


def vigencias_guardadas(proyecto):
    """Lo programado por vigencia de los indicadores del proyecto (ProgramacionFisica, o la de regalias)."""
    modelo = proyecto.indicadores_programados.model._meta.get_field("vigencias").related_model
    return modelo.objects.filter(indicador_programado__proyecto=proyecto)


# ---------------------------------------------------------------------------
# El estado de la pestana fisica: los indicadores del proyecto y las vigencias
# ---------------------------------------------------------------------------

def _con_indicadores(indicadores, vigencias):
    """{0: indicadores, vigencia: los mismos indicadores...}: cada vigencia muestra todos."""
    estado = {INDICADORES: {"indicadores": list(indicadores)}}
    for v in vigencias:
        estado[v] = {"indicadores": list(indicadores)}
    return estado


def indicadores_de(estado):
    return estado.get(INDICADORES, {}).get("indicadores", [])


def vigencias_de(estado):
    return sorted(v for v in estado if v != INDICADORES)


def estado_guardado(proyecto, fisica=False):
    """Lo que se ve al abrir. La fisica: los indicadores programados y las vigencias que tienen valores."""
    if not fisica:
        return _financiera.estado_guardado(proyecto)
    indicadores = list(proyecto.indicadores_programados.order_by("indicador__codigo")
                       .values_list("indicador_id", flat=True))
    vigencias = vigencias_guardadas(proyecto).order_by().values_list("vigencia", flat=True).distinct()
    return _con_indicadores(indicadores, sorted(set(vigencias)))


def huella(proyecto, fisica=False):
    """Una huella de lo guardado en la pestana: si al guardar no es la de cuando se abrio, otra persona la cambio."""
    if not fisica:
        return _financiera.huella(proyecto)
    filas = [("i", p.indicador_id, p.acumula, p.formulado, p.meta_total, *sorted(m.pk for m in p.metas_pdd.all()))
             for p in proyecto.indicadores_programados.prefetch_related("metas_pdd")]
    filas += [("v", *f) for f in vigencias_guardadas(proyecto).order_by()
              .values_list("indicador_programado__indicador_id", "vigencia", "valor")]
    return huella_de(filas)


def estado_de(datos, fisica=False):
    """Lo que se ve, leido del formulario. La fisica: los indicadores del proyecto y las vigencias."""
    if not fisica:
        return _financiera.estado_de(datos)
    return _con_indicadores(ids_de(datos.getlist("indicadores")), ids_de(datos.getlist("vigencias"),
                                                                     set(vigencias_validas())))


def digitados_de(datos):
    """Las casillas de siempre y, en la fisica, la meta total, si acumula, si se formulo con el y las metas PDD de
    cada indicador. Las metas PDD quedan en ("meta_pdd", indicador) como ids separados por comas, ya con la que se
    agrega (meta_pdd_mas) y sin la que se quita (meta_pdd_menos)."""
    digitados = _financiera.digitados_de(datos)
    mas, menos = {}, {}
    for clave in datos:
        partes = clave.split("-")
        if len(partes) != 2 or not partes[1].isdecimal():
            continue
        if partes[0] in ("meta", "acumula", "formulado", "meta_pdd"):
            digitados[(partes[0], int(partes[1]))] = datos.get(clave, "")
        elif partes[0] == "meta_pdd_mas":
            mas[int(partes[1])] = datos.get(clave, "")
        elif partes[0] == "meta_pdd_menos":
            menos[int(partes[1])] = datos.get(clave, "")
    for i in set(mas) | set(menos):
        piezas = _piezas(digitados.get(("meta_pdd", i), "")) + _piezas(mas.get(i, ""))
        quitar = set(_piezas(menos.get(i, "")))
        digitados[("meta_pdd", i)] = ",".join(dict.fromkeys(p for p in piezas if p not in quitar))
    return digitados


def _piezas(texto):
    """Los ids escritos en el campo oculto de las metas PDD ("12,45"), como texto y sin repetir."""
    return list(dict.fromkeys(p.strip() for p in str(texto or "").split(",") if p.strip()))


# ---------------------------------------------------------------------------
# Cuadre con la meta total
# ---------------------------------------------------------------------------

def _numero(valor):
    return en_casilla(valor) or "0"


def resumen(cuadres):
    """Lo programado, como se muestra: "4.5" si acumula; "Máximo 3 - Promedio 2.5" si no."""
    if "suma" in cuadres:
        return _numero(cuadres["suma"])
    return f"Máximo {_numero(cuadres['maximo'])} - Promedio {_numero(cuadres['promedio'])}"


def explicar(cuadres, meta):
    """Por que no cuadra, en palabras del equipo."""
    if "suma" in cuadres:
        return (f"Acumula: la suma de las vigencias ({_numero(cuadres['suma'])}) tiene que ser la meta total "
                f"({_numero(meta)}).")
    return (f"No acumula: la meta total ({_numero(meta)}) tiene que ser el mayor valor de las vigencias "
            f"({_numero(cuadres['maximo'])}) o su promedio ({_numero(cuadres['promedio'])}).")


ELEGIR_FISICA = ("meta_pdd",)     # lo que la ventana de elegir de la pestana fisica escoge para un indicador
ACCION_ELEGIR = {"meta_pdd": "meta_pdd_mas"}     # elegir una meta PDD la agrega a las del indicador


def _etiqueta_meta_pdd(meta):
    """(codigo, el resto): lo mismo que str(meta), sin "None" cuando falta el codigo o el sector. El sector separa
    las metas con el mismo consecutivo e indicador MGA."""
    mga = meta.indicador_mga
    partes = (str(meta.sector_pdd) if meta.sector_pdd else "", f"{mga.codigo}: {strip_tags(mga.descripcion)}")
    return meta.codigo or "", " - ".join(p for p in partes if p)


def _id(texto):
    """El id escrito en una casilla, o None. Con mas de 18 cifras no es un id (sqlite no lo recibe)."""
    texto = str(texto or "").strip()
    return int(texto) if texto.isdecimal() and len(texto) <= 18 else None


def metas_del_pdd():
    return (MetaIndicador.objects.select_related("indicador_mga", "programa_pdd__sector_pdd")
            .order_by("codigo", "pk"))      # MT001, MT002...; MT085MS va junto a MT085


def etiqueta_meta_pdd(meta):
    """ "MT047 - sector - 450203400: Personas capacitadas", en una sola linea (el filtro de las listas)."""
    return " - ".join(p for p in _etiqueta_meta_pdd(meta) if p)


def etiquetas_meta_pdd(ids):
    """{id en texto: (codigo, resto)} de las metas del plan con esos ids (o textos con varios, "12,45")."""
    ids = {_id(p) for t in ids for p in _piezas(t)} - {None}
    return {str(m.pk): _etiqueta_meta_pdd(m) for m in metas_del_pdd().filter(pk__in=ids)} if ids else {}


def opciones_elegir(tipo, texto="", pagina=1):
    """La ventana de elegir la meta PDD de un indicador: buscador y listado por paginas, en el orden del plan.
    Busca por el codigo de la meta, el indicador MGA (codigo o nombre) y el sector. Solo las activas, como el
    selector de metas de convocatorias; una inactiva ya elegida se sigue viendo y guardando."""
    texto = (texto or "").strip()
    metas = metas_del_pdd().filter(estado=True)
    if texto:
        metas = metas.filter(Q(codigo__icontains=texto) | Q(descripcion__icontains=texto)
                             | Q(indicador_mga__codigo__icontains=texto)
                             | Q(indicador_mga__descripcion__icontains=texto)
                             | Q(programa_pdd__sector_pdd__descripcion__icontains=texto))
    total = metas.count()
    paginas = max(1, -(-total // POR_PAGINA))
    pagina = min(max(int(pagina) if str(pagina).isdecimal() else 1, 1), paginas)
    lista = [(m.pk, *_etiqueta_meta_pdd(m), False, "")
             for m in metas[(pagina - 1) * POR_PAGINA:pagina * POR_PAGINA]]
    return {"lista": lista, "pagina": pagina, "paginas": paginas, "total": total,
            "desde": (pagina - 1) * POR_PAGINA + 1 if total else 0, "hasta": (pagina - 1) * POR_PAGINA + len(lista),
            "titulo": "Elegir la meta del plan de desarrollo",
            "placeholder": "Buscar por código de la meta (MT), del indicador MGA o por palabras"}


def _texto_meta_pdd(programado):
    """Las metas PDD guardadas del indicador, como viajan en el campo oculto: "12,45", en el orden del plan."""
    if programado is None:
        return ""
    return ",".join(str(m.pk) for m in sorted(programado.metas_pdd.all(), key=lambda m: (m.codigo or "", m.pk)))


def _metas_en_orden(texto, etiquetas):
    """[(id en texto, (codigo, resto) o None)] de las metas del campo oculto, por codigo de la meta."""
    piezas = _piezas(texto)
    return sorted(((p, etiquetas.get(p)) for p in piezas),
                  key=lambda x: (x[1] is None, x[1][0] if x[1] else "", x[0]))


def _casilla(valor):
    """Lo guardado en una casilla de la fisica: el cero se ve como 0 (en_casilla lo deja vacio)."""
    return "" if valor is None else (en_casilla(valor) or "0")


def _texto_acumula(programado):
    return "" if programado is None else ("1" if programado.acumula else "0")


def _texto_formulado(programado):
    return "" if programado is None else ("1" if programado.formulado else "0")


# ---------------------------------------------------------------------------
# La pestana fisica
# ---------------------------------------------------------------------------

def matriz_fisica(proyecto, estado=None, digitados=None, errores=None, verificar=False):
    """El bloque de indicadores (Acumula, Meta total y lo programado) y un bloque por vigencia con todos
    los indicadores. Sin estado (al abrir) sale de lo guardado; con estado, lo que se ve, con lo digitado.
    Con verificar (el boton Verificar), dice que indicadores no cuadran con su meta total y marca las casillas que
    no se pueden leer; no guarda."""
    estado = estado_guardado(proyecto, fisica=True) if estado is None else estado
    digitados, errores = digitados or {}, dict(errores or {})
    if verificar:
        errores.update(_ilegibles(estado, digitados))
    guardados = {(f.vigencia, f.indicador_programado.indicador_id): f.valor
                 for f in vigencias_guardadas(proyecto).select_related("indicador_programado")}
    programados = {p.indicador_id: p for p in proyecto.indicadores_programados.prefetch_related("metas_pdd")}
    todos = {i.pk: i for i in IndicadorCatalogo.objects.filter(pk__in=indicadores_de(estado))
             .select_related("producto", "unidad_medida")}
    indicadores = sorted((todos[x] for x in indicadores_de(estado) if x in todos), key=lambda i: i.codigo)

    con_avances = set(proyecto.indicadores_programados.filter(avances__isnull=False)
                      .values_list("indicador_id", flat=True))
    textos_pdd = {i.pk: digitados.get(("meta_pdd", i.pk), _texto_meta_pdd(programados.get(i.pk)))
                  for i in indicadores}
    etiquetas_pdd = etiquetas_meta_pdd(textos_pdd.values())
    bloques, visibles, por_indicador = [], set(), {i.pk: [] for i in indicadores}
    for v in vigencias_de(estado):
        filas = []
        for i in indicadores:
            clave = (v, i.pk)
            visibles.add(clave)
            guardado = guardados.get(clave)
            texto = digitados[clave] if clave in digitados else _casilla(guardado)
            leido = leer_o_none(texto)
            vacia = not (texto or "").strip()
            por_indicador[i.pk].append(leido or CERO)
            # Vacia y cero no son lo mismo: el cero escrito se guarda
            cambio = (not vacia and leido is None) or (None if vacia else leido) != guardado
            filas.append({"indicador": i, "texto": texto, "nombre": f"v-{v}-{i.pk}", "con": not vacia,
                          "cambio": cambio, "error": errores.get(clave, "")})
        bloques.append({"vigencia": v, "filas": filas})

    metas = []
    for i in indicadores:
        guardado = programados.get(i.pk)
        texto_meta = digitados.get(("meta", i.pk), en_casilla(guardado.meta_total) if guardado else "")
        texto_acumula = digitados.get(("acumula", i.pk), _texto_acumula(guardado))
        texto_formulado = digitados.get(("formulado", i.pk), _texto_formulado(guardado))
        texto_pdd = textos_pdd[i.pk]
        acumula, meta = ACUMULA.get(texto_acumula), leer_o_none(texto_meta)
        con_valores = any(por_indicador[i.pk])
        cuadres = (IndicadorProgramadoBase.cuadres(acumula, por_indicador[i.pk])
                   if acumula is not None and con_valores else None)
        metas.append({
            "indicador": i, "texto_meta": texto_meta, "acumula": texto_acumula,
            "nombre_meta": f"meta-{i.pk}", "nombre_acumula": f"acumula-{i.pk}",
            "programado": resumen(cuadres) if cuadres else "",
            # Con una casilla ilegible no se puede decir si cuadra: sale su error y no el cuadre
            "descuadre": (_descuadre(acumula, meta, cuadres, con_valores)
                          if verificar and not any(c in errores for c in _casillas_de_numero(estado, i.pk)) else ""),
            "cambio_meta": meta is None or meta != (guardado.meta_total if guardado else CERO),
            "cambio_acumula": texto_acumula != _texto_acumula(guardado),
            "formulado": texto_formulado, "nombre_formulado": f"formulado-{i.pk}",
            "cambio_formulado": texto_formulado != _texto_formulado(guardado),
            "error_meta": errores.get(("meta", i.pk), ""), "error_acumula": errores.get(("acumula", i.pk), ""),
            "error_formulado": errores.get(("formulado", i.pk), ""),
            "con_avances": i.pk in con_avances,
            # Las metas PDD viajan en un campo oculto, separadas por comas; elegir agrega una y la x quita la suya
            "nombre_meta_pdd": f"meta_pdd-{i.pk}", "meta_pdd": ",".join(_piezas(texto_pdd)),
            "metas_pdd": _metas_en_orden(texto_pdd, etiquetas_pdd),
            "nombre_meta_pdd_mas": f"meta_pdd_mas-{i.pk}", "nombre_meta_pdd_menos": f"meta_pdd_menos-{i.pk}",
            "cambio_meta_pdd": set(_piezas(texto_pdd)) != set(_piezas(_texto_meta_pdd(guardado))),
            "error_meta_pdd": errores.get(("meta_pdd", i.pk), ""),
        })
        fila = metas[-1]
        # Los errores de la fila, en el orden de las columnas, debajo del indicador
        fila["notas"] = [e for e in (fila["error_acumula"], fila["error_formulado"], fila["error_meta"],
                                     fila["error_meta_pdd"]) if e]

    por_borrar = (len([c for c in guardados if c not in visibles])
                  + len([i for i in programados if i not in por_indicador]))
    pendiente = (bool(por_borrar) or any(f["cambio"] for b in bloques for f in b["filas"])
                 or any(m["cambio_meta"] or m["cambio_acumula"] or m["cambio_formulado"] or m["cambio_meta_pdd"]
                        for m in metas))
    # Los indicadores que se quitaron y tienen avances, y la meta PDD (un campo oculto): no son casillas en rojo
    # sino avisos aparte
    no_se_quitan = [texto for clave, texto in errores.items() if clave[0] == QUITAR]
    errores_pdd = len([clave for clave in errores if clave[0] == "meta_pdd"])
    return {"bloques": bloques, "metas": metas, "indicadores": [i.pk for i in indicadores],
            "verificado": verificar, "descuadrados": len([m for m in metas if m["descuadre"]]),
            "por_borrar": por_borrar, "errores": len(errores) - len(no_se_quitan) - errores_pdd,
            "errores_pdd": errores_pdd, "no_se_quitan": no_se_quitan, "descuadre": descuadres(proyecto), "pendiente": pendiente}


def _casillas_de_numero(estado, indicador):
    return [("meta", indicador), *((v, indicador) for v in vigencias_de(estado))]


def _ilegibles(estado, digitados):
    """{casilla: error} de las casillas digitadas que no son un numero valido."""
    errores = {}
    for i in indicadores_de(estado):
        for clave in _casillas_de_numero(estado, i):
            try:
                leer_valor(digitados.get(clave, ""))
            except ValueError as e:
                errores[clave] = str(e)
    return errores


def _descuadre(acumula, meta, cuadres, con_valores):
    """Lo que dice Verificar de un indicador: por que no cuadra, o que le falta para revisarlo. Sin valores en
    las vigencias no hay nada que cuadrar (queda por programar)."""
    if not con_valores:
        return ""
    if acumula is None or not meta:
        return "Para verificar, indique si acumula y la meta total."
    return explicar(cuadres, meta) if meta not in cuadres.values() else ""


def guardar_fisica(proyecto, estado, digitados):
    """Deja los indicadores del proyecto y su programacion por vigencia como se ven. Devuelve
    ({casilla: error}, mensaje). Con algun error no cambia nada:

    - una casilla que no es un numero valido (como en SIIFWEB);
    - un indicador sin Acumula, sin meta total o sin decir si el proyecto se formulo con el.

    Que las vigencias cuadren con la meta total ya no se exige (7/12/2026): lo revisa el boton Verificar.

    Un indicador sin valores en ninguna vigencia se guarda con su meta: queda por programar. Uno que se
    quito de la pestana se borra, con sus vigencias, salvo que tenga avances en el seguimiento fisico: entonces
    no se guarda nada y el indicador vuelve a la tabla (7/12/2026).

    Las metas PDD: cada una activa o ya guardada en el indicador. Si no llega su casilla (una pestana abierta desde
    antes de que existiera), se conservan las guardadas; solo la casilla vacia las quita. Lo mismo con formulado:
    sin su casilla se conserva el guardado (un indicador nuevo sin ella no se guarda)."""
    indicadores = list(IndicadorCatalogo.objects.filter(pk__in=indicadores_de(estado)).values_list("pk", flat=True))
    errores, nuevos = {}, {}
    guardadas = {}
    for indicador, meta in proyecto.indicadores_programados.filter(metas_pdd__isnull=False).values_list(
            "indicador_id", "metas_pdd"):
        guardadas.setdefault(indicador, set()).add(meta)
    formulados = dict(proyecto.indicadores_programados.values_list("indicador_id", "formulado"))
    elegidas = {i: (_piezas(digitados.get(("meta_pdd", i))) if ("meta_pdd", i) in digitados
                    else [str(m) for m in guardadas.get(i, ())]) for i in indicadores}
    activas = set(MetaIndicador.objects.filter(pk__in={_id(p) for ps in elegidas.values() for p in ps} - {None},
                                               estado=True).values_list("pk", flat=True))
    for i in indicadores:
        metas_pdd = {_id(p) for p in elegidas[i]}
        if None in metas_pdd or metas_pdd - activas - guardadas.get(i, set()):
            errores[("meta_pdd", i)] = "Una meta del PDD elegida no existe o no está activa: quítela y elíjala de nuevo."
            metas_pdd = set()
        valores = {}
        for v in vigencias_de(estado):
            texto = digitados.get((v, i), "")
            try:
                valor = leer_valor(texto)
            except ValueError as e:
                errores[(v, i)] = str(e)
                continue
            if (texto or "").strip():                       # el cero escrito tambien se guarda
                valores[v] = valor
        acumula = ACUMULA.get(digitados.get(("acumula", i), ""))
        if acumula is None:
            errores[("acumula", i)] = "Indique si el indicador acumula."
        formulado = (ACUMULA.get(digitados[("formulado", i)]) if ("formulado", i) in digitados
                     else formulados.get(i))
        if formulado is None:
            errores[("formulado", i)] = "Indique si el proyecto se formuló con este indicador."
        try:
            meta = leer_valor(digitados.get(("meta", i), ""))
        except ValueError as e:
            errores[("meta", i)] = str(e)
            continue
        if not meta:
            errores[("meta", i)] = "Escriba la meta total del indicador."
        nuevos[i] = (acumula, formulado, meta, valores, metas_pdd)
    errores.update(_quitados_con_avances(proyecto, indicadores))
    if errores:
        return _devolver_a_la_tabla(estado, errores), ""

    creados = cambiados = borrados = 0
    with transaction.atomic():
        # Como los guardados del seguimiento fisico: uno a la vez por proyecto. Otra vez la revision, ya bloqueado:
        # un avance guardado despues de la primera haria fallar el borrado (RESTRICT)
        bloquear(proyecto)
        tarde = _quitados_con_avances(proyecto, indicadores)
        if tarde:
            return _devolver_a_la_tabla(estado, tarde), ""
        existentes = {p.indicador_id: p for p in proyecto.indicadores_programados.prefetch_related("metas_pdd")}
        for i, programado in existentes.items():
            if i not in nuevos:
                borrados += programado.vigencias.count() or 1
                programado.delete()
        for i, (acumula, formulado, meta, valores, metas_pdd) in nuevos.items():
            programado = existentes.get(i)
            if programado is None:
                programado = proyecto.indicadores_programados.create(indicador_id=i, acumula=acumula, meta_total=meta,
                                                                     formulado=formulado)
                programado.metas_pdd.set(metas_pdd)
                creados += 0 if valores else 1     # sin vigencias, cuenta el indicador
            else:
                cambio = (programado.acumula, programado.formulado, programado.meta_total) != (acumula, formulado, meta)
                if cambio:
                    programado.acumula, programado.formulado, programado.meta_total = acumula, formulado, meta
                    programado.save(update_fields=["acumula", "formulado", "meta_total", "fecha_actualizacion"])
                if {m.pk for m in programado.metas_pdd.all()} != metas_pdd:
                    programado.metas_pdd.set(metas_pdd)
                    cambio = True
                cambiados += 1 if cambio else 0
            c, m, b = _sincronizar_vigencias(programado, valores)
            creados, cambiados, borrados = creados + c, cambiados + m, borrados + b
    return {}, mensaje_de_guardado(creados, cambiados, borrados)


def _quitados_con_avances(proyecto, indicadores):
    """{(QUITAR, indicador): "codigo - nombre"} de los indicadores con avances que no estan en la pestana. La base
    tampoco deja borrarlos (RESTRICT): esto es para decirlo antes, con el indicador."""
    return {(QUITAR, p.indicador_id): f"{p.indicador.codigo} - {p.indicador.nombre}"
            for p in (proyecto.indicadores_programados.exclude(indicador_id__in=indicadores)
                      .filter(avances__isnull=False).select_related("indicador").distinct())}


def _devolver_a_la_tabla(estado, errores):
    """Los indicadores con avances que se habian quitado vuelven a la pestana (con lo guardado), para que se
    pueda guardar lo demas sin tener que agregarlos de nuevo. Devuelve los errores."""
    for clave in errores:
        if clave[0] == QUITAR:
            for bloque in estado.values():
                if clave[1] not in bloque["indicadores"]:
                    bloque["indicadores"].append(clave[1])
    return errores


def _sincronizar_vigencias(programado, valores):
    """Deja las vigencias del indicador programado como dicen los valores {vigencia: valor}, con el cero
    incluido (el _sincronizar de SIIFWEB borra el cero). Devuelve (creados, cambiados, borrados)."""
    valores, creados, cambiados, borrados = dict(valores), 0, 0, 0
    for r in programado.vigencias.all():
        if r.vigencia not in valores:
            r.delete()
            borrados += 1
        else:
            nuevo = valores.pop(r.vigencia)
            if nuevo != r.valor:
                r.valor = nuevo
                r.save(update_fields=["valor", "fecha_actualizacion"])
                cambiados += 1
    for vigencia, valor in valores.items():
        programado.vigencias.create(vigencia=vigencia, valor=valor)
        creados += 1
    return creados, cambiados, borrados
