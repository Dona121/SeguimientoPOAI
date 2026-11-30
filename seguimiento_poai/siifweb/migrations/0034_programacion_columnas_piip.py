"""Programacion por el catalogo PIIP (30/11/2026), paso 1: la financiera gana el producto y la
fisica el indicador del catalogo PIIP, vacios. La 0035 los llena desde la meta y la 0036 quita la
meta."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0033_datos_clasificacion_fuentes"),
    ]

    operations = [
        migrations.AddField(
            model_name="programacionfinanciera",
            name="producto",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="programacion_siifweb", to="siifweb.productocatalogo",
                                    verbose_name="Producto"),
        ),
        migrations.AddField(
            model_name="programacionfisica",
            name="indicador",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="programacion_siifweb", to="siifweb.indicadorcatalogo",
                                    verbose_name="Indicador"),
        ),
    ]
