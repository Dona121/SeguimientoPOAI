-- ============================================================================================
-- VISTA reportes.regalias_indicadores: los indicadores programados de regalias, para Excel (ODBC)
-- ============================================================================================
-- Pedido del usuario (7/12/2026): el reporte "Indicadores proyectos regalias" de la pagina Reportes
-- (seguimiento_poai/regalias/reporte_indicadores.py) como vista, con las mismas columnas en el mismo orden:
-- - Una fila por indicador programado de cada proyecto, por producto e indicador; el proyecto sin
--   indicadores sale en una fila con sus datos y el resto vacio.
-- - Los proyectos de las tres hojas de la matriz (departamento, descentralizadas, municipios), todos los
--   estados, como el reporte. Al final va "Clasificación" (el reporte la tiene como filtro): sirve para
--   separar las hojas en Excel.
-- - Codigo Meta PDD: la meta del plan elegida para el indicador en la pestana Fisica (vacio si no tiene).
-- - Indicador de la Formulación (8/12/2026): Sí si el proyecto se formulo con el indicador; No si se agrego aparte.
-- - Municipios (11/12/2026): los del proyecto, separados por coma y espacio y por nombre, como MUNICIPIOS en las
--   vistas de la matriz. Vacio si no tiene.
-- - Escrita para que corra igual en Postgres y en sqlite (sin funciones propias de Postgres): asi se
--   compara con el reporte en la base local.
--
-- CREARLA O ACTUALIZARLA: ver sql/README.md, seccion 'Vistas de regalias' (lleva el grant select para
-- reporte_excel). La prueba regalias/tests/test_vistas_regalias.py avisa si las columnas del reporte
-- cambian y este archivo no.
--
-- OJO CON LAS MIGRACIONES: si una migracion cambia o borra una columna que usa esta vista, el migrate de
-- Railway falla. Antes de subirla: borrar la vista, subir y volver a crearla.
-- ============================================================================================
select
  rp.bpin                                                    as "BPIN",
  rp.nombre                                                  as "Nombre del Proyecto",
  sd.nombre                                                  as "Entidad o Secretaría",
  ree.nombre                                                 as "Entidad Ejecutora",
  (select string_agg(smu.nombre, ', ' order by smu.nombre)
   from regalias_proyectoregalias_municipios rpm
   join siifweb_municipio smu on smu.id = rpm.municipio_id
   where rpm.proyectoregalias_id = rp.id)                    as "Municipios",
  spc.codigo                                                 as "Código Producto",
  spc.nombre                                                 as "Producto",
  sic.codigo                                                 as "Código Indicador",
  sic.nombre                                                 as "Indicador",
  case when rpi.id is null then null when sic.principal then 'Sí' else 'No' end
                                                             as "Indicador Principal",
  case when rpi.id is null then null when rpi.formulado then 'Sí' else 'No' end
                                                             as "Indicador de la Formulación",
  case when rpi.id is null then null when rpi.acumula then 'Acumulativo' else 'No acumulativo' end
                                                             as "Tipo de Acumulación",
  -- Las metas PDD del indicador, separadas por comas (varias desde el 10/12/2026)
  (select string_agg(nullif(smi.codigo, ''), ', ' order by smi.codigo)
   from regalias_metapddindicadorregalias rmp
   join siifweb_metaindicador smi on smi.id = rmp.meta_id
   where rmp.indicador_programado_id = rpi.id)                 as "Código Meta PDD",
  rpi.meta_total                                             as "Meta Total del Indicador",
  rcl.nombre                                                 as "Clasificación"
from regalias_proyectoregalias rp
join regalias_clasificacionregalias rcl on rcl.id = rp.clasificacion_id
left join siifweb_dependenciaresponsable sd on sd.id = rp.dependencia_id
left join regalias_entidadejecutora ree on ree.id = rp.entidad_ejecutora_id
left join regalias_programacionindicadorregalias rpi on rpi.proyecto_id = rp.id
left join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
left join siifweb_productocatalogo spc on spc.id = sic.producto_id
where rcl.codigo in ('departamento', 'descentralizada', 'municipio')
order by rp.bpin, spc.codigo, sic.codigo
