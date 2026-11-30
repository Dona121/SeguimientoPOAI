"""Programacion por el catalogo PIIP (30/11/2026), paso 3: sin la meta, con el producto y el
indicador obligatorios y la combinacion unica por ellos.

La vista del reporte de Excel (reportes.seguimiento_proyectos) usa meta_id de las dos tablas: hay
que borrarla antes de desplegar y crearla otra vez despues con sql/vista_seguimiento_proyectos.sql.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0035_datos_programacion_por_catalogo_piip"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="programacionfinanciera", name="programacion_financiera_unica"),
        migrations.RemoveConstraint(model_name="programacionfisica", name="programacion_fisica_unica"),
        migrations.RemoveField(model_name="programacionfinanciera", name="meta"),
        migrations.RemoveField(model_name="programacionfisica", name="meta"),
        migrations.AlterField(
            model_name="programacionfinanciera",
            name="producto",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="programacion_siifweb",
                                    to="siifweb.productocatalogo", verbose_name="Producto"),
        ),
        migrations.AlterField(
            model_name="programacionfisica",
            name="indicador",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="programacion_siifweb",
                                    to="siifweb.indicadorcatalogo", verbose_name="Indicador"),
        ),
        migrations.AlterModelOptions(
            name="programacionfinanciera",
            options={"ordering": ("proyecto__bpin", "-vigencia", "entidad_aportante__nombre", "fuente__codigo",
                                  "producto__codigo"),
                     "verbose_name": "Programación financiera", "verbose_name_plural": "Programación financiera"},
        ),
        migrations.AlterModelOptions(
            name="programacionfisica",
            options={"ordering": ("proyecto__bpin", "-vigencia", "indicador__codigo"),
                     "verbose_name": "Programación física", "verbose_name_plural": "Programación física"},
        ),
        migrations.AddConstraint(
            model_name="programacionfinanciera",
            constraint=models.UniqueConstraint(
                fields=("proyecto", "vigencia", "entidad_aportante", "fuente", "producto"),
                name="programacion_financiera_unica",
                violation_error_message="Ya hay un valor programado para ese proyecto, vigencia, entidad aportante, "
                                        "fuente y producto."),
        ),
        migrations.AddConstraint(
            model_name="programacionfisica",
            constraint=models.UniqueConstraint(
                fields=("proyecto", "vigencia", "indicador"), name="programacion_fisica_unica",
                violation_error_message="Ya hay un valor programado para ese proyecto, vigencia e indicador."),
        ),
    ]
