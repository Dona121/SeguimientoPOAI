"""Fuente unica (29/11/2026), paso 2: las fuentes de regalias pasan a siifweb.Fuente.

- Cada FuenteSGR queda como una fuente de tipo "regalias", sin codigo, con su mismo nombre y su
  clasificacion (SGR, Nacion, Otros u Otras no SUIFP), y la programacion financiera de regalias
  apunta a ella. "Nación" se deja como esta (decision del usuario).
- El rol Regalias solo ve las fuentes y sus clasificaciones: el listado es de todos. Deja los
  permisos de FuenteSGR, que se borra en la 0016.
"""
from django.db import migrations

ROL = "Regalías"
PERMISOS = ["view_fuente", "view_clasificacionfuentesiifweb"]
RETIRADOS = [f"{accion}_fuentesgr" for accion in ("add", "change", "view")]


def pasar(apps, schema_editor):
    from django.apps import apps as registro
    from django.contrib.auth.management import create_permissions

    db = schema_editor.connection.alias
    FuenteSGR = apps.get_model("regalias", "FuenteSGR")
    Fuente = apps.get_model("siifweb", "Fuente")
    Programacion = apps.get_model("regalias", "ProgramacionFinancieraRegalias")
    nueva = {}
    for vieja in FuenteSGR.objects.using(db).all():
        fuente, _ = Fuente.objects.using(db).get_or_create(
            nombre=vieja.nombre, codigo=None,
            defaults={"tipo": "regalias", "clasificacion_regalias": vieja.clasificacion})
        nueva[vieja.pk] = fuente.pk
    for fila in Programacion.objects.using(db).all():
        fila.fuente_nueva_id = nueva[fila.fuente_id]
        fila.save(update_fields=["fuente_nueva"])

    create_permissions(registro.get_app_config("siifweb"), using=db, verbosity=0)
    Permission = apps.get_model("auth", "Permission")
    permisos = list(Permission.objects.using(db).filter(content_type__app_label="siifweb", codename__in=PERMISOS))
    faltantes = sorted(set(PERMISOS) - {p.codename for p in permisos})
    if faltantes:
        raise RuntimeError(f"El rol {ROL} pide permisos que no existen en siifweb: " + ", ".join(faltantes))
    grupo = apps.get_model("auth", "Group").objects.using(db).get(name=ROL)
    grupo.permissions.add(*permisos)
    grupo.permissions.remove(*Permission.objects.using(db).filter(content_type__app_label="regalias",
                                                                  codename__in=RETIRADOS))


def devolver(apps, schema_editor):
    """Al revertir: cada fuente de regalias vuelve a FuenteSGR y la programacion a ella."""
    db = schema_editor.connection.alias
    FuenteSGR = apps.get_model("regalias", "FuenteSGR")
    Fuente = apps.get_model("siifweb", "Fuente")
    vieja = {}
    for fuente in Fuente.objects.using(db).filter(tipo="regalias"):
        vieja[fuente.pk] = FuenteSGR.objects.using(db).get_or_create(
            nombre=fuente.nombre, defaults={"clasificacion": fuente.clasificacion_regalias})[0].pk
    for fila in apps.get_model("regalias", "ProgramacionFinancieraRegalias").objects.using(db).all():
        if fila.fuente_nueva_id in vieja:
            fila.fuente_id = vieja[fila.fuente_nueva_id]
            fila.save(update_fields=["fuente"])
    grupo = apps.get_model("auth", "Group").objects.using(db).filter(name=ROL).first()
    if grupo:
        Permission = apps.get_model("auth", "Permission")
        grupo.permissions.remove(*Permission.objects.using(db).filter(content_type__app_label="siifweb",
                                                                      codename__in=PERMISOS))
        grupo.permissions.add(*Permission.objects.using(db).filter(content_type__app_label="regalias",
                                                                   codename__in=RETIRADOS))


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0014_fuente_unica_columna_nueva"),
    ]

    operations = [
        migrations.RunPython(pasar, devolver),
    ]
