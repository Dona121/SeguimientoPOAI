"""Indicador programado de SIIFWEB (17/12/2026, pedido del usuario: la misma logica de regalias): el indicador del
proyecto con su meta total, si acumula, si el proyecto se formulo con el y sus metas PDD, entre el proyecto y la
programacion fisica. Este paso crea los modelos, agrega la llave desde la programacion fisica (vacia hasta la 0043) y
deja proyecto e indicador sin obligacion de valor."""
import django.db.models.deletion
from django.db import migrations, models


def id_y_fechas():
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("fecha_creacion", models.DateTimeField(auto_now_add=True)),
        ("fecha_actualizacion", models.DateTimeField(auto_now=True)),
    ]


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0041_textos_de_ayuda_de_la_carga"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProgramacionIndicador",
            fields=[
                *id_y_fechas(),
                ("acumula", models.BooleanField(verbose_name="Acumula")),
                ("meta_total", models.DecimalField(decimal_places=5, max_digits=20, verbose_name="Meta total")),
                ("formulado", models.BooleanField(verbose_name="El proyecto se formuló con este indicador")),
                ("indicador", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                                related_name="programados_siifweb", to="siifweb.indicadorcatalogo",
                                                verbose_name="Indicador")),
                ("proyecto", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                               related_name="indicadores_programados", to="siifweb.proyecto",
                                               verbose_name="Proyecto")),
            ],
            options={
                "verbose_name": "Indicador programado",
                "verbose_name_plural": "Indicadores programados",
                "ordering": ("proyecto__bpin", "indicador__codigo"),
            },
        ),
        migrations.CreateModel(
            name="MetaPDDIndicador",
            fields=[
                *id_y_fechas(),
                ("indicador_programado", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                                           related_name="metas_pdd_asignadas",
                                                           to="siifweb.programacionindicador",
                                                           verbose_name="Indicador programado")),
                ("meta", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                           related_name="indicadores_siifweb_asignados", to="siifweb.metaindicador",
                                           verbose_name="Meta PDD")),
            ],
            options={
                "verbose_name": "Meta PDD de un indicador programado",
                "verbose_name_plural": "Metas PDD de los indicadores programados",
                "ordering": ("indicador_programado", "meta__codigo"),
                "constraints": [models.UniqueConstraint(fields=("indicador_programado", "meta"),
                                                        name="meta_pdd_indicador_unica")],
            },
        ),
        migrations.AddField(
            model_name="programacionindicador",
            name="metas_pdd",
            field=models.ManyToManyField(blank=True, related_name="indicadores_siifweb",
                                         through="siifweb.MetaPDDIndicador", to="siifweb.metaindicador",
                                         verbose_name="Metas PDD"),
        ),
        migrations.AddConstraint(
            model_name="programacionindicador",
            constraint=models.UniqueConstraint(fields=("proyecto", "indicador"), name="indicador_programado_unico"),
        ),
        migrations.AddConstraint(
            model_name="programacionindicador",
            constraint=models.CheckConstraint(condition=models.Q(("meta_total__gt", 0)), name="meta_total_positiva"),
        ),
        migrations.AddField(
            model_name="programacionfisica",
            name="indicador_programado",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name="vigencias",
                                    to="siifweb.programacionindicador", verbose_name="Indicador programado"),
        ),
        migrations.AlterField(
            model_name="programacionfisica",
            name="proyecto",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE,
                                    related_name="programacion_fisica", to="siifweb.proyecto", verbose_name="Proyecto"),
        ),
        migrations.AlterField(
            model_name="programacionfisica",
            name="indicador",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="programacion_siifweb", to="siifweb.indicadorcatalogo",
                                    verbose_name="Indicador"),
        ),
    ]
