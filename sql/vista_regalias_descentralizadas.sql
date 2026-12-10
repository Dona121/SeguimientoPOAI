-- ============================================================================================
-- VISTA reportes.regalias_descentralizadas: los proyectos de regalias de las descentralizadas, para Excel (ODBC)
-- ============================================================================================
-- Pedido del usuario (2/12/2026): la hoja OtrosEjecutoresDescentralizadas de la matriz de regalias
-- (regalias/excel.py), una fila por proyecto, con estos cambios:
-- - Sin las columnas de formula (DESEMPEÑO EN EL CRONOGRAMA, DESEMPEÑO EN EL COSTO, COLUMNA APOYO,
--   BRECHA FISICO - FINANCIERA, COLUMNA APOYO 2, CALIFICACIÓN EJECUCIÓN DEL PROYECTO): el equipo
--   las pone en Excel con las formulas de la matriz que descarga el aplicativo.
-- - META PROGRAMADA y AVANCE META despues de SECTOR, donde la hoja del departamento tiene el
--   INDICADOR DE PRODUCTO MGA. META PROGRAMADA: la programacion fisica, una linea por vigencia
--   programada e indicador: vigencia - indicador - meta.
-- - AVANCE META: lo reportado en el seguimiento fisico, una linea por reporte e indicador:
--   vigencia del reporte - mes - vigencia programada sobre la que se reporto - indicador - avance.
--   La vigencia programada va porque la mayoria de los reportes son sobre lo programado en otra
--   vigencia.
-- - CÓDIGO META PDD (pedido del usuario, 7/12/2026), despues de AVANCE META: los codigos de las metas
--   del plan de desarrollo que el equipo eligio para los indicadores del proyecto (pestana Fisica), uno
--   por linea y sin repetir. Vacia si ningun indicador tiene meta PDD.
-- - INDICADORES NO FORMULADOS (pedido del usuario, 8/12/2026), despues de CÓDIGO META PDD: los indicadores del
--   proyecto con los que no se formulo (se agregaron porque el proyecto tambien los cumple), codigo - nombre, uno
--   por linea. Vacia si todos son de la formulacion.
-- - "DIAS DESDE LA SUSCRIPCIÓN HASTA LA FECHA DEL ACTA DE INICIO" se acorto (sin "FECHA DE" antes
--   de SUSCRIPCIÓN): con el nombre de la matriz pasa de 63 bytes y Postgres lo corta.
-- - Proyectos: todos los de descentralizadas, como la matriz.
-- - En COMENTARIOS CALIFICACIÓN va el ultimo comentario, sin la nota 'Datos de la matriz anterior'
--   de la importacion, como en la matriz.
--
-- CREARLA O ACTUALIZARLA: ver sql/README.md, seccion 'Vistas de regalias' (lleva el grant select
-- para reporte_excel). La prueba regalias/tests/test_vistas_regalias.py avisa si las columnas de
-- la matriz cambian y este archivo no.
--
-- OJO CON LAS MIGRACIONES: si una migracion cambia o borra una columna que usa esta vista, el
-- migrate de Railway falla. Antes de subirla: borrar la vista, subir y volver a crearla.
-- ============================================================================================
with
meta_programada as (                         -- vigencia programada - indicador - meta
  select rpi.proyecto_id,
         string_agg(concat(rpf.vigencia, ' - ', sic.codigo, ' - ', sic.nombre, ' - ', round(rpf.valor, 2)), E'\n'
                    order by rpf.vigencia, sic.codigo) as texto
  from regalias_programacionfisicaregalias rpf
  join regalias_programacionindicadorregalias rpi on rpi.id = rpf.indicador_programado_id
  join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
  group by rpi.proyecto_id
),
avance_meta as (                             -- vigencia del reporte - mes - programada - indicador - avance
  select rsf.proyecto_id,
         string_agg(concat(rsf.vigencia, ' - ',
                           (array['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto',
                                  'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'])[rsf.mes],
                           ' - programada ', rsf.vigencia_programada,
                           ' - ', sic.codigo, ' - ', sic.nombre, ' - ', round(rai.avance_fisico, 2)), E'\n'
                    order by rsf.vigencia, rsf.mes, rsf.vigencia_programada, sic.codigo) as texto
  from regalias_avanceindicadorregalias rai
  join regalias_seguimientofisicoregalias rsf on rsf.id = rai.seguimiento_id
  -- Desde el 7/12/2026 el avance va contra el indicador programado del proyecto (regalias 0030-0032)
  join regalias_programacionindicadorregalias rpa on rpa.id = rai.indicador_programado_id
  join siifweb_indicadorcatalogo sic on sic.id = rpa.indicador_id
  group by rsf.proyecto_id
),
metas_pdd as (                               -- los codigos de las metas PDD elegidas, uno por linea
  select rpi.proyecto_id, string_agg(distinct smi.codigo, E'\n' order by smi.codigo) as texto
  from regalias_programacionindicadorregalias rpi
  join regalias_metapddindicadorregalias rmp on rmp.indicador_programado_id = rpi.id   -- varias desde el 10/12/2026
  join siifweb_metaindicador smi on smi.id = rmp.meta_id
  group by rpi.proyecto_id
),
no_formulados as (                           -- los indicadores agregados sin ser de la formulacion
  select rpi.proyecto_id, string_agg(concat(sic.codigo, ' - ', sic.nombre), E'\n' order by sic.codigo) as texto
  from regalias_programacionindicadorregalias rpi
  join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
  where not rpi.formulado
  group by rpi.proyecto_id
),
ultimo_comentario as (                       -- el mas reciente, sin la nota de la importacion
  select distinct on (rcp.proyecto_id) rcp.proyecto_id, nullif(rcp.texto, '') as texto
  from regalias_comentarioproyectoregalias rcp
  where rcp.texto not like 'Datos de la matriz anterior.%'
  order by rcp.proyecto_id, rcp.fecha_creacion desc, rcp.id desc
),
municipios as (                              -- separados por coma, por nombre
  select rpm.proyectoregalias_id as proyecto_id, string_agg(smu.nombre, ', ' order by smu.nombre) as texto
  from regalias_proyectoregalias_municipios rpm
  join siifweb_municipio smu on smu.id = rpm.municipio_id
  group by rpm.proyectoregalias_id
)
select
  rp.bpin                                                    as "BPIN",
  coalesce(ee.nombre, sd.nombre)                             as "EJECUTOR",
  rp.nombre                                                  as "NOMBRE DEL PROYECTO",
  nullif(rp.alcance, '')                                     as "ALCANCE",
  nullif(regexp_replace(sm.descripcion, '<[^>]*>', '', 'g'), '')
                                                             as "SECTOR",
  mp.texto                                                   as "META PROGRAMADA",
  am.texto                                                   as "AVANCE META",
  mpd.texto                                                  as "CÓDIGO META PDD",
  nfo.texto                                                  as "INDICADORES NO FORMULADOS",
  nullif(rp.fuentes, '')                                     as "FUENTE",
  re.nombre                                                  as "ESTADO PROYECTO",
  nullif(rp.estado_contrato, '')                             as "ESTADO CONTRATO",
  rp.valor_sgr                                               as "VALOR SGR",
  rp.valor_otros                                             as "VALOR OTROS",
  rp.valor_total                                             as "VALOR TOTAL",
  rp.fecha_migracion_gesproy                                 as "FECHA DE MIGRACIÓN A GESPROY",
  rp.fecha_asignacion_recursos                               as "FECHA DE ASIGNACIÓN DE RECURSOS",
  rp.fecha_incorporacion_recursos                            as "FECHA DE INCORPORACIÓN DE RECURSOS",
  rp.avance_fisico                                           as "AVANCE FÍSICO",
  rp.avance_financiero                                       as "AVANCE FINANCIERO",
  rp.cpi                                                     as "CPI",
  rp.spi                                                     as "SPI",
  rp.fecha_aprobacion                                        as "FECHA APROBACIÓN PROYECTO",
  rp.fecha_apertura_primer_proceso                           as "FECHA DE APERTURA DEL PRIMER PROCESO",
  rp.fecha_suscripcion_principal                             as "FECHA DE SUSCRIPCIÓN DEL CONTRATO PRINCIPAL",
  rp.fecha_suscripcion_primer_contrato                       as "FECHA DE SUSCRIPCIÓN DEL PRIMER CONTRATO",
  rp.fecha_acta_inicio                                       as "FECHA ACTA INICIO",
  rp.horizonte                                               as "HORIZONTE DEL PROYECTO",
  rp.fecha_para_cierre                                       as "FECHA EN LA QUE PASO A ESTADO PARA CIERRE",
  rp.fecha_corte                                             as "FECHA DE CORTE GESPROY",
  rp.dias_aprobacion_a_apertura                              as "DIAS DESDE LA APROBACIÓN HASTA APERTURA DEL PRIMER PROCESO",
  rp.dias_apertura_a_firma                                   as "DIAS DESDE LA APERTURA HASTA LA FIRMA DEL PRIMER CONTRATO",
  rp.dias_suscripcion_a_acta                                 as "DIAS DESDE LA SUSCRIPCIÓN HASTA LA FECHA DEL ACTA DE INICIO",
  rp.control_externalidades                                  as "CONTROL EXTERNALIDADES",
  rp.cal_desempeno_contratacion                              as "CALIFICACIÓN DESEMPEÑO EN LA CONTRATACIÓN",
  rp.cal_informacion_a_tiempo                                as "CALIFICACIÓN INFORMACIÓN A TIEMPO",
  rp.cal_calidad_informacion                                 as "CALIFICACIÓN CALIDAD INFORMACIÓN",
  rp.indice_eficiencia_terminacion                           as "ÍNDICE DE EFICIENCIA EN LA TERMINACIÓN",
  uc.texto                                                   as "COMENTARIOS CALIFICACIÓN",
  mu.texto                                                   as "MUNICIPIOS"
from regalias_proyectoregalias rp
join regalias_clasificacionregalias rcl on rcl.id = rp.clasificacion_id
left join regalias_estadoproyectoregalias re on re.id = rp.estado_id
left join siifweb_dependenciaresponsable sd on sd.id = rp.dependencia_id
left join regalias_entidadejecutora ee on ee.id = rp.entidad_ejecutora_id
left join siifweb_sectormga sm on sm.id = rp.sector_id
left join meta_programada mp on mp.proyecto_id = rp.id
left join avance_meta am on am.proyecto_id = rp.id
left join metas_pdd mpd on mpd.proyecto_id = rp.id
left join no_formulados nfo on nfo.proyecto_id = rp.id
left join ultimo_comentario uc on uc.proyecto_id = rp.id
left join municipios mu on mu.proyecto_id = rp.id
where rcl.codigo = 'descentralizada'
order by rp.bpin
