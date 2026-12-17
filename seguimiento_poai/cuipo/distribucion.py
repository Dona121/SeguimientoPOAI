"""Precarga de la distribucion por BPIN (fase 3 del CUIPO).

Para cada BPIN con filas en el corte se crea una DistribucionBPIN con sus productos: los de la
formulacion PIIP con meta distinta de cero en la vigencia del corte (tabla InfoGeneral) que esten
en la lista CHIP. Un producto programado solo en otros anios no entra. Luego se aplica la regla:

- un producto: el 100 % de cada fila va a ese producto (valores de SIIFWEB);
- varios productos y un solo registro (fila) del corte: la matriz queda vacia, para digitar los
  valores por producto desde el reporte de AporteProductos del PIIP;
- varios productos y varios registros: manual. Se cuentan registros y no fuentes: una misma
  fuente puede venir en varios rubros;
- sin BPIN (proyecto 0): el 100 % al producto 0 - NO APLICA;
- sin productos en la lista CHIP: no se puede distribuir; queda con su observacion.

Las lineas nuevas llevan vigencia de gasto 1 (se cambia en la distribucion) y sus
cualitativos: tercero por regla, CPC 0 si el concepto no lo exige, detalle sectorial y politica
publica 0; si el mismo BPIN se envio en un periodo anterior de la vigencia, CPC, detalle y
politica se toman de esa linea (origen "antecedente"). Una distribucion que ya existe no se
toca.
"""
from collections import Counter, defaultdict
from decimal import ROUND_DOWN, Decimal

from django.db import transaction

from siifweb.models import IndicadorProyecto, MetaVigenciaIndicador

from .derivacion import Derivador, filas_cuipo
from .models import (CPC, AsociacionFuenteProducto, CorteEjecucionGastos, DetalleSectorial, DistribucionBPIN,
                     LineaCUIPO, PoliticaPublica, ProductoCUIPO, VigenciaGasto, periodo_de)

VIGENCIA_POR_DEFECTO = "1"
PRODUCTO_SIN_BPIN = "0"
CPC_NO_APLICA = "0"
DETALLE_NO_APLICA = "0"
POLITICA_NO_APLICA = "0"


def productos_piip(bpines, vigencia):
    """{bpin: [codigos de producto]} de la formulacion PIIP con meta distinta de cero en la
    vigencia (la del corte). Basta con que un indicador del producto tenga meta ese anio."""
    productos = defaultdict(set)
    metas = (MetaVigenciaIndicador.objects
             .filter(indicador_proyecto__formulacion__bpin__in=list(bpines), vigencia=vigencia).exclude(meta=0)
             .values_list("indicador_proyecto__formulacion__bpin", "indicador_proyecto__indicador__producto__codigo"))
    for bpin, codigo in metas:
        productos[bpin].add(codigo)
    return {bpin: sorted(codigos) for bpin, codigos in productos.items()}


def productos_formulados(bpines):
    """{bpin: {codigos de producto}} de la formulacion PIIP, sin mirar la programacion."""
    productos = defaultdict(set)
    for bpin, codigo in (IndicadorProyecto.objects.filter(formulacion__bpin__in=list(bpines))
                         .values_list("formulacion__bpin", "indicador__producto__codigo")):
        productos[bpin].add(codigo)
    return productos


class Cualitativos:
    """Los valores por defecto y los antecedentes de un corte, para armar lineas."""

    def __init__(self, corte):
        self.derivador = Derivador(corte.vigencia)
        self.vigencia = VigenciaGasto.objects.filter(codigo=VIGENCIA_POR_DEFECTO).first()
        self.cpc = CPC.objects.filter(codigo=CPC_NO_APLICA).first()
        self.detalle = DetalleSectorial.objects.filter(codigo=DETALLE_NO_APLICA).first()
        self.politica = PoliticaPublica.objects.filter(codigo=POLITICA_NO_APLICA).first()
        # Las lineas de la ultima distribucion enviada de cada BPIN en un corte anterior de la vigencia
        self.antecedentes = defaultdict(list)
        enviadas = (LineaCUIPO.objects
                    .filter(distribucion__estado=DistribucionBPIN.Estado.ENVIADO, distribucion__corte__vigencia=corte.vigencia,
                            distribucion__corte__fecha_fin__lt=corte.fecha_fin)
                    .select_related("fila", "producto", "cpc", "detalle_sectorial", "politica_publica")
                    .order_by("distribucion__corte__fecha_fin", "distribucion__corte__fecha_descarga",
                              "distribucion__corte", "pk"))
        for linea in enviadas:     # las del corte mas reciente reemplazan a las anteriores
            f = linea.fila
            previas = self.antecedentes[(f.proyecto, f.rubro, f.recurso, f.centro_costo, linea.producto.codigo)]
            if previas and previas[0].distribucion_id != linea.distribucion_id:
                previas.clear()
            previas.append(linea)

    def antecedente(self, fila, producto, vigencia):
        """La linea enviada de esa fila y producto: la de la misma vigencia del gasto o, si no hay, la ultima."""
        previas = self.antecedentes.get((fila.proyecto, fila.rubro, fila.recurso, fila.centro_costo, producto.codigo), [])
        return next((l for l in previas if l.vigencia_gasto_id == vigencia.pk), previas[-1] if previas else None)

    def linea(self, distribucion, fila, producto, vigencia=None, compromisos=0, obligaciones=0, pagos=0,
              origen_valores=LineaCUIPO.OrigenValores.MANUAL):
        """Una LineaCUIPO sin guardar, con sus cualitativos."""
        Origen = LineaCUIPO.Origen
        d = self.derivador.derivar(fila)
        vigencia = vigencia or self.vigencia
        antes = self.antecedente(fila, producto, vigencia)
        linea = LineaCUIPO(distribucion=distribucion, fila=fila, producto=producto,
                           vigencia_gasto=vigencia, compromisos=compromisos,
                           obligaciones=obligaciones, pagos=pagos, origen_valores=origen_valores)
        if d.tercero:
            linea.tercero, linea.origen_tercero = d.tercero, Origen.REGLA
        if antes and antes.cpc_id:
            linea.cpc, linea.origen_cpc = antes.cpc, Origen.ANTECEDENTE
        elif d.concepto and not d.concepto.requiere_cpc and self.cpc:
            linea.cpc, linea.origen_cpc = self.cpc, Origen.REGLA
        if antes and antes.detalle_sectorial_id:
            linea.detalle_sectorial, linea.origen_detalle_sectorial = antes.detalle_sectorial, Origen.ANTECEDENTE
        elif self.detalle:
            linea.detalle_sectorial, linea.origen_detalle_sectorial = self.detalle, Origen.REGLA
        if antes and antes.politica_publica_id:
            linea.politica_publica, linea.origen_politica_publica = antes.politica_publica, Origen.ANTECEDENTE
        elif self.politica:
            linea.politica_publica, linea.origen_politica_publica = self.politica, Origen.REGLA
        return linea


def regla_para(productos, filas):
    Regla = DistribucionBPIN.Regla
    if not productos:
        return Regla.SIN_PRODUCTOS
    if len(productos) == 1:
        return Regla.UN_PRODUCTO
    return Regla.PIIP if len(filas) == 1 else Regla.MANUAL


@transaction.atomic
def precargar(corte, bpines=None):
    """Crea las distribuciones que falten en el corte. Devuelve el mensaje del resultado."""
    periodo = periodo_de(corte)
    if periodo is None:
        raise ValueError(f"{corte}: el corte debe ir del 1 de enero al cierre de un trimestre "
                         f"(31/03, 30/06, 30/09 o 31/12) para tener periodo CUIPO.")
    if corte.estado != CorteEjecucionGastos.Estado.PROCESADO:
        # Si fallo al reemplazar el archivo, sus filas son todavia las del anterior
        raise ValueError(f"{corte}: no está procesado. Corrija su archivo antes de precargar la distribución.")
    contexto = Cualitativos(corte)
    if contexto.vigencia is None:
        raise ValueError("Faltan las listas CHIP: no está la vigencia del gasto 1.")

    por_bpin = defaultdict(list)
    for fila in filas_cuipo(corte).order_by("rubro", "recurso", "centro_costo"):
        if bpines is None or fila.proyecto in bpines:
            por_bpin[fila.proyecto].append(fila)
    existentes = set(corte.distribuciones.values_list("bpin", flat=True))
    con_bpin = [b for b in por_bpin if b != "0"]
    piip = productos_piip(con_bpin, corte.vigencia)
    formulados = productos_formulados(con_bpin)
    chip = {p.codigo: p for p in ProductoCUIPO.objects.filter(
        codigo__in={c for codigos in piip.values() for c in codigos} | {PRODUCTO_SIN_BPIN}, activo=True)}
    if "0" in por_bpin and PRODUCTO_SIN_BPIN not in chip:
        raise ValueError("Faltan las listas CHIP: no está el producto 0 - NO APLICA.")

    resumen, lineas, asociaciones = Counter(), [], []
    Regla = DistribucionBPIN.Regla
    for bpin, filas in sorted(por_bpin.items()):
        if bpin in existentes:
            resumen["ya estaban"] += 1
            continue
        observacion = ""
        if bpin == "0":
            productos, regla = [chip[PRODUCTO_SIN_BPIN]], Regla.SIN_BPIN
        else:
            codigos = piip.get(bpin, [])
            productos = [chip[c] for c in codigos if c in chip]
            faltan = [c for c in codigos if c not in chip]
            sin_meta = sorted(formulados[bpin] - set(codigos))
            notas = []
            if not formulados[bpin]:
                notas.append("El BPIN no tiene productos en la formulación PIIP.")
            elif not codigos:
                notas.append(f"Ningún producto del PIIP tiene meta programada en {corte.vigencia}.")
            elif sin_meta:
                notas.append(f"Sin meta en {corte.vigencia}, no se distribuyen: {', '.join(sin_meta)}.")
            if faltan:
                notas.append(f"Productos del PIIP que no están en la lista CHIP: {', '.join(faltan)}.")
            observacion = " ".join(notas)
            regla = regla_para(productos, filas)
        distribucion = DistribucionBPIN.objects.create(corte=corte, periodo=periodo, bpin=bpin, regla=regla,
                                                       observacion=observacion)
        distribucion.productos.set(productos)
        asociaciones += [AsociacionFuenteProducto(distribucion=distribucion, fila=f, producto=p)
                         for f in filas for p in productos]
        if regla in (Regla.UN_PRODUCTO, Regla.SIN_BPIN):
            lineas += [contexto.linea(distribucion, f, productos[0], compromisos=f.rp, obligaciones=f.obligacion,
                                      pagos=f.pago, origen_valores=LineaCUIPO.OrigenValores.SIIFWEB) for f in filas]
        resumen[regla] += 1
    AsociacionFuenteProducto.objects.bulk_create(asociaciones, batch_size=1000)
    LineaCUIPO.objects.bulk_create(lineas, batch_size=1000)

    etiquetas = {Regla.UN_PRODUCTO: "un producto (100 %)", Regla.PIIP: "varios productos y un registro (por digitar)",
                 Regla.MANUAL: "manuales", Regla.SIN_BPIN: "sin BPIN (producto 0)",
                 Regla.SIN_PRODUCTOS: "sin productos programados", "ya estaban": "ya estaban"}
    nuevas = sum(n for clave, n in resumen.items() if clave != "ya estaban")
    detalle = ", ".join(f"{resumen[clave]} {texto}" for clave, texto in etiquetas.items() if resumen[clave])
    return f"Periodo {periodo}: {nuevas} distribuciones nuevas y {len(lineas)} líneas" + (f" ({detalle})" if detalle else "")


@transaction.atomic
def precargar_de_nuevo(distribucion):
    """Borra una distribucion en borrador (con lo digitado) y la vuelve a precargar."""
    if estado_al_dia(distribucion) != DistribucionBPIN.Estado.BORRADOR:
        raise ValueError(f"{distribucion}: solo se vuelve a precargar una distribución en borrador.")
    corte, bpin = distribucion.corte, distribucion.bpin
    distribucion.delete()
    return precargar(corte, bpines={bpin})


def cuadre(distribucion):
    """Por fila: su valor en SIIFWEB, lo distribuido y la diferencia en C, O y P."""
    sumas = defaultdict(lambda: [0, 0, 0])
    for linea in distribucion.lineas.all():
        s = sumas[linea.fila_id]
        s[0] += linea.compromisos
        s[1] += linea.obligaciones
        s[2] += linea.pagos
    resultado = []
    for fila in distribucion.filas().order_by("rubro", "recurso", "centro_costo"):
        c, o, p = sumas.get(fila.pk, [0, 0, 0])
        resultado.append({"fila": fila, "siifweb": (fila.rp, fila.obligacion, fila.pago), "distribuido": (c, o, p),
                          "diferencia": (fila.rp - c, fila.obligacion - o, fila.pago - p),
                          "cuadra": (fila.rp, fila.obligacion, fila.pago) == (c, o, p)})
    return resultado


# ---------------------------------------------------------------------------
# Edicion de la distribucion (la pantalla por BPIN, fase 4)
# ---------------------------------------------------------------------------

CAMPOS_VALOR = ("compromisos", "obligaciones", "pagos")
VALOR_MAXIMO = Decimal(10) ** 18      # las columnas tienen 18 enteros y 2 decimales
CUALITATIVOS = ("cpc", "detalle_sectorial", "tercero", "politica_publica")


def _modelo_cualitativo(campo):
    from .models import TerceroCUIPO
    return {"cpc": CPC, "detalle_sectorial": DetalleSectorial, "tercero": TerceroCUIPO,
            "politica_publica": PoliticaPublica}[campo]


def estado_al_dia(distribucion):
    """El estado que tiene en la base, con la distribucion bloqueada hasta el final de la transaccion: dos
    cambios a la vez (dos celdas seguidas, o editar mientras otro valida) van uno despues del otro."""
    return (DistribucionBPIN.objects.select_for_update().filter(pk=distribucion.pk)
            .order_by("pk").values_list("estado", flat=True).first())      # con el orden del modelo se bloquea el corte


def editable(distribucion):
    """Lo primero de cada edicion, dentro de su transaccion."""
    if estado_al_dia(distribucion) != DistribucionBPIN.Estado.BORRADOR:
        raise ValueError("La distribución no está en borrador: no se edita.")


def repartir(total, pesos, decimales=2):
    """Reparte `total` en proporcion a `pesos`, redondeado a `decimales`, sin perder un centavo.

    Metodo del mayor residuo: cada parte toma su piso y las unidades que sobran van a las de
    mayor residuo. La suma da exactamente el total.
    """
    unidad = Decimal(1).scaleb(-decimales)
    suma = sum(pesos)
    if not suma:
        raise ValueError("No hay con qué repartir: los pesos suman cero.")
    exactos = [Decimal(total) * Decimal(p) / Decimal(suma) for p in pesos]
    partes = [e.quantize(unidad, rounding=ROUND_DOWN) for e in exactos]
    sobran = int(((Decimal(total) - sum(partes)) / unidad).to_integral_value())
    for i in sorted(range(len(pesos)), key=lambda i: exactos[i] - partes[i], reverse=True)[:sobran]:
        partes[i] += unidad
    return partes


def origen_digitado(distribucion):
    if distribucion.regla == DistribucionBPIN.Regla.PIIP:
        return LineaCUIPO.OrigenValores.PIIP
    return LineaCUIPO.OrigenValores.MANUAL


def _fila_de(distribucion, fila_id):
    fila = distribucion.filas().filter(pk=fila_id).first()
    if fila is None:
        raise ValueError("La fila no es de este BPIN en este corte.")
    return fila


def _producto_de(distribucion, producto_id):
    producto = distribucion.productos.filter(pk=producto_id).first()
    if producto is None:
        raise ValueError("El producto no es de este BPIN.")
    return producto


def _vigencia(vigencia_id):
    vigencia = VigenciaGasto.objects.filter(pk=vigencia_id, activo=True).first()
    if vigencia is None:
        raise ValueError("Vigencia del gasto inválida.")
    return vigencia


@transaction.atomic
def asociar(distribucion, fila_id, producto_id, activo):
    """Asocia o desasocia una fila con un producto. Desasociar borra sus lineas."""
    editable(distribucion)
    fila, producto = _fila_de(distribucion, fila_id), _producto_de(distribucion, producto_id)
    if activo:
        AsociacionFuenteProducto.objects.get_or_create(distribucion=distribucion, fila=fila, producto=producto)
    else:
        distribucion.asociaciones.filter(fila=fila, producto=producto).delete()
        distribucion.lineas.filter(fila=fila, producto=producto).delete()
    return fila


@transaction.atomic
def guardar_valor(distribucion, fila_id, producto_id, vigencia_id, campo, valor):
    """Escribe C, O o P de la linea (fila, producto, vigencia); la crea si no existe."""
    from siifweb.cargas import decimal
    editable(distribucion)
    if campo not in CAMPOS_VALOR:
        raise ValueError(f"Campo desconocido: {campo}")
    fila, producto, vigencia = _fila_de(distribucion, fila_id), _producto_de(distribucion, producto_id), _vigencia(vigencia_id)
    cantidad = decimal(valor)
    if not cantidad.is_finite() or abs(cantidad) >= VALOR_MAXIMO - Decimal("0.005"):      # al redondear se pasaria
        raise ValueError(f"Valor fuera de rango: {valor}")
    cantidad = cantidad.quantize(Decimal("0.01"))
    if cantidad < 0:
        raise ValueError("El valor no puede ser negativo.")
    AsociacionFuenteProducto.objects.get_or_create(distribucion=distribucion, fila=fila, producto=producto)
    linea = distribucion.lineas.filter(fila=fila, producto=producto, vigencia_gasto=vigencia).first()
    if linea is None:
        linea = Cualitativos(distribucion.corte).linea(distribucion, fila, producto, vigencia)
    setattr(linea, campo, cantidad)
    linea.origen_valores = origen_digitado(distribucion)
    linea.save()
    return fila


@transaction.atomic
def agregar_vigencia(distribucion, fila_id, producto_id, vigencia_id):
    """Una linea mas de la fila y el producto, en otra vigencia del gasto, en ceros."""
    editable(distribucion)
    fila, producto, vigencia = _fila_de(distribucion, fila_id), _producto_de(distribucion, producto_id), _vigencia(vigencia_id)
    if distribucion.lineas.filter(fila=fila, producto=producto, vigencia_gasto=vigencia).exists():
        raise ValueError(f"Ya hay una línea de ese producto con la vigencia {vigencia.codigo}.")
    AsociacionFuenteProducto.objects.get_or_create(distribucion=distribucion, fila=fila, producto=producto)
    Cualitativos(distribucion.corte).linea(distribucion, fila, producto, vigencia,
                                           origen_valores=origen_digitado(distribucion)).save()
    return fila


@transaction.atomic
def cambiar_vigencia(distribucion, linea_id, codigo):
    """Pasa la linea a otra vigencia del gasto (por su codigo)."""
    editable(distribucion)
    linea = distribucion.lineas.select_related("fila").filter(pk=linea_id).first()
    if linea is None:
        raise ValueError("La línea no es de esta distribución.")
    vigencia = VigenciaGasto.objects.filter(codigo=(codigo or "").strip()).first()
    if vigencia is None:
        raise ValueError(f"{codigo}: no está en la lista de vigencias del gasto.")
    if not vigencia.activo:
        raise ValueError(f"{codigo}: está inactiva en la lista CHIP.")
    if distribucion.lineas.filter(fila=linea.fila, producto=linea.producto_id, vigencia_gasto=vigencia).exclude(
            pk=linea.pk).exists():
        raise ValueError(f"Ya hay una línea de ese producto con la vigencia {vigencia.codigo}.")
    linea.vigencia_gasto = vigencia
    linea.save()
    return linea.fila


@transaction.atomic
def quitar_linea(distribucion, linea_id):
    editable(distribucion)
    linea = distribucion.lineas.select_related("fila").filter(pk=linea_id).first()
    if linea is None:
        raise ValueError("La línea no es de esta distribución.")
    fila = linea.fila
    linea.delete()
    return fila


@transaction.atomic
def cambiar_cualitativo(distribucion, linea_id, campo, codigo):
    """Pone el CPC, detalle sectorial, tercero o politica publica por su codigo (origen manual)."""
    editable(distribucion)
    if campo not in CUALITATIVOS:
        raise ValueError(f"Campo desconocido: {campo}")
    linea = distribucion.lineas.select_related("fila").filter(pk=linea_id).first()
    if linea is None:
        raise ValueError("La línea no es de esta distribución.")
    codigo = (codigo or "").strip()
    valor = None
    if codigo:
        valor = _modelo_cualitativo(campo).objects.filter(codigo=codigo).first()
        if valor is None:
            raise ValueError(f"{codigo}: no está en la lista CHIP.")
        if not valor.activo:
            raise ValueError(f"{codigo}: está inactivo en la lista CHIP.")
    setattr(linea, campo, valor)
    setattr(linea, f"origen_{campo}", LineaCUIPO.Origen.MANUAL if valor else "")
    linea.save()
    return linea.fila


@transaction.atomic
def actualizar_tercero(distribucion, derivador=None):
    """Pone en las lineas el tercero de las reglas actuales, menos en las que alguien lo eligio a mano. Devuelve
    cuantas cambiaron."""
    editable(distribucion)
    derivador = derivador or Derivador(distribucion.corte.vigencia)
    cambiadas = 0
    for linea in distribucion.lineas.exclude(origen_tercero=LineaCUIPO.Origen.MANUAL).select_related("fila"):
        tercero = derivador.derivar(linea.fila).tercero
        if tercero and tercero.pk != linea.tercero_id:
            linea.tercero, linea.origen_tercero = tercero, LineaCUIPO.Origen.REGLA
            linea.save(update_fields=["tercero", "origen_tercero", "fecha_actualizacion"])
            cambiadas += 1
    return cambiadas


def antecedente(distribucion):
    """La distribucion por producto del mismo BPIN en el ultimo periodo enviado de la vigencia:
    (distribucion anterior, [(codigo, descripcion, compromisos, participacion %)])."""
    anterior = (DistribucionBPIN.objects.filter(bpin=distribucion.bpin, estado=DistribucionBPIN.Estado.ENVIADO,
                                                corte__vigencia=distribucion.corte.vigencia,
                                                corte__fecha_fin__lt=distribucion.corte.fecha_fin)
                .select_related("corte").order_by("-corte__fecha_fin", "-corte__fecha_descarga", "-corte_id").first())
    if anterior is None:
        return None, []
    por_producto, nombres = defaultdict(Decimal), {}
    for linea in anterior.lineas.select_related("producto"):
        por_producto[linea.producto.codigo] += linea.compromisos
        nombres[linea.producto.codigo] = linea.producto.descripcion
    total = sum(por_producto.values())
    return anterior, [(codigo, nombres[codigo], valor, (valor / total * 100) if total else Decimal(0))
                      for codigo, valor in sorted(por_producto.items())]


def matriz(distribucion, solo_fila=None, con_derivacion=True):
    """Lo que pinta la pantalla: por fila, sus lineas (y una vacia por cada producto asociado
    sin lineas), lo de SIIFWEB, lo distribuido y la diferencia."""
    lineas = defaultdict(list)
    consulta = distribucion.lineas.select_related("producto", "vigencia_gasto", "cpc", "detalle_sectorial",
                                                  "tercero", "politica_publica")
    for linea in consulta.order_by("producto__codigo", "vigencia_gasto__codigo"):
        lineas[linea.fila_id].append(linea)
    asociados = defaultdict(set)
    for fila_id, producto_id in distribucion.asociaciones.values_list("fila_id", "producto_id"):
        asociados[fila_id].add(producto_id)
    productos = list(distribucion.productos.order_by("codigo"))
    filas = distribucion.filas().order_by("rubro", "recurso", "centro_costo")
    if solo_fila is not None:
        filas = filas.filter(pk=solo_fila.pk)
    derivador = Derivador(distribucion.corte.vigencia) if con_derivacion else None
    resultado = []
    for fila in filas:
        propias = lineas.get(fila.pk, [])
        con_linea = {linea.producto_id for linea in propias}
        distribuido = tuple(sum((getattr(linea, c) for linea in propias), Decimal(0)) for c in CAMPOS_VALOR)
        siifweb = (fila.rp, fila.obligacion, fila.pago)
        diferencia = tuple(s - d for s, d in zip(siifweb, distribuido))
        resultado.append({
            "fila": fila, "lineas": propias,
            "vacias": [p for p in productos if p.pk in asociados[fila.pk] and p.pk not in con_linea],
            "asociados": [(p, p.pk in asociados[fila.pk]) for p in productos],
            "siifweb": siifweb, "distribuido": distribuido, "diferencia": diferencia,
            "cuadra": not any(diferencia), "derivacion": derivador.derivar(fila) if derivador else None})
    return resultado


def totales(distribucion):
    """Para el encabezado: SIIFWEB, distribuido y filas que cuadran."""
    filas = matriz(distribucion, con_derivacion=False)
    suma = lambda clave, i: sum((f[clave][i] for f in filas), Decimal(0))
    return {"siifweb": tuple(suma("siifweb", i) for i in range(3)),
            "distribuido": tuple(suma("distribuido", i) for i in range(3)),
            "diferencia": tuple(suma("diferencia", i) for i in range(3)),
            "filas": len(filas), "cuadran": sum(f["cuadra"] for f in filas)}
