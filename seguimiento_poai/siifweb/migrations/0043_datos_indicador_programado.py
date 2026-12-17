"""Indicador programado de SIIFWEB (17/12/2026): pasa la programacion fisica que ya habia, como lo hizo regalias
(0027 y 0034): cada indicador queda como que acumula, con la meta total igual a la suma de sus vigencias, y de la
formulacion del proyecto. Asi todo cuadra; lo que no acumule lo corrige el equipo en la pestana Fisica.

Quien ya podia guardar la programacion fisica recibe los permisos del indicador programado, porque ahora se guardan
juntos: sin ellos dejaria de poder editarla."""
from collections import defaultdict
from decimal import Decimal

from django.db import migrations

ACCIONES = ("add", "change", "view", "delete")


def pasar(apps, schema_editor):
    db = schema_editor.connection.alias
    Fisica = apps.get_model("siifweb", "ProgramacionFisica")
    Indicador = apps.get_model("siifweb", "ProgramacionIndicador")
    filas = defaultdict(list)
    for f in Fisica.objects.using(db).filter(indicador_programado__isnull=True).order_by("pk"):
        filas[(f.proyecto_id, f.indicador_id)].append(f)
    for (proyecto, indicador), lista in filas.items():
        total = sum((f.valor for f in lista), Decimal(0))
        if total <= 0:
            raise RuntimeError(f"El proyecto {proyecto} tiene el indicador {indicador} programado en cero en todas "
                               f"sus vigencias: no hay meta total que ponerle. Corríjalo antes de migrar.")
        programado = Indicador.objects.using(db).create(proyecto_id=proyecto, indicador_id=indicador, acumula=True,
                                                        formulado=True, meta_total=total)
        Fisica.objects.using(db).filter(pk__in=[f.pk for f in lista]).update(indicador_programado=programado)


def devolver(apps, schema_editor):
    db = schema_editor.connection.alias
    Fisica = apps.get_model("siifweb", "ProgramacionFisica")
    for f in Fisica.objects.using(db).select_related("indicador_programado"):
        Fisica.objects.using(db).filter(pk=f.pk).update(
            proyecto_id=f.indicador_programado.proyecto_id, indicador_id=f.indicador_programado.indicador_id,
            indicador_programado=None)
    apps.get_model("siifweb", "MetaPDDIndicador").objects.using(db).all().delete()
    apps.get_model("siifweb", "ProgramacionIndicador").objects.using(db).all().delete()


def dar_permisos(apps, schema_editor):
    from django.apps import apps as registro
    from django.contrib.auth.management import create_permissions

    db = schema_editor.connection.alias
    create_permissions(registro.get_app_config("siifweb"), using=db, verbosity=0)
    Permission = apps.get_model("auth", "Permission").objects.using(db).filter(content_type__app_label="siifweb")
    for accion in ACCIONES:
        antes = Permission.filter(codename=f"{accion}_programacionfisica").first()
        nuevo = Permission.get(codename=f"{accion}_programacionindicador")
        if antes:
            for grupo in antes.group_set.all():
                grupo.permissions.add(nuevo)
            for usuario in antes.user_set.all():
                usuario.user_permissions.add(nuevo)


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0042_indicador_programado"),
    ]

    operations = [
        migrations.RunPython(pasar, devolver),
        migrations.RunPython(dar_permisos, migrations.RunPython.noop),
    ]
