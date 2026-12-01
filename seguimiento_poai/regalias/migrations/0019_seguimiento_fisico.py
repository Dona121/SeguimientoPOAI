"""Seguimiento fisico de los proyectos de regalias (1/12/2026): uno por proyecto, vigencia y mes, con el
avance acumulado de cada indicador programado y las evidencias (archivos en
regalias/evidencias/<bpin>/<vigencia>-<mes>/)."""
import django.core.validators
import django.db.models.deletion
import regalias.models
import siifweb.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('regalias', '0018_financiera_sin_producto'),
        ('siifweb', '0038_datos_incluida_suifp'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SeguimientoFisicoRegalias',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('vigencia', models.IntegerField(choices=siifweb.models.listado_vigencias, verbose_name='Vigencia del reporte')),
                ('mes', models.IntegerField(choices=[(1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), (4, 'Abril'), (5, 'Mayo'), (6, 'Junio'), (7, 'Julio'), (8, 'Agosto'), (9, 'Septiembre'), (10, 'Octubre'), (11, 'Noviembre'), (12, 'Diciembre')], verbose_name='Mes del reporte')),
                ('proyecto', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='seguimientos_fisicos', to='regalias.proyectoregalias', verbose_name='Proyecto')),
                ('usuario', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='seguimientos_regalias', to=settings.AUTH_USER_MODEL, verbose_name='Usuario')),
            ],
            options={
                'verbose_name': 'Seguimiento físico de regalías',
                'verbose_name_plural': 'Seguimiento físico de regalías',
                'ordering': ('proyecto__bpin', '-vigencia', '-mes'),
            },
        ),
        migrations.CreateModel(
            name='EvidenciaSeguimientoRegalias',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('descripcion', models.TextField(verbose_name='Descripción de la evidencia')),
                ('evidencia', models.FileField(max_length=255, upload_to=regalias.models.ruta_evidencia, verbose_name='Evidencia')),
                ('nombre_archivo', models.CharField(max_length=255, verbose_name='Nombre del archivo')),
                ('hash', models.CharField(max_length=64, verbose_name='Hash del archivo')),
                ('usuario', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='evidencias_regalias', to=settings.AUTH_USER_MODEL, verbose_name='Usuario')),
                ('seguimiento', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='evidencias', to='regalias.seguimientofisicoregalias', verbose_name='Seguimiento')),
            ],
            options={
                'verbose_name': 'Evidencia del seguimiento físico',
                'verbose_name_plural': 'Evidencias del seguimiento físico',
                'ordering': ('seguimiento', 'pk'),
            },
        ),
        migrations.CreateModel(
            name='AvanceIndicadorRegalias',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('avance_fisico', models.DecimalField(decimal_places=5, max_digits=20, validators=[django.core.validators.MinValueValidator(0)], verbose_name='Avance físico')),
                ('indicador', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='avances_regalias', to='siifweb.indicadorcatalogo', verbose_name='Indicador')),
                ('seguimiento', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='avances', to='regalias.seguimientofisicoregalias', verbose_name='Seguimiento')),
            ],
            options={
                'verbose_name': 'Avance de un indicador',
                'verbose_name_plural': 'Avances de los indicadores',
                'ordering': ('seguimiento', 'indicador__codigo'),
            },
        ),
        migrations.AddConstraint(
            model_name='seguimientofisicoregalias',
            constraint=models.UniqueConstraint(fields=('proyecto', 'vigencia', 'mes'), name='seguimiento_fisico_regalias_por_mes'),
        ),
        migrations.AddConstraint(
            model_name='avanceindicadorregalias',
            constraint=models.UniqueConstraint(fields=('seguimiento', 'indicador'), name='avance_indicador_regalias_unico'),
        ),
    ]
