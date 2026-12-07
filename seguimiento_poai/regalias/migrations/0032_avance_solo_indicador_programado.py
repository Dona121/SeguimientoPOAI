"""El avance amarrado al listado de indicadores del proyecto (7/12/2026): queda colgado del seguimiento y del
indicador programado (la 0031 lleno la llave); sin el indicador del catalogo, que sale del indicador
programado. Un avance por indicador programado en cada seguimiento.

En produccion, las vistas de Excel de regalias (sql/vista_regalias_*.sql) leen la columna que se quita: hay
que borrarlas antes de desplegar y volver a crearlas despues (sql/README.md)."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0031_datos_avance_indicador_programado"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="avanceindicadorregalias",
            name="avance_indicador_regalias_unico",
        ),
        migrations.RemoveField(model_name="avanceindicadorregalias", name="indicador"),
        migrations.AlterField(
            model_name="avanceindicadorregalias",
            name="indicador_programado",
            field=models.ForeignKey(on_delete=django.db.models.deletion.RESTRICT, related_name="avances",
                                    to="regalias.programacionindicadorregalias", verbose_name="Indicador programado"),
        ),
        migrations.AddConstraint(
            model_name="avanceindicadorregalias",
            constraint=models.UniqueConstraint(fields=("seguimiento", "indicador_programado"),
                                               name="avance_indicador_regalias_unico"),
        ),
        migrations.AlterModelOptions(
            name="avanceindicadorregalias",
            options={"ordering": ("seguimiento", "indicador_programado__indicador__codigo"),
                     "verbose_name": "Avance de un indicador", "verbose_name_plural": "Avances de los indicadores"},
        ),
    ]
