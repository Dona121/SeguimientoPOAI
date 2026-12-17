"""Base de proyectos de regalias.

Reemplaza la "Matriz de Seguimiento y Evaluacion" que hoy arma el aplicativo de Streamlit
de consolidacion. Cada proyecto es una fila por BPIN que se va actualizando: las cargas de
GESPROY escriben los campos que traen y el equipo diligencia el resto en el admin. No se
guarda una copia de la matriz por corte; lo que cambia queda en CambioProyectoRegalias.

Las tres hojas de la matriz (Departamento, Descentralizadas y Municipios) viven en la misma
tabla y se distinguen por la clasificacion. Ver PLAN_REGALIAS_CONSOLIDACION.md.
"""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from siifweb.models import (DependenciaResponsable, EntidadAportante, Fechas, Fuente, IndicadorCatalogo, MetaIndicador,
                            Municipio, SectorMGA, listado_vigencias)


class ClasificacionRegalias(Fechas):
    """Departamento, Descentralizada o Municipio. Los crea la migracion 0002."""
    DEPARTAMENTO = "departamento"
    DESCENTRALIZADA = "descentralizada"
    MUNICIPIO = "municipio"

    codigo = models.CharField(max_length=20, unique=True, verbose_name="Código")
    nombre = models.CharField(max_length=60, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Clasificación"
        verbose_name_plural = "Clasificaciones"
        ordering = ("pk",)

    def __str__(self):
        return self.nombre


class EstadoProyectoRegalias(Fechas):
    """Los estados de GESPROY. Los crean las migraciones 0002 y 0005.

    Los calculos comparan por `codigo`, no por el nombre: el nombre llega de los reportes
    con variantes de espacios y mayusculas.
    """
    SIN_CONTRATAR = "sin_contratar"
    # Aparecio en los reportes de octubre de 2026 (4 proyectos)
    EN_PROCESO_CONTRATACION = "en_proceso_contratacion"
    CONTRATADO_SIN_ACTA = "contratado_sin_acta"
    CONTRATADO_EN_EJECUCION = "contratado_en_ejecucion"
    TERMINADO = "terminado"
    PARA_CIERRE = "para_cierre"
    CERRADO = "cerrado"
    DESAPROBADO = "desaprobado"

    codigo = models.CharField(max_length=30, unique=True, verbose_name="Código")
    nombre = models.CharField(max_length=60, unique=True, verbose_name="Nombre")
    orden = models.PositiveSmallIntegerField(default=0, verbose_name="Orden")

    class Meta:
        verbose_name = "Estado del proyecto"
        verbose_name_plural = "Estados del proyecto"
        ordering = ("orden",)

    def __str__(self):
        return self.nombre


class EntidadEjecutora(Fechas):
    """Quien ejecuta un proyecto de municipios (un municipio, una universidad...).

    Las descentralizadas no van aqui: ya estan en DependenciaResponsable.
    """
    nombre = models.CharField(max_length=255, unique=True, verbose_name="Nombre")
    nit = models.CharField(max_length=30, blank=True, verbose_name="NIT")

    class Meta:
        verbose_name = "Entidad ejecutora"
        verbose_name_plural = "Entidades ejecutoras"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class ResponsableGesproy(Fechas):
    """Quien carga la informacion del proyecto en GESPROY."""
    nombre = models.CharField(max_length=150, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Responsable del cargue en GESPROY"
        verbose_name_plural = "Responsables del cargue en GESPROY"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


def _fecha(nombre):
    return models.DateField(null=True, blank=True, verbose_name=nombre)


def _decimal(nombre, digitos, editable=True):
    """Avances, indices y calificaciones: tres decimales."""
    return models.DecimalField(max_digits=digitos, decimal_places=3, null=True, blank=True,
                               editable=editable, verbose_name=nombre)


def _valor(nombre, editable=True):
    """Pesos: 15 enteros y 5 decimales, como la programacion financiera de SIIFWEB."""
    return models.DecimalField(max_digits=20, decimal_places=5, null=True, blank=True,
                               editable=editable, verbose_name=nombre)


class ProyectoRegalias(Fechas):
    """Un proyecto de regalias, sea del departamento, de una descentralizada o de un municipio.

    Los campos llevan como nombre visible la columna de la matriz. Los calculados
    (editable=False) los pone al dia regalias.calculos al guardar; los valores y las fuentes,
    la programacion financiera.
    """
    clasificacion = models.ForeignKey(ClasificacionRegalias, on_delete=models.PROTECT,
                                      related_name="proyectos", verbose_name="Clasificación")
    bpin = models.CharField(max_length=25, unique=True, verbose_name="BPIN")
    nombre = models.TextField(verbose_name="Nombre del proyecto")
    alcance = models.TextField(blank=True, verbose_name="Alcance del proyecto")
    sector = models.ForeignKey(SectorMGA, on_delete=models.PROTECT, null=True, blank=True,
                               related_name="proyectos_regalias", verbose_name="Sector")
    # Departamento: la secretaria; descentralizadas: la entidad. Municipios usa entidad_ejecutora
    dependencia = models.ForeignKey(DependenciaResponsable, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="proyectos_regalias", verbose_name="Entidad o secretaría")
    entidad_ejecutora = models.ForeignKey(EntidadEjecutora, on_delete=models.PROTECT, null=True, blank=True,
                                          related_name="proyectos", verbose_name="Entidad ejecutora")
    municipios = models.ManyToManyField(Municipio, blank=True, related_name="proyectos_regalias",
                                        verbose_name="Municipios")
    responsables_cargue = models.ManyToManyField(ResponsableGesproy, blank=True, related_name="proyectos",
                                                 verbose_name="Responsables del cargue en GESPROY")

    # Estado y contrato. El estado puede quedar vacio despues de una carga (el reporte puede
    # traer proyectos sin estado), pero el formulario lo exige: blank=False con null=True
    estado = models.ForeignKey(EstadoProyectoRegalias, on_delete=models.PROTECT, null=True, blank=False,
                               related_name="proyectos", verbose_name="Estado del proyecto")
    estado_contrato = models.CharField(max_length=100, blank=True, verbose_name="Estado del contrato")
    tipo_contrato = models.CharField(max_length=150, blank=True, verbose_name="Tipo de contrato")

    # Valores: salen de la programacion financiera (fuentes por clasificacion). Pagos, de CG-proy
    fuentes = models.TextField(blank=True, editable=False, verbose_name="Fuente de financiación")
    valor_sgr = _valor("Valor SGR", editable=False)
    valor_nacion = _valor("Valor Nación", editable=False)
    valor_otros = _valor("Valor otros", editable=False)
    valor_otras_no_suifp = _valor("Valor otras fuentes no SUIFP", editable=False)
    valor_total = _valor("Valor total del proyecto", editable=False)
    valor_pagos = _valor("Valor pagos")
    indicadores_mga = models.TextField(blank=True, editable=False, verbose_name="Indicador de producto MGA")

    # Avance e indices
    avance_fisico = _decimal("Avance físico", 6)
    avance_financiero = _decimal("Avance financiero", 6)
    cpi = _decimal("CPI", 5)
    spi = _decimal("SPI", 5)
    indice_eficiencia_terminacion = _decimal("Índice de eficiencia en la terminación", 6)

    # Fechas
    fecha_migracion_gesproy = _fecha("Fecha de migración a GESPROY")
    fecha_asignacion_recursos = _fecha("Fecha de asignación de recursos")
    fecha_incorporacion_recursos = _fecha("Fecha de incorporación de recursos")
    fecha_aprobacion = _fecha("Fecha de aprobación del proyecto")
    fecha_apertura_primer_proceso = _fecha("Fecha de apertura del primer proceso")
    fecha_suscripcion_principal = _fecha("Fecha de suscripción del contrato principal")
    fecha_suscripcion_primer_contrato = _fecha("Fecha de suscripción del primer contrato")
    fecha_acta_inicio = _fecha("Fecha del acta de inicio")
    fecha_ultimo_pago = _fecha("Última fecha de pago")
    horizonte = _fecha("Horizonte del proyecto")
    fecha_finalizacion = _fecha("Fecha de finalización")
    fecha_para_cierre = _fecha("Fecha en la que pasó a estado para cierre")
    fecha_corte = _fecha("Fecha de corte GESPROY")

    # Seguimiento
    informacion_solicitada = models.TextField(blank=True, verbose_name="Información solicitada")
    informacion_recibida = models.TextField(blank=True, verbose_name="Información recibida")
    fecha_recibo_informacion = _fecha("Fecha de recibo de información")
    control_externalidades = models.PositiveSmallIntegerField(null=True, blank=True,
                                                              verbose_name="Control de externalidades")

    # Calificaciones (0 a 100). La de informacion a tiempo se calcula en Departamento y se
    # digita en las otras clasificaciones
    cal_desempeno_contratacion = _decimal("Calificación desempeño en la contratación", 6)
    cal_calidad_informacion = _decimal("Calificación calidad de la información", 6)
    cal_informacion_a_tiempo = _decimal("Calificación información a tiempo", 6)

    # Calculados (regalias.calculos)
    dias_aprobacion_a_apertura = models.IntegerField(
        null=True, blank=True, editable=False, verbose_name="Días desde la aprobación hasta apertura del primer proceso")
    dias_apertura_a_firma = models.IntegerField(
        null=True, blank=True, editable=False, verbose_name="Días desde la apertura hasta la firma del primer contrato")
    dias_suscripcion_a_acta = models.IntegerField(
        null=True, blank=True, editable=False, verbose_name="Días desde la suscripción hasta el acta de inicio")
    desempeno_cronograma = _decimal("Desempeño en el cronograma", 6, editable=False)
    desempeno_costo = _decimal("Desempeño en el costo", 6, editable=False)
    columna_apoyo = _decimal("Columna apoyo", 6, editable=False)
    brecha_fisico_financiera = _decimal("Brecha físico - financiera", 6, editable=False)
    columna_apoyo_2 = _decimal("Columna apoyo 2", 6, editable=False)
    cal_ejecucion = _decimal("Calificación ejecución del proyecto", 6, editable=False)
    # El "Revisar" que hoy muestra Excel cuando la calificacion de ejecucion no se puede calcular
    ejecucion_revisar = models.BooleanField(default=False, editable=False, verbose_name="Revisar ejecución")

    class Meta:
        verbose_name = "Proyecto de regalías"
        verbose_name_plural = "Proyectos de regalías"
        ordering = ("bpin",)

    def __str__(self):
        return f"{self.bpin} - {self.nombre[:80]}"

    @property
    def identificador(self):
        """Como sale en la ruta del encabezado y en la pestana del navegador. Aqui el BPIN es obligatorio."""
        return self.bpin

    @property
    def codigo_clasificacion(self):
        return self.clasificacion.codigo if self.clasificacion_id else None


# Una entrada del menu por hoja de la matriz. Son proxies: la misma tabla, con su propio
# listado, sus permisos y la clasificacion fija al crear
class ProyectoDepartamento(ProyectoRegalias):
    CLASIFICACION = ClasificacionRegalias.DEPARTAMENTO

    class Meta:
        proxy = True
        verbose_name = "Proyecto del departamento"
        verbose_name_plural = "Proyectos del departamento"


class ProyectoDescentralizada(ProyectoRegalias):
    CLASIFICACION = ClasificacionRegalias.DESCENTRALIZADA

    class Meta:
        proxy = True
        verbose_name = "Proyecto de descentralizada"
        verbose_name_plural = "Proyectos de descentralizadas"


class ProyectoMunicipio(ProyectoRegalias):
    CLASIFICACION = ClasificacionRegalias.MUNICIPIO

    class Meta:
        proxy = True
        verbose_name = "Proyecto de municipio"
        verbose_name_plural = "Proyectos de municipios"


class CargaRegalias(Fechas):
    """Un archivo cargado: la matriz (importacion inicial) o uno de los reportes de GESPROY.

    Se procesa al guardar (regalias.cargas.procesar). Desde el admin el archivo queda en el
    almacenamiento; el comando cargar_regalias procesa un archivo local sin subirlo, por eso
    `archivo` puede quedar vacio y se guarda el nombre original.
    """
    class Tipo(models.TextChoices):
        MATRIZ = "matriz", "Matriz de seguimiento (importación)"
        PROYECTOS = "proyectos", "CG-proy (proyectos)"
        CONTRATOS = "contratos", "CG-cttos (contratos)"
        CARGUE = "cargue", "CG-carga (cargue de información)"

    class Estado(models.TextChoices):
        PENDIENTE = "P", "Pendiente"
        PROCESADO = "OK", "Procesado"
        ERROR = "E", "Con error"

    tipo = models.CharField(max_length=20, choices=Tipo.choices, verbose_name="Tipo")
    archivo = models.FileField(upload_to="regalias/", blank=True, verbose_name="Archivo")
    nombre_archivo = models.CharField(max_length=255, blank=True, verbose_name="Nombre del archivo")
    fecha_descarga = models.DateField(default=timezone.localdate, verbose_name="Fecha de descarga")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="cargas_regalias", verbose_name="Usuario")
    hash = models.CharField(max_length=64, blank=True, verbose_name="Hash del archivo")
    filas = models.IntegerField(default=0, verbose_name="Filas")
    estado = models.CharField(max_length=2, choices=Estado.choices, default=Estado.PENDIENTE, verbose_name="Estado")
    mensaje = models.TextField(blank=True, verbose_name="Mensaje")

    class Meta:
        verbose_name = "Carga de regalías"
        verbose_name_plural = "Cargas de regalías"
        ordering = ("-fecha_creacion", "-pk")

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.fecha_descarga:%d/%m/%Y}"


def _valor_contrato(nombre):
    return models.DecimalField(max_digits=20, decimal_places=5, null=True, blank=True, verbose_name=nombre)


class ContratoRegalias(Fechas):
    """Un contrato de un proyecto, como lo trae CG-cttos.

    No tiene llave propia: los contratos de cada BPIN que viene en CG-cttos se reemplazan por
    las filas del reporte (regalias.cargas.cargar_contratos). Probado con los reportes de mayo
    a noviembre de 2026: GESPROY cambia la fecha de suscripcion de algunos contratos de un mes
    a otro, y un mismo numero puede ser dos contratos del mismo BPIN con la misma fecha
    (CONV-RE-SDED-028-2022). Cualquier llave dejaba contratos sobrantes o perdia uno.
    Los BPIN que no vienen en el reporte (descentralizadas y municipios) conservan los suyos.
    """
    proyecto = models.ForeignKey(ProyectoRegalias, on_delete=models.CASCADE, related_name="contratos",
                                 verbose_name="Proyecto")
    numero = models.CharField(max_length=100, verbose_name="Número del contrato")
    numero_proceso = models.CharField(max_length=100, blank=True, verbose_name="Número del proceso precontractual")
    modalidad = models.CharField(max_length=150, blank=True, verbose_name="Modalidad de contratación")
    tipo = models.CharField(max_length=150, blank=True, verbose_name="Tipo de contrato")
    objeto = models.TextField(blank=True, verbose_name="Objeto")
    estado = models.CharField(max_length=100, blank=True, verbose_name="Estado del contrato")
    valor_total = _valor_contrato("Valor total del contrato")
    valor_en_proyecto = _valor_contrato("Valor del contrato en el proyecto")
    valor_fuentes_sgr = _valor_contrato("Valor total fuentes SGR")
    pago_ejecutado = _valor_contrato("Pago ejecutado")
    nit_contratista = models.CharField(max_length=30, blank=True, verbose_name="NIT del contratista")
    nombre_contratista = models.CharField(max_length=255, blank=True, verbose_name="Contratista")
    fecha_acto_apertura = models.DateField(null=True, blank=True, verbose_name="Fecha del acto de apertura")
    fecha_suscripcion = models.DateField(null=True, blank=True, verbose_name="Fecha de suscripción")
    fecha_inicial = models.DateField(null=True, blank=True, verbose_name="Fecha inicial")
    fecha_final = models.DateField(null=True, blank=True, verbose_name="Fecha final")
    fecha_final_real = models.DateField(null=True, blank=True, verbose_name="Fecha final real")
    fecha_primer_pago = models.DateField(null=True, blank=True, verbose_name="Primera fecha de pago")
    fecha_ultimo_pago = models.DateField(null=True, blank=True, verbose_name="Última fecha de pago")
    # Con decimales: GESPROY trae plazos como 8,27 meses
    plazo = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, verbose_name="Plazo contractual")
    unidad_plazo = models.CharField(max_length=30, blank=True, verbose_name="Unidad del plazo")
    ejecuta_varios_proyectos = models.BooleanField(default=False, verbose_name="Ejecuta varios proyectos")
    es_principal = models.BooleanField(default=False, editable=False, verbose_name="Contrato principal")

    class Meta:
        verbose_name = "Contrato de regalías"
        verbose_name_plural = "Contratos de regalías"
        ordering = ("proyecto__bpin", "fecha_suscripcion", "numero")

    def __str__(self):
        return f"{self.numero} ({self.proyecto.bpin})"


class ComentarioProyectoRegalias(Fechas):
    """Lo que el equipo anota sobre un proyecto, con la logica de ObservacionProyectoSiifweb.

    Solo quien lo escribio lo modifica o lo borra, y solo durante DIAS_EDITABLE dias. Los que
    deja la importacion de la matriz no tienen autor y quedan como registro.
    """
    DIAS_EDITABLE = 5
    proyecto = models.ForeignKey(ProyectoRegalias, on_delete=models.CASCADE, related_name="comentarios",
                                 verbose_name="Proyecto")
    texto = models.TextField(verbose_name="Comentario")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="comentarios_regalias", verbose_name="Usuario")

    class Meta:
        verbose_name = "Comentario del proyecto"
        verbose_name_plural = "Comentarios de los proyectos"
        ordering = ("-fecha_creacion", "-pk")

    def __str__(self):
        return f"{self.proyecto.bpin}: {self.texto[:60]}"

    @property
    def editable_hasta(self):
        return self.fecha_creacion + timedelta(days=self.DIAS_EDITABLE) if self.fecha_creacion else None

    @property
    def editable(self):
        return self.editable_hasta is None or timezone.now() <= self.editable_hasta

    def es_de(self, usuario):
        """Lo escribio ese usuario. Los que no tienen autor nadie los modifica."""
        return self.usuario_id is not None and self.usuario_id == getattr(usuario, "pk", None)


class CambioProyectoRegalias(Fechas):
    """Cada cambio de un campo del proyecto: quien, cuando, de donde y de que a que.

    Lo escribe regalias.servicios para todo lo que guarda un proyecto: el admin, las cargas,
    la importacion, las acciones masivas y la programacion. La fecha es fecha_creacion.
    """
    class Origen(models.TextChoices):
        EDICION = "edicion", "Edición"
        CARGA = "carga", "Carga"
        IMPORTACION = "importacion", "Importación"
        PROGRAMACION = "programacion", "Programación"
        ACCION_MASIVA = "accion_masiva", "Acción masiva"

    proyecto = models.ForeignKey(ProyectoRegalias, on_delete=models.CASCADE, related_name="cambios",
                                 verbose_name="Proyecto")
    campo = models.CharField(max_length=100, verbose_name="Campo")
    valor_anterior = models.TextField(blank=True, verbose_name="Valor anterior")
    valor_nuevo = models.TextField(blank=True, verbose_name="Valor nuevo")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="cambios_regalias", verbose_name="Usuario")
    origen = models.CharField(max_length=20, choices=Origen.choices, verbose_name="Origen")
    carga = models.ForeignKey(CargaRegalias, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="cambios", verbose_name="Carga")

    class Meta:
        verbose_name = "Cambio de un proyecto"
        verbose_name_plural = "Historial de cambios"
        ordering = ("-fecha_creacion", "-pk")

    def __str__(self):
        return f"{self.proyecto.bpin} - {self.campo}"


# ---------- Programacion (fase 6) ----------
# Las fuentes, los valores y el indicador MGA del proyecto salen de aqui (regalias.servicios).
# Solo se escriben desde la pantalla Programacion del proyecto (regalias.programacion), que
# registra en el historial lo que cambia en el proyecto.

# Las fuentes son las de siifweb.Fuente desde el 29/11/2026: un solo listado para SIIFWEB, regalias y
# otras. Las que eran de regalias (FuenteSGR) pasaron alla como tipo "regalias", con su clasificacion.


def _valor_programado(nombre="Valor", **opciones):
    # Como la programacion financiera de SIIFWEB: 20 digitos, 15 enteros y 5 decimales
    return models.DecimalField(max_digits=20, decimal_places=5, verbose_name=nombre, **opciones)


class ProgramacionFinancieraRegalias(Fechas):
    """Cuanto pone cada entidad aportante, de cada fuente, al proyecto en una vigencia. Las entidades
    son el catalogo de SIIFWEB (siifweb.EntidadAportante).

    Sin producto desde el 30/11/2026: el equipo determino que no hace falta. Lo que habia en varios
    productos de la misma fuente se sumo (migracion 0017); en SIIFWEB la financiera sigue por producto."""
    proyecto = models.ForeignKey(ProyectoRegalias, on_delete=models.CASCADE, related_name="programacion_financiera",
                                 verbose_name="Proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia")
    # Vacia solo en lo programado antes de que existiera el campo (27/11/2026): la pantalla no
    # guarda esos valores hasta que se les asigna la entidad
    entidad_aportante = models.ForeignKey(EntidadAportante, on_delete=models.PROTECT, null=True, blank=False,
                                          related_name="programacion_regalias", verbose_name="Entidad aportante")
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="programacion_regalias",
                               verbose_name="Fuente")
    valor = _valor_programado()

    class Meta:
        verbose_name = "Programación financiera de regalías"
        verbose_name_plural = "Programación financiera de regalías"
        ordering = ("proyecto__bpin", "-vigencia", "entidad_aportante__nombre", "fuente__nombre")
        constraints = [models.UniqueConstraint(fields=["proyecto", "vigencia", "entidad_aportante", "fuente"],
                                               name="programacion_financiera_regalias_por_fuente")]

    def __str__(self):
        entidad = self.entidad_aportante or "sin entidad aportante"
        return f"{self.proyecto.bpin} - {self.vigencia} - {entidad} - {self.fuente}: {self.valor}"


class ProgramacionIndicadorRegalias(Fechas):
    """Un indicador del catalogo PIIP en el proyecto, con su meta total y si acumula (pedido del usuario,
    4/12/2026). La programacion fisica reparte esa meta por vigencia y deberia cuadrar con ella:

    - Si acumula, la suma de las vigencias es la meta total (vias: 4 km en 2025 y 6 en 2026, meta 10).
    - Si no acumula, la meta total es el maximo o el promedio de las vigencias; cualquiera de los dos
      cuadra (decision del usuario, 4/12/2026). Por ejemplo, un centro de investigacion fortalecido en
      2023, 2024 y 2025: 1 cada año, meta 1. En la formulacion PIIP de SIIFWEB casi siempre es el maximo
      (51 de 54 indicadores no acumulativos con varias vigencias).

    Lo revisa la pantalla de programacion (regalias.programacion) con el boton Verificar, con todas las
    vigencias juntas; desde el 7/12/2026 no se exige al guardar (pedido del usuario: de proyectos viejos no se
    sabe con exactitud lo programado en vigencias pasadas). Lo que la base si asegura: un indicador una vez por
    proyecto y meta mayor que cero.

    Desde el 7/12/2026 (pedido del usuario) es tambien la base del avance del seguimiento fisico
    (AvanceIndicadorRegalias) y lleva la meta del plan de desarrollo a la que aporta: la homologacion con el
    PDD la hace el equipo a mano, en la pestana Fisica; nada la asigna solo, ni por el codigo del indicador.
    Desde el 10/12/2026 (pedido del usuario) son una o varias metas (metas_pdd): un indicador del proyecto puede
    aportar a mas de una meta del plan. La migracion 0035 paso la que tenia cada uno.

    Desde el 8/12/2026 (pedido del usuario) dice si el proyecto se formulo con el indicador. A veces se ve que el
    proyecto cumple tambien otros indicadores que no quedaron en su formulacion oficial: se agregan con No, para
    que quede claro que no son parte oficial del proyecto. Los que habia al crearse el campo son los de la
    formulacion (decision del usuario): la migracion los deja en Si. De ahi en adelante no se supone: el campo no
    tiene valor por omision y en la pestana Fisica se elige al agregar un indicador."""
    proyecto = models.ForeignKey(ProyectoRegalias, on_delete=models.CASCADE, related_name="indicadores_programados",
                                 verbose_name="Proyecto")
    indicador = models.ForeignKey(IndicadorCatalogo, on_delete=models.PROTECT, related_name="programados_regalias",
                                  verbose_name="Indicador")
    acumula = models.BooleanField(verbose_name="Acumula")
    meta_total = _valor_programado("Meta total")
    # Opcionales mientras se homologa. Por MetaPDDIndicadorRegalias, que protege la meta: una meta del plan con
    # indicadores de regalias no se borra (una relacion varios a varios sin ella borraria el enlace sin avisar)
    metas_pdd = models.ManyToManyField(MetaIndicador, through="MetaPDDIndicadorRegalias", blank=True,
                                       related_name="indicadores_regalias", verbose_name="Metas PDD")
    # Sin valor por omision (pedido del usuario, 8/12/2026): de ahora en adelante el equipo dice cual si y cual no
    formulado = models.BooleanField(verbose_name="El proyecto se formuló con este indicador")

    class Meta:
        verbose_name = "Indicador programado de regalías"
        verbose_name_plural = "Indicadores programados de regalías"
        ordering = ("proyecto__bpin", "indicador__codigo")
        constraints = [
            models.UniqueConstraint(fields=["proyecto", "indicador"], name="indicador_programado_regalias_unico"),
            models.CheckConstraint(condition=models.Q(meta_total__gt=0), name="meta_total_regalias_positiva"),
        ]

    def __str__(self):
        return f"{self.proyecto.bpin} - {self.indicador.codigo}: {self.meta_total}"

    @staticmethod
    def cuadres(acumula, valores):
        """Con que puede cuadrar la meta total: {"suma": x} si acumula; si no, {"maximo": x, "promedio": y}
        de las vigencias con valor (el promedio con los 5 decimales de la meta)."""
        valores = [v for v in valores if v]
        if acumula:
            return {"suma": sum(valores, Decimal(0))}
        if not valores:
            return {"maximo": Decimal(0), "promedio": Decimal(0)}
        return {"maximo": max(valores), "promedio": (sum(valores) / len(valores)).quantize(Decimal("0.00001"))}

    def cuadra(self, valores):
        return self.meta_total in self.cuadres(self.acumula, valores).values()

    def codigos_meta_pdd(self):
        """Los codigos de sus metas PDD, en el orden del plan (MT047, MT050). Con prefetch_related("metas_pdd")
        no consulta la base."""
        return [m.codigo or "" for m in sorted(self.metas_pdd.all(), key=lambda m: (m.codigo or "", m.pk))]


class MetaPDDIndicadorRegalias(Fechas):
    """Una meta del plan de desarrollo a la que aporta un indicador programado (10/12/2026). La elige el equipo en
    la pestana Fisica. Se va con el indicador (CASCADE); la meta no se borra mientras la tenga (PROTECT)."""
    indicador_programado = models.ForeignKey(ProgramacionIndicadorRegalias, on_delete=models.CASCADE,
                                             related_name="metas_pdd_asignadas", verbose_name="Indicador programado")
    meta = models.ForeignKey(MetaIndicador, on_delete=models.PROTECT, related_name="indicadores_regalias_asignados",
                             verbose_name="Meta PDD")

    class Meta:
        verbose_name = "Meta PDD de un indicador programado"
        verbose_name_plural = "Metas PDD de los indicadores programados"
        ordering = ("indicador_programado", "meta__codigo")
        constraints = [models.UniqueConstraint(fields=["indicador_programado", "meta"],
                                               name="meta_pdd_indicador_regalias_unica")]

    def __str__(self):
        return f"{self.indicador_programado} - {self.meta.codigo}"


class ProgramacionFisicaRegalias(Fechas):
    """Lo que el proyecto programa avanzar de un indicador en una vigencia. El proyecto y el indicador
    salen del indicador programado (ProgramacionIndicadorRegalias) desde el 4/12/2026; antes estaban
    aqui. Vacio no se guarda: la pantalla lo borra. El cero si (pedido del usuario, 5/12/2026): marca una vigencia
    que no se programo, pero es una vigencia programada como las demas: se le puede reportar avance (en PIIP hay un
    proyecto con 0 en una vigencia y ejecucion reportada en ella) y sale en la lista, los reportes y las vistas."""
    indicador_programado = models.ForeignKey(ProgramacionIndicadorRegalias, on_delete=models.CASCADE,
                                             related_name="vigencias", verbose_name="Indicador programado")
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia")
    valor = _valor_programado()

    class Meta:
        verbose_name = "Programación física de regalías"
        verbose_name_plural = "Programación física de regalías"
        ordering = ("indicador_programado__proyecto__bpin", "-vigencia", "indicador_programado__indicador__codigo")
        constraints = [
            models.UniqueConstraint(fields=["indicador_programado", "vigencia"],
                                    name="programacion_fisica_regalias_unica"),
            models.CheckConstraint(condition=models.Q(valor__gte=0), name="programacion_fisica_regalias_no_negativa"),
        ]

    def __str__(self):
        return f"{self.proyecto.bpin} - {self.vigencia} - {self.indicador.codigo}: {self.valor}"

    @property
    def proyecto(self):
        return self.indicador_programado.proyecto

    @property
    def indicador(self):
        return self.indicador_programado.indicador


# ---------- Seguimiento fisico (1/12/2026) ----------
# Lo que reporta cada proyecto por mes: el avance de cada indicador frente a su meta de la programacion
# fisica, con las evidencias. Se escribe en la pantalla Seguimiento fisico del proyecto
# (regalias.seguimiento); no toca el avance fisico del proyecto, que sigue llegando con CG-carga.

class Mes(models.IntegerChoices):
    ENERO = 1, "Enero"
    FEBRERO = 2, "Febrero"
    MARZO = 3, "Marzo"
    ABRIL = 4, "Abril"
    MAYO = 5, "Mayo"
    JUNIO = 6, "Junio"
    JULIO = 7, "Julio"
    AGOSTO = 8, "Agosto"
    SEPTIEMBRE = 9, "Septiembre"
    OCTUBRE = 10, "Octubre"
    NOVIEMBRE = 11, "Noviembre"
    DICIEMBRE = 12, "Diciembre"


class PlazoModificacion(Fechas):
    """Hasta cuantos dias despues de creado se puede modificar un reporte (1/12/2026). Como las
    observaciones: solo quien lo hizo, y solo dentro del plazo. Uno por reporte; si falta, son
    DIAS_POR_DEFECTO."""
    DIAS_POR_DEFECTO = 5

    class Reporte(models.TextChoices):
        SEGUIMIENTO_FISICO = "seguimiento_fisico", "Seguimiento físico de regalías"

    reporte = models.CharField(max_length=40, choices=Reporte.choices, unique=True, verbose_name="Reporte")
    dias = models.PositiveSmallIntegerField(default=DIAS_POR_DEFECTO, verbose_name="Días para modificar")

    class Meta:
        verbose_name = "Plazo de modificación"
        verbose_name_plural = "Plazos de modificación"
        ordering = ("reporte",)

    def __str__(self):
        return f"{self.get_reporte_display()}: {self.dias} día{'s' if self.dias != 1 else ''}"

    @classmethod
    def dias_de(cls, reporte):
        plazo = cls.objects.filter(reporte=reporte).first()
        return plazo.dias if plazo else cls.DIAS_POR_DEFECTO


class SeguimientoFisicoRegalias(Fechas):
    """El reporte de un proyecto en un mes de una vigencia (la del reporte), sobre lo programado en una
    vigencia de la programacion fisica (la programada; desde el 1/12/2026, porque un indicador puede
    programarse en varias). El avance va por indicador programado del proyecto (AvanceIndicadorRegalias) y los
    soportes en EvidenciaSeguimientoRegalias.

    En un mes puede haber varios (por ejemplo sobre lo programado en 2025 y en 2026), pero un indicador
    tiene un solo avance por proyecto, vigencia del reporte, mes y vigencia programada (decision del
    usuario, 1/12/2026): lo revisa el formulario (regalias.seguimiento), porque esos datos estan en el
    seguimiento y el indicador en el avance. Solo quien lo reporto lo modifica, durante los dias de su PlazoModificacion."""
    proyecto = models.ForeignKey(ProyectoRegalias, on_delete=models.CASCADE, related_name="seguimientos_fisicos",
                                 verbose_name="Proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia del reporte")
    mes = models.IntegerField(choices=Mes.choices, verbose_name="Mes del reporte")
    # Una de las vigencias de la programacion fisica del proyecto; puede ser anterior a la del reporte
    vigencia_programada = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia programada")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="seguimientos_regalias", verbose_name="Usuario")

    class Meta:
        verbose_name = "Seguimiento físico de regalías"
        verbose_name_plural = "Seguimiento físico de regalías"
        ordering = ("proyecto__bpin", "-vigencia", "-mes", "-vigencia_programada")

    def __str__(self):
        return f"{self.proyecto.bpin} - {self.nombre}"

    @property
    def periodo(self):
        return f"{self.get_mes_display()} {self.vigencia}"

    @property
    def nombre(self):
        """Octubre 2026 (programada 2025): en un mes puede haber varios."""
        return f"{self.periodo} (programada {self.vigencia_programada})"

    def es_de(self, usuario):
        """Lo reporto ese usuario. Los que no tienen usuario nadie los modifica."""
        return self.usuario_id is not None and self.usuario_id == getattr(usuario, "pk", None)

    def modificable_hasta(self, dias):
        return self.fecha_creacion + timedelta(days=dias)


class AvanceIndicadorRegalias(Fechas):
    """El avance fisico de un indicador en un seguimiento, en la unidad del indicador. Acumulado en la
    vigencia (decision del usuario, 1/12/2026): se compara directo con la meta de la programacion fisica
    de esa vigencia. Solo los indicadores programados en la vigencia del seguimiento, y no todos cada
    mes: un indicador puede no reportarse en un mes.

    Dos llaves (decision del usuario, 7/12/2026): el seguimiento dice el proyecto y el periodo (vigencia y
    mes del reporte, vigencia programada); el indicador programado, en que indicador del listado del
    proyecto se reporta. Antes la segunda iba al catalogo PIIP y nada amarraba el avance al listado.
    La programacion por vigencia y el avance siguen sin llave entre ellos: la programacion se puede
    cambiar libremente, y un avance cuya vigencia programada ya no tiene meta sale sin meta. Lo que no se
    puede es quitar del listado un indicador con avances (RESTRICT; al borrar el proyecto si se van, con
    sus seguimientos). Que el indicador programado sea del proyecto del seguimiento lo asegura el
    formulario (regalias.seguimiento), que solo ofrece los del proyecto."""
    seguimiento = models.ForeignKey(SeguimientoFisicoRegalias, on_delete=models.CASCADE, related_name="avances",
                                    verbose_name="Seguimiento")
    indicador_programado = models.ForeignKey(ProgramacionIndicadorRegalias, on_delete=models.RESTRICT,
                                             related_name="avances", verbose_name="Indicador programado")
    avance_fisico = _valor_programado("Avance físico", validators=[MinValueValidator(0)])

    class Meta:
        verbose_name = "Avance de un indicador"
        verbose_name_plural = "Avances de los indicadores"
        ordering = ("seguimiento", "indicador_programado__indicador__codigo")
        constraints = [models.UniqueConstraint(fields=["seguimiento", "indicador_programado"],
                                               name="avance_indicador_regalias_unico")]

    def __str__(self):
        return f"{self.seguimiento} - {self.indicador.codigo}: {self.avance_fisico}"

    @property
    def indicador(self):
        """El indicador del catalogo PIIP, por el indicador programado."""
        return self.indicador_programado.indicador


def ruta_evidencia(instancia, nombre):
    """regalias/evidencias/<bpin>/<vigencia>-<mes>/<archivo>: las evidencias de cada proyecto juntas en el
    bucket. El almacenamiento limpia el nombre (sin tildes ni enes)."""
    seguimiento = instancia.seguimiento
    return f"regalias/evidencias/{seguimiento.proyecto.bpin}/{seguimiento.vigencia}-{seguimiento.mes:02d}/{nombre}"


class EvidenciaSeguimientoRegalias(Fechas):
    """Un archivo que soporta un seguimiento fisico. Se puede repetir, por nombre o por contenido
    (decision del usuario, 1/12/2026); el hash queda como registro."""
    seguimiento = models.ForeignKey(SeguimientoFisicoRegalias, on_delete=models.CASCADE, related_name="evidencias",
                                    verbose_name="Seguimiento")
    descripcion = models.TextField(verbose_name="Descripción de la evidencia")
    evidencia = models.FileField(upload_to=ruta_evidencia, max_length=255, verbose_name="Evidencia")
    # El nombre con que se cargo: el del almacenamiento queda limpio y puede llevar un sufijo
    nombre_archivo = models.CharField(max_length=255, verbose_name="Nombre del archivo")
    hash = models.CharField(max_length=64, verbose_name="Hash del archivo")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="evidencias_regalias", verbose_name="Usuario")

    class Meta:
        verbose_name = "Evidencia del seguimiento físico"
        verbose_name_plural = "Evidencias del seguimiento físico"
        ordering = ("seguimiento", "pk")

    def __str__(self):
        return f"{self.seguimiento} - {self.nombre_archivo}"
