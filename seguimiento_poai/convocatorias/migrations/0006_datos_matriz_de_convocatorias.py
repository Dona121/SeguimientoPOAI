"""Carga de la Matriz de Convocatorias SDP (30/11/2026): las convocatorias con MIGRA = SI y sus proyectos.

Los datos estan en datos/matriz_convocatorias_sdp.json, que genera
modelos-metas/generar_homologacion_convocatorias.py (con el Excel de la homologacion); no se editan a
mano. Reglas en docs/PLAN_MIGRACION_CONVOCATORIAS.md.

- Los catalogos (segmentos, quienes pueden participar, publicos, paises, aliados, responsables y
  tipos de beneficiario) se buscan por nombre, sin mayusculas ni tildes: el que ya este se usa tal
  como esta y los que falten se crean. Los convocantes que se crean llevan la clasificacion
  "Convocante".
- Dependencias, municipios y metas del plan se buscan por nombre o codigo, y los sectores MGA por
  codigo. Si falta alguno no se carga nada: se detiene con la lista de los que faltan.
- La convocatoria se busca por nombre y el proyecto por nombre dentro de su convocatoria: la que ya
  este no se toca. Lo que no tiene campo va a un comentario sin autor ("Importado de la matriz").
- A la convocatoria que el usuario digito (ID 136 de la matriz) se le pone su convocante si no
  tiene.
- En una base sin reportes de SIIFWEB (la de las pruebas o una instalacion nueva) no se carga.
Al revertir se borran los proyectos y las convocatorias que trajo (los del comentario importado); los
catalogos se quedan.
"""
import json
import unicodedata
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import migrations

ARCHIVO = Path(__file__).resolve().parent / "datos" / "matriz_convocatorias_sdp.json"
ZONA = ZoneInfo("America/Bogota")
CONVOCANTE = "Convocante"
MARCA = "Fila de la matriz: ID "        # asi empieza el comentario importado de cada convocatoria


def _normal(texto):
    return " ".join("".join(c for c in unicodedata.normalize("NFD", str(texto).casefold())
                            if unicodedata.category(c) != "Mn").split())


def _fecha(texto, cierre=False):
    """La matriz trae dias: la apertura a las 00:00 y el cierre a las 23:59, hora de Colombia."""
    if not texto:
        return None
    return datetime.combine(date.fromisoformat(texto), time(23, 59) if cierre else time(0, 0), tzinfo=ZONA)


class Catalogo:
    """Un catalogo por nombre: busca sin mayusculas ni tildes y crea lo que falte."""

    def __init__(self, modelo, **al_crear):
        self.modelo, self.al_crear = modelo, al_crear
        self.objetos = {_normal(o.nombre): o for o in modelo.objects.all()}

    def __call__(self, nombre):
        clave = _normal(nombre)
        if clave not in self.objetos:
            self.objetos[clave] = self.modelo.objects.create(nombre=nombre, **self.al_crear)
        return self.objetos[clave]


def _referencias(apps, datos):
    """Lo que debe existir: {tipo: {clave: objeto}}. Si falta algo, se detiene sin cargar nada."""
    convocatorias, proyectos = datos["convocatorias"], datos["proyectos"]
    pedidos = {
        "dependencias": ("DependenciaResponsable", "nombre",
                         {d for c in convocatorias for d in c["dependencias"]}
                         | {p["dependencia"] for p in proyectos if p["dependencia"]}),
        "sectores": ("SectorMGA", "codigo", {s for c in convocatorias for s in c["sectores"]}),
        "municipios": ("Municipio", "nombre", {m for p in proyectos for m in p["municipios"]}),
        "metas": ("MetaIndicador", "codigo", {p["meta"] for p in proyectos if p["meta"]}),
    }
    encontrados, faltan = {}, []
    for tipo, (modelo, campo, claves) in pedidos.items():
        objetos = {getattr(o, campo): o for o in apps.get_model("siifweb", modelo).objects.filter(**{f"{campo}__in": claves})}
        encontrados[tipo] = objetos
        faltan += [f"{tipo}: {clave}" for clave in sorted(claves - set(objetos))]
    if faltan:
        raise LookupError("La matriz de convocatorias pide registros que no estan en la base:\n  " + "\n  ".join(faltan))
    return encontrados


def importar(apps, datos):
    """Carga las convocatorias y proyectos de `datos` (el JSON). Devuelve cuantos creo de cada uno."""
    m = {nombre: apps.get_model("convocatorias", nombre) for nombre in (
        "Convocatoria", "ProyectoConvocatoria", "Segmento", "Participante", "Publico", "Pais", "ClasificacionAliado",
        "Aliado", "Responsable", "TipoBeneficiario", "BeneficiarioProyecto", "MetaProyectoConvocatoria",
        "ComentarioConvocatoria", "ComentarioProyectoConvocatoria")}
    ref = _referencias(apps, datos)
    clasificacion = Catalogo(m["ClasificacionAliado"])(CONVOCANTE)
    segmento, participante, publico, pais = (Catalogo(m[n]) for n in ("Segmento", "Participante", "Publico", "Pais"))
    aliado = Catalogo(m["Aliado"])
    convocante = Catalogo(m["Aliado"], clasificacion=clasificacion)
    convocante.objetos = aliado.objetos            # los mismos aliados: solo cambia la clasificacion al crear
    responsable, tipo = Catalogo(m["Responsable"]), Catalogo(m["TipoBeneficiario"])

    existentes = {_normal(c.nombre): c for c in m["Convocatoria"].objects.all()}
    por_id, creadas = {}, 0
    for c in datos["convocatorias"]:
        conv = existentes.get(_normal(c["nombre"]))
        if conv is None:
            conv = m["Convocatoria"].objects.create(
                nombre=c["nombre"], objetivo=c["objetivo"], fecha_apertura=_fecha(c["apertura"]),
                fecha_cierre=_fecha(c["cierre"], cierre=True), estado_monto=c["estado_monto"],
                monto=Decimal(c["monto"]) if c["monto"] else None, moneda=c["moneda"],
                observaciones_monto=c["observaciones_monto"], que_ofrece=c["que_ofrece"],
                enlace_convocatoria=c["enlace_convocatoria"], enlace_del_actor=c["enlace_del_actor"])
            conv.convocantes.set([convocante(n) for n in c["convocantes"]])
            conv.paises.set([pais(c["pais"])] if c["pais"] else [])
            conv.segmentos.set([segmento(c["segmento"])])
            conv.sectores.set([ref["sectores"][s] for s in c["sectores"]])
            conv.dependencias.set([ref["dependencias"][d] for d in c["dependencias"]])
            conv.quienes_pueden_participar.set([participante(n) for n in c["participantes"]])
            conv.publico_priorizado.set([publico(n) for n in c["publicos"]])
            m["ComentarioConvocatoria"].objects.create(convocatoria=conv, texto=c["comentario"])
            existentes[_normal(c["nombre"])] = conv
            creadas += 1
        por_id[c["id"]] = conv

    creados = 0
    for p in datos["proyectos"]:
        conv = por_id[p["convocatoria"]]
        if any(_normal(x.nombre) == _normal(p["nombre"]) for x in m["ProyectoConvocatoria"].objects.filter(convocatoria=conv)):
            continue
        proyecto = m["ProyectoConvocatoria"].objects.create(
            convocatoria=conv, nombre=p["nombre"],
            dependencia=ref["dependencias"][p["dependencia"]] if p["dependencia"] else None,
            responsable=responsable(p["responsable"]) if p["responsable"] else None,
            fecha_postulacion=_fecha(p["postulacion"]))
        proyecto.municipios.set([ref["municipios"][n] for n in p["municipios"]])
        proyecto.aliados.set([aliado(n) for n in p["aliados"]])
        for nombre, numero in p["beneficiarios"]:
            m["BeneficiarioProyecto"].objects.create(proyecto=proyecto, tipo=tipo(nombre), numero=numero)
        if p["meta"]:
            m["MetaProyectoConvocatoria"].objects.create(proyecto=proyecto, vigencia=p["vigencia"],
                                                         meta=ref["metas"][p["meta"]], valor=Decimal(p["valor_meta"]))
        if p["comentario"]:
            m["ComentarioProyectoConvocatoria"].objects.create(proyecto=proyecto, texto=p["comentario"])
        creados += 1

    for d in datos.get("convocantes_de_digitadas", []):
        conv = existentes.get(_normal(d["nombre"]))
        if conv is not None and not conv.convocantes.exists():
            conv.convocantes.set([convocante(n) for n in d["convocantes"]])
    return creadas, creados


def cargar(apps, schema_editor):
    if not apps.get_model("siifweb", "Cdp").objects.exists():
        return                                     # base sin reportes: pruebas o instalacion nueva
    importar(apps, json.loads(ARCHIVO.read_text(encoding="utf-8")))


def deshacer(apps, datos):
    """Borra lo que trajo la carga: los proyectos de la matriz y las convocatorias con su comentario
    importado. Si alguien les agrego otro proyecto, la convocatoria no se borra (PROTECT) y se detiene."""
    Convocatoria = apps.get_model("convocatorias", "Convocatoria")
    importadas = Convocatoria.objects.filter(pk__in=Convocatoria.objects.filter(
        comentarios__usuario__isnull=True, comentarios__texto__startswith=MARCA).values("pk"))
    nombres = {(_normal(c["nombre"]), _normal(p["nombre"])) for c in datos["convocatorias"] for p in datos["proyectos"]
               if p["convocatoria"] == c["id"]}
    proyectos = apps.get_model("convocatorias", "ProyectoConvocatoria").objects.filter(convocatoria__in=importadas)
    proyectos.filter(pk__in=[x.pk for x in proyectos.select_related("convocatoria")
                             if (_normal(x.convocatoria.nombre), _normal(x.nombre)) in nombres]).delete()
    importadas.delete()


def quitar(apps, schema_editor):
    deshacer(apps, json.loads(ARCHIVO.read_text(encoding="utf-8")))


class Migration(migrations.Migration):

    dependencies = [
        ("convocatorias", "0005_convocantes"),
        ("siifweb", "0036_programacion_sin_meta"),
    ]

    operations = [
        migrations.RunPython(cargar, quitar),
    ]
