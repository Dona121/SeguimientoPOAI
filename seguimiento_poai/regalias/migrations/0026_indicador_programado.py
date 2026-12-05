"""Indicador programado (4/12/2026, pedido del usuario): el indicador del proyecto con su meta total y si
acumula, entre el proyecto y la programacion fisica. Este paso crea el modelo, agrega la llave desde la
programacion fisica (vacia hasta la 0027) y deja proyecto e indicador sin obligacion de valor, para que la
0028 los pueda quitar y la vuelta atras los pueda llenar."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0025_seguimiento_vigencia_programada_obligatoria"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProgramacionIndicadorRegalias",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fecha_creacion", models.DateTimeField(auto_now_add=True)),
                ("fecha_actualizacion", models.DateTimeField(auto_now=True)),
                ("acumula", models.BooleanField(verbose_name="Acumula")),
                ("meta_total", models.DecimalField(decimal_places=5, max_digits=20, verbose_name="Meta total")),
                ("indicador", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                                related_name="programados_regalias", to="siifweb.indicadorcatalogo",
                                                verbose_name="Indicador")),
                ("proyecto", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                               related_name="indicadores_programados", to="regalias.proyectoregalias",
                                               verbose_name="Proyecto")),
            ],
            options={
                "verbose_name": "Indicador programado de regalías",
                "verbose_name_plural": "Indicadores programados de regalías",
                "ordering": ("proyecto__bpin", "indicador__codigo"),
                "constraints": [
                    models.UniqueConstraint(fields=("proyecto", "indicador"), name="indicador_programado_regalias_unico"),
                    models.CheckConstraint(condition=models.Q(("meta_total__gt", 0)), name="meta_total_regalias_positiva"),
                ],
            },
        ),
        migrations.AddField(
            model_name="programacionfisicaregalias",
            name="indicador_programado",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name="vigencias",
                                    to="regalias.programacionindicadorregalias", verbose_name="Indicador programado"),
        ),
        migrations.AlterField(
            model_name="programacionfisicaregalias",
            name="proyecto",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE,
                                    related_name="programacion_fisica", to="regalias.proyectoregalias",
                                    verbose_name="Proyecto"),
        ),
        migrations.AlterField(
            model_name="programacionfisicaregalias",
            name="indicador",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="programacion_regalias", to="siifweb.indicadorcatalogo",
                                    verbose_name="Indicador"),
        ),
    ]
