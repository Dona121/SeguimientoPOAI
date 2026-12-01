"""Plazos de modificacion (1/12/2026): hasta cuantos dias despues de creado su autor puede modificar un
reporte. Por ahora, el seguimiento fisico de regalias."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('regalias', '0020_permisos_seguimiento_fisico'),
    ]

    operations = [
        migrations.CreateModel(
            name='PlazoModificacion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('reporte', models.CharField(choices=[('seguimiento_fisico', 'Seguimiento físico de regalías')], max_length=40, unique=True, verbose_name='Reporte')),
                ('dias', models.PositiveSmallIntegerField(default=5, verbose_name='Días para modificar')),
            ],
            options={
                'verbose_name': 'Plazo de modificación',
                'verbose_name_plural': 'Plazos de modificación',
                'ordering': ('reporte',),
            },
        ),
    ]
