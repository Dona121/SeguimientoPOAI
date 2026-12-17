"""Seguimiento fisico de los proyectos de SIIFWEB (17/12/2026, pedido del usuario: la misma logica de regalias): el
reporte de cada mes, con el avance acumulado de cada indicador programado y las evidencias (archivos en
proyectos/<bpin>/seguimiento/<vigencia>-<mes>/).

Los permisos no se le dan a ningun rol: los asigna el equipo. El plazo para modificar un reporte es uno mas del
catalogo de plazos (regalias 0036)."""
import django.core.validators
import django.db.models.deletion
import siifweb.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('siifweb', '0044_programacion_fisica_por_indicador_programado'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SeguimientoFisico',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('vigencia', models.IntegerField(choices=siifweb.models.listado_vigencias, verbose_name='Vigencia del reporte')),
                ('mes', models.IntegerField(choices=[(1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), (4, 'Abril'), (5, 'Mayo'), (6, 'Junio'), (7, 'Julio'), (8, 'Agosto'), (9, 'Septiembre'), (10, 'Octubre'), (11, 'Noviembre'), (12, 'Diciembre')], verbose_name='Mes del reporte')),
                ('vigencia_programada', models.IntegerField(choices=siifweb.models.listado_vigencias, verbose_name='Vigencia programada')),
                ('proyecto', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='seguimientos_fisicos', to='siifweb.proyecto', verbose_name='Proyecto')),
                ('usuario', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='seguimientos_siifweb', to=settings.AUTH_USER_MODEL, verbose_name='Usuario')),
            ],
            options={
                'verbose_name': 'Seguimiento físico',
                'verbose_name_plural': 'Seguimiento físico',
                'ordering': ('proyecto__bpin', '-vigencia', '-mes', '-vigencia_programada'),
            },
        ),
        migrations.CreateModel(
            name='EvidenciaSeguimiento',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('descripcion', models.TextField(verbose_name='Descripción de la evidencia')),
                ('nombre_archivo', models.CharField(max_length=255, verbose_name='Nombre del archivo')),
                ('hash', models.CharField(max_length=64, verbose_name='Hash del archivo')),
                ('evidencia', models.FileField(max_length=255, upload_to=siifweb.models.ruta_evidencia, verbose_name='Evidencia')),
                ('usuario', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='evidencias_siifweb', to=settings.AUTH_USER_MODEL, verbose_name='Usuario')),
                ('seguimiento', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='evidencias', to='siifweb.seguimientofisico', verbose_name='Seguimiento')),
            ],
            options={
                'verbose_name': 'Evidencia del seguimiento físico',
                'verbose_name_plural': 'Evidencias del seguimiento físico',
                'ordering': ('seguimiento', 'pk'),
            },
        ),
        migrations.CreateModel(
            name='AvanceIndicador',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('avance_fisico', models.DecimalField(decimal_places=5, max_digits=20, validators=[django.core.validators.MinValueValidator(0)], verbose_name='Avance físico')),
                ('indicador_programado', models.ForeignKey(on_delete=django.db.models.deletion.RESTRICT, related_name='avances', to='siifweb.programacionindicador', verbose_name='Indicador programado')),
                ('seguimiento', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='avances', to='siifweb.seguimientofisico', verbose_name='Seguimiento')),
            ],
            options={
                'verbose_name': 'Avance de un indicador',
                'verbose_name_plural': 'Avances de los indicadores',
                'ordering': ('seguimiento', 'indicador_programado__indicador__codigo'),
                'constraints': [models.UniqueConstraint(fields=('seguimiento', 'indicador_programado'), name='avance_indicador_unico')],
            },
        ),
    ]
