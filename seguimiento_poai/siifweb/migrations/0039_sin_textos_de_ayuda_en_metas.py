"""Sin texto de ayuda en Productos MGA (metas ODS), Programas PDD (indicadores PDD) e Indicadores PDD
(metas) (pedido del usuario, 1/12/2026). Solo cambia el estado de los modelos: no toca la base."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('siifweb', '0038_datos_incluida_suifp'),
    ]

    operations = [
        migrations.AlterField(
            model_name='indicadorpdd',
            name='programas_pdd',
            field=models.ManyToManyField(blank=True, related_name='indicadores_pdd', to='siifweb.programapdd', verbose_name='Programas PDD'),
        ),
        migrations.AlterField(
            model_name='metaindicador',
            name='indicadores_pdd',
            field=models.ManyToManyField(blank=True, related_name='metas_indicador', to='siifweb.indicadorpdd', verbose_name='Indicadores PDD'),
        ),
        migrations.AlterField(
            model_name='metaods',
            name='productos_mga',
            field=models.ManyToManyField(blank=True, related_name='metas_ods', to='siifweb.productomga', verbose_name='Productos MGA'),
        ),
    ]
