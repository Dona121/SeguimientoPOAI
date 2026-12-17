# Pendientes de la revision de codigo del 5 de diciembre de 2026

La revision encontro 34 puntos. El usuario eligio cuales corregir; quedaron hechos en los commits `52989f0`
(1 a 4), `872ecb6` (5, 6, 11, 12, 15, 18 a 20, 22, 23, 25, 26, 28, 30 a 32, 34), `81bb847` (10, 24, 27, 29) y
`abc001e` (se deshizo el 31). El 6/12/2026 se verifico cada punto hecho contra el codigo y sus pruebas, en la
sqlite local: todos siguen resueltos. En esa verificacion el 26 estaba incompleto (convocatorias usaba
`_agregar_o_quitar` y `_orden_de_fuente` de `siifweb.programacion_financiera`) y se completo (CAMBIOS §73).

Este documento recoge lo que no se eligio y lo que quedo abierto. Las lineas citadas son las del 6/12/2026.

## Puntos que no se eligieron

Siguen en el codigo tal como se reportaron.

| Punto | Nivel | Que pasa | Donde | Como se corregiria |
|---|---|---|---|---|
| 7 | Medio | Las evidencias del seguimiento fisico y los soportes del proyecto aceptan cualquier tipo y tamaño de archivo. `FILE_UPLOAD_MAX_MEMORY_SIZE` solo decide si el archivo pasa por memoria o por disco; no limita el tamaño. | `regalias/models.py:653`, `siifweb/models.py:311`, `config/settings.py:282-283` | Validadores de extension (`FileExtensionValidator`) y de tamaño en los campos. Las extensiones y el tope los decide el usuario. |
| 8 | Bajo | Los Excel subidos se leen con openpyxl sin `defusedxml`. Un archivo armado a proposito puede agotar la memoria; solo lo sube alguien con sesion. | dependencias | Agregar `defusedxml` a las dependencias del `pyproject.toml` de la raiz (no al de `seguimiento_poai`, ver §72). openpyxl lo usa solo si esta instalado. |
| 9 | Bajo | `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` aceptan cualquier aplicacion de Railway, no solo la del proyecto. | `config/settings.py:57-58` | Tomar el dominio exacto de una variable de entorno (Railway publica `RAILWAY_PUBLIC_DOMAIN`). |
| 13 | Medio | Las cargas de reportes (accion `procesar_cargas`) corren dentro de la solicitud web, con el limite de 120 s de gunicorn. Una carga larga ocupa un hilo y, si pasa el limite, se corta y se deshace. | `siifweb/admin.py:293`, `railway.toml` (`--timeout 120`) | Correrlas fuera de la solicitud (un proceso aparte o una cola) o subir el limite. Requiere decidir con el usuario. |
| 14 | Medio | Las conexiones a la base duran 600 s sin revision de salud. Si el pooler de Supabase cierra una conexion inactiva, la primera consulta siguiente falla. | `config/settings.py:201` | `conn_health_checks=True` en `dj_database_url.parse`. |
| 16 | Bajo | La lista de Proyectos calcula sus subconsultas para todos los proyectos antes de paginar, porque ordena por obligado. Los Excel se arman completos en memoria. | `siifweb/admin.py:670` (`get_queryset`) | Hoy no pesa (0,1 a 0,3 s). Vigilar si crecen los datos. |
| 17 | Medio | Unas 27 etiquetas visibles no llevan tilde ("Codigo", "Numero", "Descripcion", "Clasificacion", "Programacion de proyectos", "Observacion", "Ficha de ejecucion"), mezcladas con otras que si la llevan. | p. ej. `siifweb/models.py:71, 94, 146, 222, 331` | Corregir los textos. Cambiar `verbose_name` genera migraciones (`AlterField`) sin cambios en la base. |
| 21 | Bajo | El aviso "Hay cambios sin guardar: al guardar se borran N valores" de la programacion de regalias cuenta uno de mas al quitar un indicador que ya tenia vigencias guardadas. | `regalias/programacion.py:190` | Contar como en `siifweb/programacion_financiera.py:307`, con una prueba del caso. |
| 33 | Bajo | Si se borra un seguimiento o un proyecto de regalias, sus evidencias se borran en cascada y los archivos quedan guardados sin registro. | `regalias/models.py:584, 650` | Borrar el archivo al borrar la evidencia (senal `post_delete`) o impedir el borrado mientras tenga evidencias. Ver la regla de no borrar en cascada datos que el equipo digito. |

## Lo que quedo abierto de los puntos hechos

- **31, deshecho.** Las dependencias de produccion van en el `pyproject.toml` de la raiz: el builder de
  Railway (nixpacks) lee ese archivo para instalar PostgreSQL cuando ve `psycopg2`. No volver a moverlas
  (CAMBIOS §72).
- **11, pregunta sin responder.** La pestaña Fisica de la programacion de regalias ya pide los permisos de
  agregar, cambiar y borrar "Indicador programado" para guardar. Falta que el usuario diga si tambien debe
  pedir el de ver para mostrarse.
- **10, segundo paso.** La CSP esta en modo solo reporte y el HSTS en un dia. Pasar la CSP a obligatoria
  despues de revisar los avisos del log de produccion, y subir el HSTS a un año con la variable
  `SECURE_HSTS_SECONDS` en Railway.

## Revision que no se hizo

La pasada de correccion linea por linea solo cubrio los commits de la rama `regalias-seguimiento-fisico`.
Las cargas de SIIFWEB y el CUIPO no tuvieron esa revision.

## CUIPO: decisiones de la revision del 17 de diciembre de 2026

Cambian una regla del negocio o estan fuera del modulo, y por eso no se tocaron. En orden de importancia:

1. Resuelto (CAMBIOS 115): se puede cargar otro corte con las mismas fechas.
2. Resuelto (CAMBIOS 115): marcar como enviada repite la validacion.
3. Resuelto (CAMBIOS 115): aviso y accion para el tercero que no es el de su regla.
4. Una distribucion enviada se puede borrar con el permiso de borrado, y no puede volver a borrador.
5. El plano de un corte ya enviado se revisa con las listas vigentes: si un codigo usado queda inactivo, no se descarga.
6. La hoja `Conceptos_CPC` sin codigos se importa sin avisar, y la precarga pone CPC 0 en todo.
7. Un rubro se puede homologar a un concepto de nivel "S", que solo agrupa, y el plano sale sin avisar.
8. Fuera del modulo: en SIIFWEB - Fuentes, "Homologado" no mira si la fuente CUIPO esta activa; el buscador de "Recurso
   SIIFWEB" no tiene orden; y subir un archivo con el almacenamiento caido da error 500 en todas las cargas.

## Programacion fisica de SIIFWEB (17 de diciembre de 2026)

- Actualizar en Supabase la vista `reportes.seguimiento_proyectos` (`sql/vista_seguimiento_proyectos.sql`).
- Despues de eso, quitar con una migracion las columnas `proyecto_id` e `indicador_id` de
  `siifweb_programacionfisica`, que en Postgres quedaron sin uso (`siifweb.0044`).
- Decidir que roles ven y diligencian la programacion y el seguimiento fisico de SIIFWEB.
