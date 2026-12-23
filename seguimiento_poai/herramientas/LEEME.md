# Herramientas

Scripts para correr a mano desde la carpeta de la app (`seguimiento_poai`), no son parte de la aplicacion.
Hasta el 5/12/2026 estaban sueltos junto a `manage.py` (revision de codigo).

```
uv run python herramientas/prueba_admin_unfold.py
```

- `prueba_admin.py`: sube un xlsx en el formulario de cargas y lo procesa con la accion.
- `prueba_admin_unfold.py`: abre todas las paginas del admin y revisa que los inlines traigan datos.
- `prueba_flujo_equipo.py`: el flujo de trabajo del equipo.
- `prueba_secop.py`: carga el consolidado de SECOP II y compara las cifras con el archivo.
- `prueba_tablero.py`: compara el tablero contra la base, rango por rango.
- `cargar_todo.py`: carga las vigencias faltantes en el orden que exigen las llaves.
- `compilar_traducciones.py`: compila `locale/es/LC_MESSAGES/django.po` (los textos de unfold en español). Se corre
  al cambiar ese archivo, como dice su encabezado.
- `registrar_municipios_dane.py` (6/12/2026, se corre una vez en cada base): registra los municipios de
  otros departamentos con su departamento de la DIVIPOLA y los vincula a los 35 proyectos de regalias que
  los traian en la matriz. Sin `--aplicar` solo muestra lo que haria.
- `cargar_programacion_fisica.py` (23/12/2026): carga la programacion fisica de los proyectos de SIIFWEB desde la tabla
  InfoGeneral del reporte. Se puede repetir cuando se registren proyectos nuevos. Sin `--aplicar` solo muestra.
- `agregar_vigencias_ejecucion.py` (23/12/2026): copia el reporte de ejecucion que descarga el PIIP con las columnas
  VigenciaReportada y VigenciaProgramada, que pide su carga. Se corre con cada reporte nuevo, antes de subirlo.

Sin `USAR_PRODUCCION=si` en el entorno, todos van contra la sqlite local (`db.sqlite3`) y los archivos a
`media/`: el .env ya no les pasa las credenciales de produccion (config/settings.py).
