"""Programacion por el catalogo PIIP (30/11/2026), paso 2: lo programado por meta pasa al catalogo.

Cada meta se lleva al indicador del catalogo PIIP homologado con el indicador del plan de la meta
(IndicadorCatalogo.indicador_pdd) o, si no hay, al de su mismo codigo. La fisica queda en ese
indicador y la financiera en su producto. Si una meta no tiene indicador en el catalogo la
migracion se detiene: no se pierde lo programado.

Si dos metas del mismo proyecto caen en el mismo producto (financiera) o indicador (fisica), en la
misma vigencia, entidad y fuente, sus valores se suman en una fila.

En produccion (revisado el 30/11/2026): un proyecto, el 202600000028417, con la meta MT065 (indicador
220102800, producto 2201028), 2 filas financieras y 1 fisica.
"""
from django.db import migrations


def _indicador_de_cada_meta(apps, metas):
    MetaIndicador = apps.get_model("siifweb", "MetaIndicador")
    IndicadorCatalogo = apps.get_model("siifweb", "IndicadorCatalogo")
    resultado, faltan = {}, []
    for meta in MetaIndicador.objects.filter(pk__in=metas).select_related("indicador_mga"):
        plan = meta.indicador_mga
        indicador = (IndicadorCatalogo.objects.filter(indicador_pdd_id=plan.pk).order_by("codigo").first()
                     or IndicadorCatalogo.objects.filter(codigo=plan.codigo).first())
        if indicador is None:
            faltan.append(f"{meta.codigo} (indicador del plan {plan.codigo})")
        else:
            resultado[meta.pk] = indicador
    if faltan:
        raise RuntimeError("Metas programadas sin indicador en el catalogo PIIP: " + ", ".join(sorted(faltan))
                           + ". Homologuelas en el catalogo antes de migrar.")
    return resultado


def _pasar(filas, clave_de, asignar):
    """Asigna el producto o el indicador a cada fila; si dos caen en la misma clave, suma la
    segunda en la primera y la borra."""
    vistas = {}
    for fila in filas:
        asignar(fila)
        clave = clave_de(fila)
        if clave in vistas:
            primera = vistas[clave]
            primera.valor += fila.valor
            primera.save(update_fields=["valor"])
            fila.delete()
        else:
            fila.save()
            vistas[clave] = fila


def pasar(apps, schema_editor):
    Financiera = apps.get_model("siifweb", "ProgramacionFinanciera")
    Fisica = apps.get_model("siifweb", "ProgramacionFisica")
    financiera, fisica = list(Financiera.objects.order_by("pk")), list(Fisica.objects.order_by("pk"))
    indicador = _indicador_de_cada_meta(apps, {f.meta_id for f in financiera + fisica})

    def al_producto(fila):
        fila.producto_id = indicador[fila.meta_id].producto_id

    def al_indicador(fila):
        fila.indicador_id = indicador[fila.meta_id].pk

    _pasar(financiera, lambda f: (f.proyecto_id, f.vigencia, f.entidad_aportante_id, f.fuente_id, f.producto_id),
           al_producto)
    _pasar(fisica, lambda f: (f.proyecto_id, f.vigencia, f.indicador_id), al_indicador)


def devolver(apps, schema_editor):
    """Al revertir: cada indicador vuelve a la meta cuyo indicador del plan esta homologado con el
    (o tiene su codigo), y cada producto a la meta de uno de sus indicadores."""
    MetaIndicador = apps.get_model("siifweb", "MetaIndicador")
    for fila in apps.get_model("siifweb", "ProgramacionFisica").objects.select_related("indicador"):
        meta = (MetaIndicador.objects.filter(indicador_mga_id=fila.indicador.indicador_pdd_id).first()
                or MetaIndicador.objects.filter(indicador_mga__codigo=fila.indicador.codigo).first())
        if meta:
            fila.meta_id = meta.pk
            fila.save(update_fields=["meta"])
    for fila in apps.get_model("siifweb", "ProgramacionFinanciera").objects.all():
        meta = MetaIndicador.objects.filter(indicador_mga__indicadores_piip__producto_id=fila.producto_id).first()
        if meta:
            fila.meta_id = meta.pk
            fila.save(update_fields=["meta"])


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0034_programacion_columnas_piip"),
    ]

    operations = [
        migrations.RunPython(pasar, devolver),
    ]
