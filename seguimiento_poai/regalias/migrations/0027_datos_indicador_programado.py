"""Indicador programado (4/12/2026): pasa la programacion fisica que ya habia.

Decision del usuario: cada indicador ya programado queda como que acumula, con la meta total igual a la
suma de sus vigencias, asi que todo cuadra. A los de una sola vigencia no les cambia nada; los de varias
vigencias (18 en produccion el 4/12/2026, 6 con el mismo valor en todas) los revisa el equipo.

Tambien da al rol Regalias los permisos del modelo nuevo, como la 0011 los de la programacion."""
from collections import defaultdict
from decimal import Decimal

from django.db import migrations

ROL = "Regalías"
PERMISOS = [f"{accion}_programacionindicadorregalias" for accion in ("add", "change", "view", "delete")]


def pasar(apps, schema_editor):
    db = schema_editor.connection.alias
    Fisica = apps.get_model("regalias", "ProgramacionFisicaRegalias")
    Indicador = apps.get_model("regalias", "ProgramacionIndicadorRegalias")
    filas = defaultdict(list)
    for f in Fisica.objects.using(db).filter(indicador_programado__isnull=True).order_by("pk"):
        filas[(f.proyecto_id, f.indicador_id)].append(f)
    for (proyecto, indicador), lista in filas.items():
        programado = Indicador.objects.using(db).create(
            proyecto_id=proyecto, indicador_id=indicador, acumula=True,
            meta_total=sum((f.valor for f in lista), Decimal(0)))
        Fisica.objects.using(db).filter(pk__in=[f.pk for f in lista]).update(indicador_programado=programado)


def devolver(apps, schema_editor):
    db = schema_editor.connection.alias
    Fisica = apps.get_model("regalias", "ProgramacionFisicaRegalias")
    for f in Fisica.objects.using(db).select_related("indicador_programado"):
        Fisica.objects.using(db).filter(pk=f.pk).update(
            proyecto_id=f.indicador_programado.proyecto_id, indicador_id=f.indicador_programado.indicador_id,
            indicador_programado=None)
    apps.get_model("regalias", "ProgramacionIndicadorRegalias").objects.using(db).all().delete()


def dar_permisos(apps, schema_editor):
    from django.apps import apps as registro
    from django.contrib.auth.management import create_permissions

    db = schema_editor.connection.alias
    create_permissions(registro.get_app_config("regalias"), using=db, verbosity=0)
    grupo = apps.get_model("auth", "Group").objects.using(db).filter(name=ROL).first()
    if grupo:
        grupo.permissions.add(*apps.get_model("auth", "Permission").objects.using(db).filter(
            content_type__app_label="regalias", codename__in=PERMISOS))


def quitar_permisos(apps, schema_editor):
    db = schema_editor.connection.alias
    grupo = apps.get_model("auth", "Group").objects.using(db).filter(name=ROL).first()
    if grupo:
        grupo.permissions.remove(*apps.get_model("auth", "Permission").objects.using(db).filter(
            content_type__app_label="regalias", codename__in=PERMISOS))


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0026_indicador_programado"),
    ]

    operations = [
        migrations.RunPython(pasar, devolver),
        migrations.RunPython(dar_permisos, quitar_permisos),
    ]
