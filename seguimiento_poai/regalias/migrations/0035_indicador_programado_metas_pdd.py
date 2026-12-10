# Una o varias metas PDD por indicador programado (pedido del usuario, 10/12/2026): un indicador del proyecto puede
# aportar a mas de una meta del plan. El campo meta_pdd (una) pasa a metas_pdd (varias), por la tabla
# MetaPDDIndicadorRegalias, que conserva el PROTECT de la meta. Cada indicador queda con la meta que tenia.
#
# Borra la columna meta_pdd_id, que leen las vistas de regalias de Excel (sql/vista_regalias_*.sql): hay que borrar
# esas vistas en Supabase antes de desplegar y volver a crearlas despues (sql/README.md, "Cuidado con las
# migraciones del aplicativo").
#
# Al revertir, cada indicador vuelve a su unica meta; si alguno tiene varias, no se revierte (se perderian).

import django.db.models.deletion
from django.db import migrations, models


def pasar_a_varias(apps, schema_editor):
    Programado = apps.get_model("regalias", "ProgramacionIndicadorRegalias")
    Asignada = apps.get_model("regalias", "MetaPDDIndicadorRegalias")
    Asignada.objects.bulk_create(
        Asignada(indicador_programado_id=pk, meta_id=meta)
        for pk, meta in Programado.objects.filter(meta_pdd__isnull=False).values_list("pk", "meta_pdd_id"))


def volver_a_una(apps, schema_editor):
    Programado = apps.get_model("regalias", "ProgramacionIndicadorRegalias")
    Asignada = apps.get_model("regalias", "MetaPDDIndicadorRegalias")
    por_indicador = {}
    for pk, meta in Asignada.objects.values_list("indicador_programado_id", "meta_id"):
        por_indicador.setdefault(pk, []).append(meta)
    varias = [pk for pk, metas in por_indicador.items() if len(metas) > 1]
    if varias:
        raise RuntimeError(f"{len(varias)} indicadores programados tienen varias metas PDD: revertir perderia todas "
                           "menos una. Deje una sola en cada uno antes de revertir.")
    for pk, (meta,) in por_indicador.items():
        Programado.objects.filter(pk=pk).update(meta_pdd_id=meta)


class Migration(migrations.Migration):

    dependencies = [
        ('regalias', '0034_indicador_programado_formulado'),
        ('siifweb', '0040_intentos_fallidos_de_ingreso'),
    ]

    operations = [
        migrations.CreateModel(
            name='MetaPDDIndicadorRegalias',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True)),
                ('indicador_programado', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='metas_pdd_asignadas', to='regalias.programacionindicadorregalias', verbose_name='Indicador programado')),
                ('meta', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='indicadores_regalias_asignados', to='siifweb.metaindicador', verbose_name='Meta PDD')),
            ],
            options={
                'verbose_name': 'Meta PDD de un indicador programado',
                'verbose_name_plural': 'Metas PDD de los indicadores programados',
                'ordering': ('indicador_programado', 'meta__codigo'),
                'constraints': [models.UniqueConstraint(fields=('indicador_programado', 'meta'), name='meta_pdd_indicador_regalias_unica')],
            },
        ),
        migrations.RunPython(pasar_a_varias, volver_a_una),
        migrations.RemoveField(
            model_name='programacionindicadorregalias',
            name='meta_pdd',
        ),
        migrations.AddField(
            model_name='programacionindicadorregalias',
            name='metas_pdd',
            field=models.ManyToManyField(blank=True, related_name='indicadores_regalias', through='regalias.MetaPDDIndicadorRegalias', to='siifweb.metaindicador', verbose_name='Metas PDD'),
        ),
    ]
