-- ============================================================================================
-- VISTA reportes.regalias_seguimiento_fisico: el avance de ejecucion de regalias, para Excel (ODBC)
-- ============================================================================================
-- Pedido del usuario (7/12/2026): el reporte "Seguimiento fisico de regalias" de la pagina Reportes
-- (seguimiento_poai/regalias/reporte_seguimiento.py) como vista, con las mismas columnas en el mismo orden:
-- - Una fila por indicador programado en cada vigencia (programacion fisica) y por cada avance que se
--   reporto sobre esa programacion: vigencia y mes del reporte y el valor reportado. Lo programado sin
--   reportes sale una vez, con el reporte vacio.
-- - Un avance cuyo indicador ya no esta programado en su vigencia programada tambien sale, con la meta
--   vacia, para que no se pierda.
-- - Los proyectos de las tres hojas de la matriz, todos los estados, como el reporte. Al final va
--   "Clasificación" (el reporte la tiene como filtro): sirve para separar las hojas en Excel.
-- - Codigo Meta PDD: la meta del plan elegida para el indicador en la pestana Fisica (vacio si no tiene).
-- - Escrita para que corra igual en Postgres y en sqlite (el mes con case y no con un arreglo): asi se
--   compara con el reporte en la base local.
--
-- CREARLA O ACTUALIZARLA: ver sql/README.md, seccion 'Vistas de regalias' (lleva el grant select para
-- reporte_excel). La prueba regalias/tests/test_vistas_regalias.py avisa si las columnas del reporte
-- cambian y este archivo no.
--
-- OJO CON LAS MIGRACIONES: si una migracion cambia o borra una columna que usa esta vista, el migrate de
-- Railway falla. Antes de subirla: borrar la vista, subir y volver a crearla.
-- ============================================================================================
with
avances as (                                 -- cada avance con su seguimiento
  select rai.indicador_programado_id, rsf.vigencia_programada, rsf.vigencia, rsf.mes, rai.avance_fisico
  from regalias_avanceindicadorregalias rai
  join regalias_seguimientofisicoregalias rsf on rsf.id = rai.seguimiento_id
),
filas as (
  -- lo programado, con cada avance reportado sobre esa vigencia (o una vez, sin reporte)
  select rpf.indicador_programado_id, rpf.vigencia as vigencia_programada, rpf.valor as meta_vigencia,
         av.vigencia, av.mes, av.avance_fisico
  from regalias_programacionfisicaregalias rpf
  left join avances av on av.indicador_programado_id = rpf.indicador_programado_id
                      and av.vigencia_programada = rpf.vigencia
  union all
  -- los avances sobre una vigencia que ya no esta programada para su indicador: con la meta vacia
  select av.indicador_programado_id, av.vigencia_programada, null, av.vigencia, av.mes, av.avance_fisico
  from avances av
  where not exists (select 1 from regalias_programacionfisicaregalias rpv
                    where rpv.indicador_programado_id = av.indicador_programado_id
                      and rpv.vigencia = av.vigencia_programada)
)
select
  rp.bpin                                                    as "BPIN",
  sd.nombre                                                  as "Entidad o Secretaría",
  ree.nombre                                                 as "Entidad Ejecutora",
  rp.nombre                                                  as "Nombre del Proyecto",
  spc.codigo                                                 as "Código Producto",
  spc.nombre                                                 as "Producto",
  smt.nombre                                                 as "UMP",
  sic.codigo                                                 as "Código Indicador",
  sic.nombre                                                 as "Indicador",
  sun.nombre                                                 as "UMI",
  case when sic.principal then 'Principal' else 'Secundario' end
                                                             as "Tipo de Indicador",
  case when rpi.formulado then 'Sí' else 'No' end            as "Indicador de la Formulación",
  case when rpi.acumula then 'Acumulativo' else 'No acumulativo' end
                                                             as "Tipo de Acumulación",
  -- Las metas PDD del indicador, separadas por comas (varias desde el 10/12/2026)
  (select string_agg(nullif(smi.codigo, ''), ', ' order by smi.codigo)
   from regalias_metapddindicadorregalias rmp
   join siifweb_metaindicador smi on smi.id = rmp.meta_id
   where rmp.indicador_programado_id = rpi.id)                 as "Código Meta PDD",
  f.vigencia_programada                                      as "Vigencia Programada",
  f.meta_vigencia                                            as "Meta Vigencia",
  f.vigencia                                                 as "Vigencia Reportada",
  case f.mes when 1 then 'Enero' when 2 then 'Febrero' when 3 then 'Marzo' when 4 then 'Abril'
             when 5 then 'Mayo' when 6 then 'Junio' when 7 then 'Julio' when 8 then 'Agosto'
             when 9 then 'Septiembre' when 10 then 'Octubre' when 11 then 'Noviembre'
             when 12 then 'Diciembre' end                    as "Mes Reportado",
  f.mes                                                      as "Número Mes Reportado",
  f.avance_fisico                                            as "Avance Ejecutado",
  rcl.nombre                                                 as "Clasificación"
from filas f
join regalias_programacionindicadorregalias rpi on rpi.id = f.indicador_programado_id
join regalias_proyectoregalias rp on rp.id = rpi.proyecto_id
join regalias_clasificacionregalias rcl on rcl.id = rp.clasificacion_id
join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
left join siifweb_productocatalogo spc on spc.id = sic.producto_id
left join siifweb_medidoatravesde smt on smt.id = spc.medido_a_traves_de_id
left join siifweb_unidadmedida sun on sun.id = sic.unidad_medida_id
left join siifweb_dependenciaresponsable sd on sd.id = rp.dependencia_id
left join regalias_entidadejecutora ree on ree.id = rp.entidad_ejecutora_id
where rcl.codigo in ('departamento', 'descentralizada', 'municipio')
order by rp.bpin, coalesce(spc.codigo, ''), sic.codigo, f.vigencia_programada, coalesce(f.vigencia, 0),
         coalesce(f.mes, 0)
