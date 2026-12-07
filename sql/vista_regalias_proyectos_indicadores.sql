-- ============================================================================================
-- VISTA reportes.regalias_proyectos_indicadores: cada proyecto de regalias con sus indicadores, para Excel
-- ============================================================================================
-- Pedido del usuario (7/12/2026): una fila por proyecto, con lo fisico del proyecto en pocas columnas:
-- - Productos: los productos de los indicadores del proyecto, uno por linea y sin repetir:
--   "2402041: Vía terciaria mejorada".
-- - Indicadores: uno por linea, con la meta PDD elegida en la pestana Fisica (su codigo y el indicador MGA
--   de la meta), si es principal, si acumula y la meta total:
--   "240204100: Vía terciaria mejorada - Meta PDD: MT047 (240204100: Vía terciaria mejorada) - Principal -
--   Acumulativo - Meta total: 20". Sin meta: "Sin meta PDD" en su lugar.
-- - Coincidencia indicadores MGA - PDD: "No" si algun indicador tiene una meta PDD cuyo indicador MGA tiene
--   otro codigo; "Sí" si todos los que tienen meta coinciden; "Sin meta PDD" si ninguno tiene meta.
-- - Programación de los Indicadores: una linea por indicador y vigencia: "240204100 - 2025: 8".
-- - Avance de los Indicadores: una linea por avance reportado: "240204100 - 2026 - Marzo: 3". Si el avance
--   es sobre lo programado en otra vigencia, la lleva entre parentesis: "240204100 - 2026 - Marzo
--   (programada 2025): 3"; sin ella dos avances del mismo mes se confundirian.
-- - Tiene Evidencias: true si algun seguimiento fisico del proyecto tiene una evidencia cargada.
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
indicadores as (                             -- el indicador con su meta PDD, y si coinciden los codigos
  select rpi.proyecto_id,
         string_agg(concat(sic.codigo, ': ', sic.nombre, ' - ',
                           case when smi.id is null then 'Sin meta PDD'
                                else concat('Meta PDD: ', coalesce(nullif(smi.codigo, ''), 'sin código'),
                                            ' (', mga.codigo, ': ', mga.descripcion, ')') end,
                           ' - ', case when sic.principal then 'Principal' else 'Secundario' end,
                           ' - ', case when rpi.acumula then 'Acumulativo' else 'No acumulativo' end,
                           ' - Meta total: ', trim_scale(rpi.meta_total)), chr(10)
                    order by spc.codigo, sic.codigo) as texto,
         case when count(rpi.meta_pdd_id) = 0 then 'Sin meta PDD'
              when sum(case when smi.id is not null
                             and trim(coalesce(mga.codigo, '')) <> trim(sic.codigo) then 1 else 0 end) > 0 then 'No'
              else 'Sí' end as coincidencia
  from regalias_programacionindicadorregalias rpi
  join siifweb_indicadorcatalogo sic on sic.id = rpi.indicador_id
  join siifweb_productocatalogo spc on spc.id = sic.producto_id
  left join siifweb_metaindicador smi on smi.id = rpi.meta_pdd_id
  left join siifweb_indicadormga mga on mga.id = smi.indicador_mga_id
  group by rpi.proyecto_id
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
)
select
  rp.bpin                                                    as "BPIN",
  rp.nombre                                                  as "Nombre del Proyecto",
  sd.nombre                                                  as "Entidad o Secretaría",
  ree.nombre                                                 as "Entidad Ejecutora",
  rcl.nombre                                                 as "Clasificación",
  re.nombre                                                  as "Estado del Proyecto",
  rp.avance_fisico                                           as "Avance Físico",
  rp.avance_financiero                                       as "Avance Financiero",
  pro.texto                                                  as "Productos",
  ind.texto                                                  as "Indicadores",
  coalesce(ind.coincidencia, 'Sin meta PDD')                 as "Coincidencia indicadores MGA - PDD",
  prg.texto                                                  as "Programación de los Indicadores",
  ava.texto                                                  as "Avance de los Indicadores",
  exists (select 1
          from regalias_evidenciaseguimientoregalias rev
          join regalias_seguimientofisicoregalias rse on rse.id = rev.seguimiento_id
          where rse.proyecto_id = rp.id)                     as "Tiene Evidencias"
from regalias_proyectoregalias rp
join regalias_clasificacionregalias rcl on rcl.id = rp.clasificacion_id
left join regalias_estadoproyectoregalias re on re.id = rp.estado_id
left join siifweb_dependenciaresponsable sd on sd.id = rp.dependencia_id
left join regalias_entidadejecutora ree on ree.id = rp.entidad_ejecutora_id
left join productos pro on pro.proyecto_id = rp.id
left join indicadores ind on ind.proyecto_id = rp.id
left join programacion prg on prg.proyecto_id = rp.id
left join avances ava on ava.proyecto_id = rp.id
where rcl.codigo in ('departamento', 'descentralizada', 'municipio')
order by rp.bpin
