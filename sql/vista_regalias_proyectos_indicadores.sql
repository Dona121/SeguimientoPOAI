-- ============================================================================================
-- VISTA reportes.regalias_proyectos_indicadores: cada proyecto de regalias con sus indicadores, para Excel
-- ============================================================================================
-- Pedido del usuario (7/12/2026): una fila por proyecto, con lo fisico del proyecto en pocas columnas:
-- - Municipios (pedido del usuario, 11/12/2026): los del proyecto, separados por coma y espacio y por nombre,
--   como MUNICIPIOS en las vistas de la matriz. Vacio si no tiene.
-- - Productos: los productos de los indicadores del proyecto, uno por linea y sin repetir:
--   "2402041: Vía terciaria mejorada".
-- - Indicadores: uno por linea, con la meta PDD elegida en la pestana Fisica (su codigo y el indicador MGA
--   de la meta), si es principal, si acumula y la meta total:
--   "240204100: Vía terciaria mejorada - Meta PDD: MT047 (240204100: Vía terciaria mejorada) - Principal -
--   Acumulativo - Meta total: 20". Sin meta: "Sin meta PDD" en su lugar. Desde el 8/12/2026 lleva despues de
--   Principal o Secundario si el proyecto se formulo con el indicador: "Formulado" o "No formulado" (se agrego
--   aparte).
-- - Coincidencia de codigos entre el indicador MGA del proyecto y el indicador MGA de su meta PDD, en cuatro
--   columnas (pedido del usuario, 7/12/2026): cuantos coinciden y cuales ("240204100: Vía terciaria mejorada -
--   MT047"), cuantos no coinciden y cuales, con el indicador de la meta ("019905501: Archivos gestionados -
--   MT040 (220101200: Documentos ...)"). Solo cuentan los indicadores con meta PDD: los demas no se pueden
--   comparar (salen con "Sin meta PDD" en Indicadores).
-- - Desde el 10/12/2026 un indicador puede tener varias metas PDD: en Indicadores van todas, separadas por comas
--   ("Metas PDD: MT047 (...), MT050 (...)"), y la coincidencia se cuenta por cada par indicador - meta: un
--   indicador con dos metas cuenta dos veces, y puede coincidir con una y no con la otra.
-- - Programación de los Indicadores: una linea por indicador y vigencia: "240204100 - 2025: 8".
-- - Avance de los Indicadores: una linea por avance reportado: "240204100 - 2026 - Marzo: 3". Si el avance
--   es sobre lo programado en otra vigencia, la lleva entre parentesis: "240204100 - 2026 - Marzo
--   (programada 2025): 3"; sin ella dos avances del mismo mes se confundirian.
-- - Tiene Evidencias: true si algun seguimiento fisico del proyecto tiene una evidencia cargada.
-- - Enlaces de las Evidencias (pedido del usuario, 7/12/2026, con el bucket "media" ya publico): una linea por
--   evidencia, vigencia - mes del seguimiento - nombre con que se cargo: enlace publico del bucket
--   ("2026 - Marzo - informe.pdf: https://.../object/public/media/regalias/evidencias/..."). El archivo se
--   guarda con un nombre de letras, numeros, punto, guion y guion bajo (siifweb.almacenamiento), asi que el
--   enlace no necesita codificarse. Si cambia el bucket o el proyecto de Supabase (config/settings.py), cambia
--   el enlace: la prueba test_vistas_regalias.py lo compara con settings.
-- - Los numeros van sin ceros de mas (trim_scale) y sin redondear.
-- - Los proyectos de las tres hojas de la matriz, en todos los estados, como los reportes de regalias.
-- - Para compararla con el aplicativo en la sqlite local hay que darle a sqlite chr y trim_scale (son de
--   Postgres); el resto corre igual en los dos.
--
-- CREARLA O ACTUALIZARLA: ver sql/README.md, seccion 'Vistas de los reportes de regalias' (lleva el grant
-- select para reporte_excel). La prueba regalias/tests/test_vistas_regalias.py amarra sus columnas.
--
-- OJO CON LAS MIGRACIONES: si una migracion cambia o borra una columna que usa esta vista, el migrate de
-- Railway falla. Antes de subirla: borrar la vista, subir y volver a crearla.
-- ============================================================================================
with
productos as (                               -- codigo: producto, sin repetir
  select x.proyecto_id, string_agg(concat(x.codigo, ': ', x.nombre), chr(10) order by x.codigo) as texto
  from (select distinct rpi.proyecto_id, spc.codigo, spc.nombre
        from regalias_programacionindicadorregalias rpi
        join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
        join siifweb_productocatalogo spc on spc.id = sic.producto_id) x
  group by x.proyecto_id
),
pares as (                                   -- cada indicador con cada una de sus metas PDD; coincide: 1 o 0
  select rpi.id as programado, rpi.proyecto_id, spc.codigo as producto, sic.codigo, sic.nombre,
         coalesce(nullif(smi.codigo, ''), 'sin código') as meta,
         concat(mga.codigo, ': ', mga.descripcion) as indicador_meta,
         case when trim(coalesce(mga.codigo, '')) = trim(sic.codigo) then 1 else 0 end as coincide
  from regalias_programacionindicadorregalias rpi
  join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
  join siifweb_productocatalogo spc on spc.id = sic.producto_id
  join regalias_metapddindicadorregalias rmp on rmp.indicador_programado_id = rpi.id
  join siifweb_metaindicador smi on smi.id = rmp.meta_id
  left join siifweb_indicadormga mga on mga.id = smi.indicador_mga_id
),
metas_del_indicador as (                     -- "MT047 (240204100: Vía terciaria mejorada), MT050 (...)"
  select p.programado, count(*) as n,
         string_agg(concat(p.meta, ' (', p.indicador_meta, ')'), ', ' order by p.meta) as texto
  from pares p
  group by p.programado
),
listado as (                                 -- cada indicador con sus metas PDD (nulas si no tiene)
  select rpi.proyecto_id, spc.codigo as producto, sic.codigo, sic.nombre, sic.principal, rpi.formulado, rpi.acumula,
         rpi.meta_total, mdi.n as metas, mdi.texto as texto_metas
  from regalias_programacionindicadorregalias rpi
  join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
  join siifweb_productocatalogo spc on spc.id = sic.producto_id
  left join metas_del_indicador mdi on mdi.programado = rpi.id
),
indicadores as (                             -- los indicadores con sus metas PDD
  select l.proyecto_id,
         string_agg(concat(l.codigo, ': ', l.nombre, ' - ',
                           case when l.metas is null then 'Sin meta PDD'
                                when l.metas = 1 then concat('Meta PDD: ', l.texto_metas)
                                else concat('Metas PDD: ', l.texto_metas) end,
                           ' - ', case when l.principal then 'Principal' else 'Secundario' end,
                           ' - ', case when l.formulado then 'Formulado' else 'No formulado' end,
                           ' - ', case when l.acumula then 'Acumulativo' else 'No acumulativo' end,
                           ' - Meta total: ', trim_scale(l.meta_total)), chr(10)
                    order by l.producto, l.codigo) as texto
  from listado l
  group by l.proyecto_id
),
coincidencias as (                           -- cuales pares indicador - meta coinciden y cuales no
  select p.proyecto_id,
         sum(case when p.coincide = 1 then 1 else 0 end) as coinciden,
         string_agg(case when p.coincide = 1 then concat(p.codigo, ': ', p.nombre, ' - ', p.meta) end, chr(10)
                    order by p.producto, p.codigo, p.meta) as cuales_coinciden,
         sum(case when p.coincide = 0 then 1 else 0 end) as no_coinciden,
         string_agg(case when p.coincide = 0
                         then concat(p.codigo, ': ', p.nombre, ' - ', p.meta, ' (', p.indicador_meta, ')') end, chr(10)
                    order by p.producto, p.codigo, p.meta) as cuales_no_coinciden
  from pares p
  group by p.proyecto_id
),
programacion as (                            -- indicador - vigencia: meta de la vigencia
  select rpi.proyecto_id,
         string_agg(concat(sic.codigo, ' - ', rpf.vigencia, ': ', trim_scale(rpf.valor)), chr(10)
                    order by sic.codigo, rpf.vigencia) as texto
  from regalias_programacionfisicaregalias rpf
  join regalias_programacionindicadorregalias rpi on rpi.id = rpf.indicador_programado_id
  join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
  group by rpi.proyecto_id
),
avances as (                                 -- indicador - vigencia - mes (programada): avance
  select rsf.proyecto_id,
         string_agg(concat(sic.codigo, ' - ', rsf.vigencia, ' - ',
                           case rsf.mes when 1 then 'Enero' when 2 then 'Febrero' when 3 then 'Marzo'
                                        when 4 then 'Abril' when 5 then 'Mayo' when 6 then 'Junio'
                                        when 7 then 'Julio' when 8 then 'Agosto' when 9 then 'Septiembre'
                                        when 10 then 'Octubre' when 11 then 'Noviembre' when 12 then 'Diciembre' end,
                           case when rsf.vigencia_programada <> rsf.vigencia
                                then concat(' (programada ', rsf.vigencia_programada, ')') else '' end,
                           ': ', trim_scale(rai.avance_fisico)), chr(10)
                    order by sic.codigo, rsf.vigencia, rsf.mes, rsf.vigencia_programada) as texto
  from regalias_avanceindicadorregalias rai
  join regalias_seguimientofisicoregalias rsf on rsf.id = rai.seguimiento_id
  join regalias_programacionindicadorregalias rpa on rpa.id = rai.indicador_programado_id
  join siifweb_indicadorcatalogo sic on sic.id = rpa.indicador_id
  group by rsf.proyecto_id
),
evidencias as (                              -- vigencia - mes - archivo: enlace publico del bucket
  select rse.proyecto_id,
         string_agg(concat(rse.vigencia, ' - ',
                           case rse.mes when 1 then 'Enero' when 2 then 'Febrero' when 3 then 'Marzo'
                                        when 4 then 'Abril' when 5 then 'Mayo' when 6 then 'Junio'
                                        when 7 then 'Julio' when 8 then 'Agosto' when 9 then 'Septiembre'
                                        when 10 then 'Octubre' when 11 then 'Noviembre' when 12 then 'Diciembre' end,
                           ' - ', rev.nombre_archivo, ': ',
                           'https://bhfkybfkgxerzvpatdkg.supabase.co/storage/v1/object/public/media/', rev.evidencia), chr(10)
                    order by rse.vigencia, rse.mes, rse.vigencia_programada, rev.id) as texto
  from regalias_evidenciaseguimientoregalias rev
  join regalias_seguimientofisicoregalias rse on rse.id = rev.seguimiento_id
  group by rse.proyecto_id
)
select
  rp.bpin                                                    as "BPIN",
  rp.nombre                                                  as "Nombre del Proyecto",
  sd.nombre                                                  as "Entidad o Secretaría",
  ree.nombre                                                 as "Entidad Ejecutora",
  (select string_agg(smu.nombre, ', ' order by smu.nombre)
   from regalias_proyectoregalias_municipios rpm
   join siifweb_municipio smu on smu.id = rpm.municipio_id
   where rpm.proyectoregalias_id = rp.id)                    as "Municipios",
  rcl.nombre                                                 as "Clasificación",
  re.nombre                                                  as "Estado del Proyecto",
  rp.avance_fisico                                           as "Avance Físico",
  rp.avance_financiero                                       as "Avance Financiero",
  pro.texto                                                  as "Productos",
  ind.texto                                                  as "Indicadores",
  coalesce(coi.coinciden, 0)                                 as "Cuántos Coinciden MGA - PDD",
  coi.cuales_coinciden                                       as "Cuáles Coinciden MGA - PDD",
  coalesce(coi.no_coinciden, 0)                              as "Cuántos No Coinciden MGA - PDD",
  coi.cuales_no_coinciden                                    as "Cuáles No Coinciden MGA - PDD",
  prg.texto                                                  as "Programación de los Indicadores",
  ava.texto                                                  as "Avance de los Indicadores",
  exists (select 1
          from regalias_evidenciaseguimientoregalias rev
          join regalias_seguimientofisicoregalias rse on rse.id = rev.seguimiento_id
          where rse.proyecto_id = rp.id)                     as "Tiene Evidencias",
  evi.texto                                                  as "Enlaces de las Evidencias"
from regalias_proyectoregalias rp
join regalias_clasificacionregalias rcl on rcl.id = rp.clasificacion_id
left join regalias_estadoproyectoregalias re on re.id = rp.estado_id
left join siifweb_dependenciaresponsable sd on sd.id = rp.dependencia_id
left join regalias_entidadejecutora ree on ree.id = rp.entidad_ejecutora_id
left join productos pro on pro.proyecto_id = rp.id
left join indicadores ind on ind.proyecto_id = rp.id
left join coincidencias coi on coi.proyecto_id = rp.id
left join programacion prg on prg.proyecto_id = rp.id
left join avances ava on ava.proyecto_id = rp.id
left join evidencias evi on evi.proyecto_id = rp.id
where rcl.codigo in ('departamento', 'descentralizada', 'municipio')
order by rp.bpin
