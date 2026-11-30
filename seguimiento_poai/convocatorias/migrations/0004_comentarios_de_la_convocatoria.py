"""Comentarios de la convocatoria (30/11/2026), con la misma pantalla que los del proyecto.

El rol "Convocatorias" los agrega, cambia, ve y borra, como los del proyecto (solo su autor y durante 5
dias, lo controla la pantalla). Los de la Matriz de Convocatorias SDP entran sin autor.
"""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

ROL = "Convocatorias"
CODIGOS = [f"{accion}_comentarioconvocatoria" for accion in ("add", "change", "view", "delete")]


def dar_permisos(apps, schema_editor):
    """Los permisos nacen en post_migrate; en una base nueva todavia no existen. Es idempotente."""
    from django.apps import apps as registro
    from django.contrib.auth.management import create_permissions

    db = schema_editor.connection.alias
    create_permissions(registro.get_app_config("convocatorias"), using=db, verbosity=0)
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    permisos = list(Permission.objects.using(db).filter(content_type__app_label="convocatorias", codename__in=CODIGOS))
    if len(permisos) != len(CODIGOS):
        raise RuntimeError(f"Faltan permisos de los comentarios de la convocatoria para el rol {ROL}")
    grupo = Group.objects.using(db).filter(name=ROL).first()
    if grupo:
        grupo.permissions.add(*permisos)


def quitar_permisos(apps, schema_editor):
    db = schema_editor.connection.alias
    grupo = apps.get_model("auth", "Group").objects.using(db).filter(name=ROL).first()
    if grupo:
        grupo.permissions.remove(*grupo.permissions.filter(content_type__app_label="convocatorias", codename__in=CODIGOS))


class Migration(migrations.Migration):

    dependencies = [
        ('convocatorias', '0003_monedas_de_la_matriz'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ComentarioConvocatoria',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('texto', models.TextField(verbose_name='Comentario')),
                ('convocatoria', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='comentarios', to='convocatorias.convocatoria', verbose_name='Convocatoria')),
                ('usuario', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='comentarios_de_convocatorias', to=settings.AUTH_USER_MODEL, verbose_name='Escrito por')),
            ],
            options={
                'verbose_name': 'Comentario de la convocatoria',
                'verbose_name_plural': 'Comentarios de las convocatorias',
                'ordering': ('-fecha_creacion',),
            },
        ),
        migrations.RunPython(dar_permisos, quitar_permisos),
    ]
