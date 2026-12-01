"""La programacion financiera de regalias sin producto (30/11/2026), paso 2: con lo de cada fuente ya
sumado (0017), se quita el producto y la fila es unica por proyecto, vigencia, entidad aportante y
fuente. La financiera de SIIFWEB sigue por producto."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0017_datos_financiera_suma_por_fuente"),
        ("siifweb", "0036_programacion_sin_meta"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="programacionfinancieraregalias",
            options={"ordering": ("proyecto__bpin", "-vigencia", "entidad_aportante__nombre", "fuente__nombre"),
                     "verbose_name": "Programación financiera de regalías",
                     "verbose_name_plural": "Programación financiera de regalías"},
        ),
        migrations.RemoveConstraint(
            model_name="programacionfinancieraregalias",
            name="programacion_financiera_regalias_unica",
        ),
        migrations.AddConstraint(
            model_name="programacionfinancieraregalias",
            constraint=models.UniqueConstraint(fields=("proyecto", "vigencia", "entidad_aportante", "fuente"),
                                               name="programacion_financiera_regalias_por_fuente"),
        ),
        migrations.RemoveField(
            model_name="programacionfinancieraregalias",
            name="producto",
        ),
    ]
