"""Plazos de modificacion (1/12/2026), datos: el del seguimiento fisico, 5 dias como las observaciones.
El rol Regalias ve los plazos; no los cambia.
"""
from django.db import migrations

ROL = "Regalías"
PERMISOS = ["view_plazomodificacion"]


def agregar(apps, schema_editor):
    from django.apps import apps as registro
    from django.contrib.auth.management import create_permissions

    db = schema_editor.connection.alias
    apps.get_model("regalias", "PlazoModificacion").objects.using(db).get_or_create(
        reporte="seguimiento_fisico", defaults={"dias": 5})
    create_permissions(registro.get_app_config("regalias"), using=db, verbosity=0)
    Permission = apps.get_model("auth", "Permission")
    permisos = list(Permission.objects.using(db).filter(content_type__app_label="regalias", codename__in=PERMISOS))
    faltantes = sorted(set(PERMISOS) - {p.codename for p in permisos})
    if faltantes:
        raise RuntimeError(f"El rol {ROL} pide permisos que no existen en regalias: " + ", ".join(faltantes))
    apps.get_model("auth", "Group").objects.using(db).get(name=ROL).permissions.add(*permisos)


def quitar(apps, schema_editor):
    db = schema_editor.connection.alias
    grupo = apps.get_model("auth", "Group").objects.using(db).filter(name=ROL).first()
    if grupo:
        grupo.permissions.remove(*apps.get_model("auth", "Permission").objects.using(db).filter(
            content_type__app_label="regalias", codename__in=PERMISOS))
    apps.get_model("regalias", "PlazoModificacion").objects.using(db).filter(reporte="seguimiento_fisico").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0021_plazo_modificacion"),
    ]

    operations = [
        migrations.RunPython(agregar, quitar),
    ]
