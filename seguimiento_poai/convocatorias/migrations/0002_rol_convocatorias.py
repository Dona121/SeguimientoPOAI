"""El rol "Convocatorias": quien registra las convocatorias y los proyectos que se presentan.

- **Convocatorias y proyectos:** agrega, cambia y ve; no borra (se corrigen). Lo del proyecto en
  sus pestanas (beneficiarios, indicadores MGA, fuentes y comentarios) tambien lo borra: es como se
  quita una fila.
- **Catalogos del modulo** (paises, participantes, publicos, segmentos, aliados y su
  clasificacion, responsables y tipos de beneficiario): agrega, cambia y ve.
- **De SIIFWEB**, solo ver lo que piden los campos: el autocompletado exige permiso de vista sobre
  el modelo relacionado (dependencias responsables, sectores MGA, municipios, metas del plan y
  fuentes). Nada mas de SIIFWEB, CUIPO ni regalias.

Ve todo el modulo: la app original filtraba por las dependencias del usuario (decision del
usuario, 30/11/2026).
"""
from django.db import migrations

ROL = "Convocatorias"

PRINCIPALES = ("convocatoria", "proyectoconvocatoria")
DEL_PROYECTO = ("beneficiarioproyecto", "metaproyectoconvocatoria", "fuenteproyectoconvocatoria",
                "comentarioproyectoconvocatoria")
CATALOGOS = ("pais", "participante", "publico", "segmento", "clasificacionaliado", "aliado", "responsable",
             "tipobeneficiario")

PERMISOS = {
    "convocatorias": (
        [f"{accion}_{modelo}" for modelo in PRINCIPALES + CATALOGOS for accion in ("add", "change", "view")]
        + [f"{accion}_{modelo}" for modelo in DEL_PROYECTO for accion in ("add", "change", "view", "delete")]
    ),
    "siifweb": ["view_dependenciaresponsable", "view_sectormga", "view_municipio", "view_metaindicador", "view_fuente"],
}


def _asegurar_permisos(schema_editor):
    """Los permisos nacen en post_migrate; en una base nueva todavia no existen. Es idempotente."""
    from django.apps import apps as registro
    from django.contrib.auth.management import create_permissions

    for etiqueta in PERMISOS:
        create_permissions(registro.get_app_config(etiqueta), using=schema_editor.connection.alias, verbosity=0)


def crear_rol(apps, schema_editor):
    _asegurar_permisos(schema_editor)
    db = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    permisos = []
    for etiqueta, codigos in PERMISOS.items():
        encontrados = list(Permission.objects.using(db).filter(content_type__app_label=etiqueta, codename__in=codigos))
        faltantes = sorted(set(codigos) - {p.codename for p in encontrados})
        if faltantes:
            raise RuntimeError(f"El rol {ROL} pide permisos que no existen en {etiqueta}: " + ", ".join(faltantes))
        permisos += encontrados
    grupo, _ = Group.objects.using(db).get_or_create(name=ROL)
    grupo.permissions.set(permisos)


def borrar_rol(apps, schema_editor):
    apps.get_model("auth", "Group").objects.using(schema_editor.connection.alias).filter(name=ROL).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("convocatorias", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(crear_rol, borrar_rol),
    ]
