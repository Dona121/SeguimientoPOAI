from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.translation import gettext_lazy as _


def listado_vigencias():
    """Las vigencias que se pueden elegir en todo el sistema: desde 2010 (regalias tiene proyectos de
    2012) hasta once años despues del año en curso. Hasta el 4/12/2026 llegaba a tres años (una meta se
    programa para el cuatrienio entero); el usuario la extendio porque hay proyectos con metas fisicas
    programadas en 2032 y puede haber posteriores.

    Hasta el 2/12/2026 habia dos: esta, de 2017 al año en curso, y listado_vigencias_metas, de 2017 a tres
    años despues; el usuario pidio dejar una sola. Donde no tiene sentido un año futuro (la vigencia del
    reporte del seguimiento fisico) el formulario la corta en el año en curso."""
    year = timezone.localdate().year
    return [(y, y) for y in range(2010, year + 12)]


def vigencias_hasta_hoy():
    """Las de listado_vigencias hasta el año en curso, con la opcion vacia al principio: para lo que ya
    paso, como las cargas de los reportes de ejecucion (revision de codigo, 5/12/2026: al elegir un año
    futuro por error, la carga guardaba toda la ejecucion en esa vigencia)."""
    year = timezone.localdate().year
    return [("", "---------"), *((v, e) for v, e in listado_vigencias() if v <= year)]


# 0 - Operación

class Fechas(models.Model):
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class CargaReporte(Fechas):
    class TipoReporte(models.TextChoices):
        CDP = "cdp", _("Consolidado de disponibilidades")
        COMPROMISOS = "compromisos", _("Consolidado de compromisos")
        OBLIGACIONES = "obligaciones", _("Consolidado de obligaciones")
        RESERVAS = "reservas", _("Consolidado de reservas")
        HISTORIAL = "historial", _("Historial de orden de gasto 2 (rango completo)")
        # Ya no se carga (octubre de 2026): queda para que las cargas viejas se lean con
        # su nombre. El formulario no lo ofrece y no tiene cargador.
        POAI = "poai", _("Cruce proyectos POAI (opcional: nombre, dependencia y clasificacion)")
        SECOP = "secop", _("Consolidado BPIN por proceso de SECOP II (rango completo)")
        PIIP = "piip", _("Informacion general de los proyectos en PIIP (tabla InfoGeneral)")
        EJECUCION_FISICA = "ejecucion_fisica", _("Ejecucion de los indicadores de los proyectos en PIIP (por periodo)")

    class Estado(models.TextChoices):
        PENDIENTE = "P", _("Pendiente")
        PROCESADO = "OK", _("Procesado")
        ERROR = "E", _("Con error")

    tipo_reporte = models.CharField(max_length=20, choices=TipoReporte.choices, verbose_name="Tipo de reporte")
    archivo = models.FileField(upload_to="reportes/", verbose_name="Archivo")
    fecha_descarga = models.DateField(verbose_name="Fecha de descarga", default=timezone.localdate)
    vigencia = models.IntegerField(verbose_name="Vigencia", null=True, blank=True, choices=listado_vigencias,
                                   help_text="Dejar vacia en el historial de ordenes de gasto 2, en "
                                             "el consolidado de SECOP II y en la informacion general "
                                             "del PIIP")
    filas = models.IntegerField(verbose_name="Numero de filas", default=0)
    # Unico por tipo de reporte, no en general: SECOP II y la informacion general del PIIP
    # salen del mismo libro, que se carga una vez para cada uno
    hash = models.CharField(max_length=64, blank=True, verbose_name="Hash del archivo")
    estado = models.CharField(max_length=2, choices=Estado.choices, default=Estado.PENDIENTE, verbose_name="Estado")
    mensaje = models.TextField(blank=True, verbose_name="Resultado del proceso")

    class Meta:
        verbose_name = "Carga del reporte"
        verbose_name_plural = "Cargas del reporte"

    def __str__(self):
        return f"{self.get_tipo_reporte_display()} {self.vigencia or ''} - {self.fecha_descarga} ({self.filas} filas)"


# Grupo 1 - Dimensiones

class Rubro(Fechas):
    class TipoRubro(models.TextChoices):
        INGRESO = "I", _("Ingreso")
        GASTO = "G", _("Gasto")

    codigo = models.CharField(max_length=30, verbose_name="Codigo", unique=True)
    nombre = models.CharField(max_length=255, verbose_name="Nombre")
    tipo = models.CharField(max_length=1, choices=TipoRubro.choices)

    class Meta:
        verbose_name = "Rubro"
        verbose_name_plural = "Rubros"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class ClasificacionFuenteSiifweb(Fechas):
    """La clasificacion de las fuentes SIIFWEB con que se agrupan en el seguimiento del plan de
    desarrollo (ICDE, ICLD, SGP Educacion...). La amplia el equipo."""
    nombre = models.CharField(max_length=80, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Clasificación de fuentes SIIFWEB"
        verbose_name_plural = "Clasificaciones de fuentes SIIFWEB"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class Fuente(Fechas):
    """Una fuente de financiacion. Desde el 29/11/2026 es el unico listado: las de SIIFWEB, las de
    regalias y las externas, para que un proyecto pueda programar con cualquiera.

    Cada fuente es de un solo tipo. Las de SIIFWEB llevan su codigo (el cargue cruza por el) y,
    cuando el equipo la asigna, su clasificacion SIIFWEB; las de regalias, su clasificacion de
    regalias, que dice en que columna de la matriz de regalias suma su valor; las otras, ninguna.
    Las de regalias y las otras van sin codigo: asi nunca se confunden con una que llegue en un
    reporte de SIIFWEB.

    Las de regalias se pueden marcar "Incluida SUIFP" (30/11/2026), como en GESPROY, donde las fuentes
    que no son de regalias se marcan si hacen parte del SUIFP. Es informativo: la columna de la matriz
    sigue saliendo de la clasificacion, y una de "Otras fuentes no SUIFP" no se puede marcar.
    """

    class Tipo(models.TextChoices):
        SIIFWEB = "siifweb", "Fuente SIIFWEB"
        REGALIAS = "regalias", "Fuente de regalías"
        OTRA = "otra", "Otro tipo de fuente"

    class ClasificacionRegalias(models.TextChoices):
        SGR = "sgr", "SGR"
        NACION = "nacion", "Nación"
        OTROS = "otros", "Otros"
        NO_SUIFP = "no_suifp", "Otras fuentes no SUIFP"

    codigo = models.CharField(max_length=5, verbose_name="Codigo", unique=True, null=True, blank=True,
                              help_text="El de SIIFWEB. Solo las fuentes SIIFWEB lo llevan")
    nombre = models.CharField(max_length=255, verbose_name="Nombre")
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.SIIFWEB, verbose_name="Tipo de fuente")
    clasificacion_siifweb = models.ForeignKey(ClasificacionFuenteSiifweb, on_delete=models.PROTECT, null=True,
                                              blank=True, related_name="fuentes",
                                              verbose_name="Clasificación de la fuente SIIFWEB")
    clasificacion_regalias = models.CharField(max_length=10, choices=ClasificacionRegalias.choices, blank=True,
                                              verbose_name="Clasificación de regalías")
    incluida_suifp = models.BooleanField(default=False, verbose_name="Incluida SUIFP")

    class Meta:
        verbose_name = "Fuente"
        verbose_name_plural = "Fuentes"
        constraints = [
            # Un solo tipo, y en cada tipo solo su clasificacion y su codigo
            models.CheckConstraint(
                condition=(models.Q(tipo="siifweb", codigo__isnull=False, clasificacion_regalias="")
                           | models.Q(tipo="regalias", codigo__isnull=True, clasificacion_siifweb__isnull=True)
                           & ~models.Q(clasificacion_regalias="")
                           | models.Q(tipo="otra", codigo__isnull=True, clasificacion_siifweb__isnull=True,
                                      clasificacion_regalias="")),
                name="fuente_un_tipo_con_su_clasificacion"),
            # Incluida SUIFP solo en las de regalias, y nunca en las de "Otras fuentes no SUIFP"
            models.CheckConstraint(
                condition=models.Q(incluida_suifp=False)
                          | models.Q(tipo="regalias") & ~models.Q(clasificacion_regalias="no_suifp"),
                name="fuente_incluida_suifp_solo_regalias"),
            # Las que no traen codigo no se repiten por nombre
            models.UniqueConstraint(fields=["nombre"], condition=models.Q(codigo__isnull=True),
                                    name="fuente_sin_codigo_nombre_unico"),
        ]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}" if self.codigo else self.nombre

    def clean(self):
        """Lo mismo que la restriccion de la base, con el mensaje en el campo que falla."""
        errores = {}
        if self.tipo == self.Tipo.SIIFWEB:
            if not self.codigo:
                errores["codigo"] = "Una fuente SIIFWEB lleva su código de SIIFWEB."
            self.clasificacion_regalias = ""
        else:
            if self.codigo:
                errores["codigo"] = "Solo las fuentes SIIFWEB llevan código."
            self.clasificacion_siifweb = None
            if self.tipo == self.Tipo.REGALIAS and not self.clasificacion_regalias:
                errores["clasificacion_regalias"] = "Una fuente de regalías lleva su clasificación de regalías."
            if self.tipo == self.Tipo.OTRA:
                self.clasificacion_regalias = ""
        if self.tipo != self.Tipo.REGALIAS:
            self.incluida_suifp = False
        elif self.incluida_suifp and self.clasificacion_regalias == self.ClasificacionRegalias.NO_SUIFP:
            errores["incluida_suifp"] = "Una fuente de Otras fuentes no SUIFP no puede estar incluida en SUIFP."
        if errores:
            raise ValidationError(errores)

    @property
    def etiqueta(self):
        """Lo que va antes del nombre en las listas: el codigo si es SIIFWEB, la clasificacion si es
        de regalias y "Otra" si es de otro tipo."""
        if self.codigo:
            return self.codigo
        return self.get_clasificacion_regalias_display() if self.clasificacion_regalias else "Otra"

    @property
    def columna_regalias(self):
        """La clasificacion de regalias con que suma en la matriz: la suya si es de regalias; las
        SIIFWEB, en Otros, y las de otro tipo, en Otras fuentes no SUIFP (decision del usuario)."""
        if self.tipo == self.Tipo.REGALIAS:
            return self.clasificacion_regalias
        return self.ClasificacionRegalias.OTROS if self.tipo == self.Tipo.SIIFWEB else self.ClasificacionRegalias.NO_SUIFP


class CentroCosto(Fechas):
    codigo = models.CharField(max_length=5, verbose_name="Codigo", unique=True)
    nombre = models.CharField(max_length=255, verbose_name="Nombre")

    class Meta:
        verbose_name = "Dependencia"
        verbose_name_plural = "Dependencias"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class DependenciaResponsable(Fechas):
    """Quien responde por el proyecto segun el POAI.

    No es la misma dimension que CentroCosto: aquella es quien ejecuta el gasto en
    SIIFWEB. Ojo, estos nombres llevan comas internas ("Mujer, Juventud, e Inclusion
    Social"), asi que NO se pueden partir por coma.
    """
    nombre = models.CharField(max_length=150, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Dependencia responsable"
        verbose_name_plural = "Dependencias responsables"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class Clasificacion(Fechas):
    """Como se financia el proyecto: POAI, regalias, vigencias futuras, recursos del
    balance... Un proyecto puede tener varias a la vez, por eso la relacion es M2M:
    en el reporte llegan en una sola celda separadas por coma."""
    nombre = models.CharField(max_length=120, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Clasificacion"
        verbose_name_plural = "Clasificaciones"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class MedidaTiempo(Fechas):
    """En que se cuenta el tiempo de ejecucion del proyecto: dias, meses, anios."""
    nombre = models.CharField(max_length=60, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Medida de tiempo"
        verbose_name_plural = "Medidas de tiempo"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


# Los pasos del proyecto: (casilla, fecha, soporte). Con la casilla marcada, la fecha y el
# soporte son obligatorios (Proyecto.clean) y se muestran (conditional_fields del admin). Sin
# marcar solo se ocultan: no se borran, porque una casilla se puede desmarcar por error y al
# volver a marcarla reaparecen. RADICACION va en la seccion "Radicacion y ejecucion" del
# detalle y TRAMITES en "Tramite".
RADICACION = (
    ("radicado", "fecha_radicacion", "soporte_radicacion"),
    ("registrado", "fecha_registro", "soporte_registro"),
)
TRAMITES = (
    ("decreto_liquidacion_inicial", "fecha_decreto_liquidacion_inicial", "soporte_decreto_liquidacion_inicial"),
    ("gestion_recursos_piip", "fecha_gestion_recursos_piip", "soporte_gestion_recursos_piip"),
    ("asignacion_ajuste_decreto_et", "fecha_asignacion_ajuste_decreto_et", "soporte_asignacion_ajuste_decreto_et"),
    ("solicitud_concepto_traslado", "fecha_solicitud_concepto_traslado", "soporte_solicitud_concepto_traslado"),
    ("decreto_traslado", "fecha_decreto_traslado", "soporte_decreto_traslado"),
    ("asignacion_ajuste_tramite_presupuestal", "fecha_asignacion_ajuste_tramite_presupuestal",
     "soporte_asignacion_ajuste_tramite_presupuestal"),
    ("cargado_siifweb", "fecha_cargue_siifweb", "soporte_cargue_siifweb"),
    ("estudios_previos", "fecha_estudios_previos", "soporte_estudios_previos"),
    ("radicado_contratacion", "fecha_radicado_contratacion", "soporte_radicado_contratacion"),
    ("terminado", "fecha_terminacion", "soporte_terminacion"),
)
PASOS = RADICACION + TRAMITES


def ruta_soporte(instancia, nombre):
    """proyectos/<bpin>/soportes/<archivo>: los soportes de cada proyecto juntos en el bucket.
    El almacenamiento limpia el nombre (sin tildes ni enes)."""
    return f"proyectos/{instancia.bpin or 'sin_bpin'}/soportes/{nombre}"


def _soporte(etiqueta):
    return models.FileField(upload_to=ruta_soporte, max_length=255, blank=True, verbose_name=etiqueta)


class Proyecto(Fechas):
    class Origen(models.TextChoices):
        MANUAL = "manual", _("Ingresado por el equipo")
        SIIFWEB = "siifweb", _("Detectado en un reporte de SIIFWEB")
        POAI = "poai", _("Cruce POAI")

    bpin = models.CharField(max_length=25, verbose_name="BPIN", blank=True, null=True, unique=True)
    nombre = models.TextField(verbose_name="Nombre", blank=True, null=True)
    # El centro de costo que ejecuta el gasto, segun SIIFWEB
    dependencia = models.ForeignKey(CentroCosto, null=True, blank=True, on_delete=models.PROTECT,
                                    verbose_name="Dependencia (SIIFWEB)", related_name="proyectos")
    # Del cruce POAI: no existen en SIIFWEB y la dependencia difiere de la ejecutora
    dependencia_responsable = models.ForeignKey(DependenciaResponsable, null=True, blank=True,
                                                on_delete=models.PROTECT, related_name="proyectos",
                                                verbose_name="Dependencia responsable (POAI)")
    # Un proyecto puede tener varias: POAI 2026 y Recursos del Balance, por ejemplo
    clasificaciones = models.ManyToManyField(Clasificacion, blank=True, related_name="proyectos",
                                             verbose_name="Clasificaciones (POAI)")
    origen = models.CharField(max_length=10, choices=Origen.choices, default=Origen.MANUAL,
                              verbose_name="Origen del registro")
    # La suma de su programacion financiera (todas las vigencias, fuentes y metas). No se
    # digita: la pone al dia cada cambio de ProgramacionFinanciera (ver las senales al final)
    valor_programado = models.DecimalField(max_digits=20, decimal_places=5, default=0, editable=False,
                                           verbose_name="Valor programado")

    # Radicacion y ejecucion (ver RADICACION)
    radicado = models.BooleanField(default=False, verbose_name="Radicado")
    fecha_radicacion = models.DateField(null=True, blank=True, verbose_name="Fecha de radicación")
    soporte_radicacion = _soporte("Soporte de radicación")
    registrado = models.BooleanField(default=False, verbose_name="Registrado")
    fecha_registro = models.DateField(null=True, blank=True, verbose_name="Fecha de registro")
    soporte_registro = _soporte("Soporte de registro")
    # 3 enteros y 2 decimales (por ejemplo 12,5), en la medida de tiempo de al lado
    tiempo_ejecucion = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True,
                                           verbose_name="Tiempo de ejecución")
    medida_tiempo = models.ForeignKey(MedidaTiempo, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="proyectos", verbose_name="Medida de tiempo")
    contratacion_directa = models.BooleanField(default=False, verbose_name="Contratación directa")

    # Tramite: cada paso con su fecha y su soporte (ver TRAMITES)
    decreto_liquidacion_inicial = models.BooleanField(default=False, verbose_name="En decreto de liquidación inicial")
    fecha_decreto_liquidacion_inicial = models.DateField(null=True, blank=True,
                                                         verbose_name="Fecha del decreto de liquidación inicial")
    soporte_decreto_liquidacion_inicial = _soporte("Soporte decreto de liquidación inicial")
    gestion_recursos_piip = models.BooleanField(default=False, verbose_name="Gestión de recursos en PIIP")
    fecha_gestion_recursos_piip = models.DateField(null=True, blank=True,
                                                   verbose_name="Fecha de gestión de recursos en PIIP")
    soporte_gestion_recursos_piip = _soporte("Soporte gestión de recursos en PIIP")
    asignacion_ajuste_decreto_et = models.BooleanField(default=False,
                                                       verbose_name="Asignación de recursos ajuste a decreto ET")
    fecha_asignacion_ajuste_decreto_et = models.DateField(
        null=True, blank=True, verbose_name="Fecha de asignación de recursos ajuste a decreto ET")
    soporte_asignacion_ajuste_decreto_et = _soporte("Soporte asignación de recursos ajuste a decreto ET")
    solicitud_concepto_traslado = models.BooleanField(default=False, verbose_name="Solicitud y concepto de traslado")
    fecha_solicitud_concepto_traslado = models.DateField(null=True, blank=True,
                                                         verbose_name="Fecha de solicitud y concepto de traslado")
    soporte_solicitud_concepto_traslado = _soporte("Soporte solicitud y concepto de traslado")
    decreto_traslado = models.BooleanField(default=False, verbose_name="Decreto de traslado")
    fecha_decreto_traslado = models.DateField(null=True, blank=True, verbose_name="Fecha del decreto de traslado")
    soporte_decreto_traslado = _soporte("Soporte decreto de traslado")
    asignacion_ajuste_tramite_presupuestal = models.BooleanField(
        default=False, verbose_name="Asignación de recursos ajuste con trámite presupuestal")
    fecha_asignacion_ajuste_tramite_presupuestal = models.DateField(
        null=True, blank=True, verbose_name="Fecha de asignación de recursos ajuste con trámite presupuestal")
    soporte_asignacion_ajuste_tramite_presupuestal = _soporte(
        "Soporte asignación de recursos ajuste con trámite presupuestal")
    cargado_siifweb = models.BooleanField(default=False, verbose_name="Cargado en SIIFWEB")
    fecha_cargue_siifweb = models.DateField(null=True, blank=True, verbose_name="Fecha de cargue en SIIFWEB")
    soporte_cargue_siifweb = _soporte("Soporte cargue en SIIFWEB")
    estudios_previos = models.BooleanField(default=False, verbose_name="Estudios previos")
    fecha_estudios_previos = models.DateField(null=True, blank=True, verbose_name="Fecha de estudios previos")
    soporte_estudios_previos = _soporte("Soporte estudios previos")
    radicado_contratacion = models.BooleanField(default=False, verbose_name="Radicado en contratación")
    fecha_radicado_contratacion = models.DateField(null=True, blank=True,
                                                   verbose_name="Fecha de radicado en contratación")
    soporte_radicado_contratacion = _soporte("Soporte radicado en contratación")
    terminado = models.BooleanField(default=False, verbose_name="Terminado")
    fecha_terminacion = models.DateField(null=True, blank=True, verbose_name="Fecha de terminación")
    soporte_terminacion = _soporte("Soporte terminación")

    class Meta:
        verbose_name = "Proyecto"
        verbose_name_plural = "Proyectos"

    def actualizar_valor_programado(self):
        """Recalcula el valor programado con su programacion financiera. Con update() y no
        save(): no toca la fecha de actualizacion ni vuelve a enlazar la formulacion."""
        total = self.programacion_financiera.aggregate(t=Sum("valor"))["t"] or 0
        Proyecto.objects.filter(pk=self.pk).update(valor_programado=total)
        self.valor_programado = total
        return total

    def clean(self):
        """Con la casilla de un paso marcada, la fecha y el soporte son obligatorios."""
        errores = {}
        for casilla, fecha, soporte in PASOS:
            if getattr(self, casilla):
                if not getattr(self, fecha):
                    errores[fecha] = "Indique la fecha: la casilla está marcada."
                if not getattr(self, soporte):
                    errores[soporte] = "Cargue el soporte: la casilla está marcada."
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        # El BPIN es la llave con la que las cargas enganchan la ejecucion.
        # Si el equipo lo teclea con espacios o Excel le deja un ".0", no cruzaria.
        if self.bpin:
            self.bpin = str(self.bpin).strip().removesuffix(".0")
        super().save(*args, **kwargs)
        # La formulacion del PIIP que llego antes que el proyecto a SIIFWEB queda enlazada
        if self.bpin:
            FormulacionProyecto.objects.filter(bpin=self.bpin, proyecto__isnull=True).update(proyecto=self)

    def __str__(self):
        return f"{self.bpin} - {self.nombre or ''}"

    @property
    def identificador(self):
        """Como sale en la ruta del encabezado y en la pestana del navegador: el BPIN, o el id si no tiene."""
        return self.bpin or str(self.pk)


class Tercero(Fechas):
    codigo = models.CharField(max_length=30, verbose_name="Codigo", blank=True, null=True, unique=True)
    nombre = models.TextField(verbose_name="Nombre", blank=True, null=True)

    class Meta:
        verbose_name = "Tercero"
        verbose_name_plural = "Terceros"

    def __str__(self):
        return f"{self.codigo} - {self.nombre or ''}"


class OrdenGasto(Fechas):
    nombre = models.TextField(verbose_name="Nombre")

    class Meta:
        verbose_name = "Tipo de orden de gasto"
        verbose_name_plural = "Tipos de orden de gasto"

    def __str__(self):
        return f"{self.nombre}"


# Grupo 2 - Documentos presupuestales

class Cdp(Fechas):
    centro_costo = models.ForeignKey(CentroCosto, on_delete=models.PROTECT, related_name="cdps",
                                     verbose_name="Dependencia")
    vigencia = models.IntegerField(choices=listado_vigencias)
    nro_cdp = models.CharField(max_length=20, verbose_name="Numero")
    fecha_disp = models.DateField(verbose_name="Fecha expedicion CDP")
    objeto_cert = models.TextField(verbose_name="Objeto", blank=True)

    class Meta:
        verbose_name = "Disponibilidad"
        verbose_name_plural = "Disponibilidades"
        constraints = [
            models.UniqueConstraint(fields=["vigencia", "nro_cdp"], name="cdp_unico_por_vigencia")
        ]

    def __str__(self):
        return f"{self.vigencia} - {self.nro_cdp} - {self.fecha_disp}"


class CdpImputacion(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="cdps_imputados", null=True, blank=True,
                                on_delete=models.PROTECT)
    cdp = models.ForeignKey(Cdp, on_delete=models.PROTECT, related_name="cdps_imputados")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="cdps_imputados")
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="cdps_imputados")
    proyecto = models.ForeignKey(Proyecto, on_delete=models.PROTECT, related_name="cdps_imputados",
                                 null=True, blank=True)
    valor_certificado = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor certificado")
    valor_disponibilidad_def = models.DecimalField(max_digits=20, decimal_places=2,
                                                   verbose_name="Valor disponibilidad definitiva")
    saldo_certf = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Saldo certificado",
                                      blank=True, null=True)
    saldo_calculado = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Saldo calculado",
                                          blank=True, null=True,
                                          help_text="Calculado desde la relacion para comprobar el de SIIFWEB")

    class Meta:
        verbose_name = "Imputacion del CDP"
        verbose_name_plural = "Imputacion de los CDPs"

    def actualizar_saldo(self):
        comprometido = CompromisoImputacion.objects.filter(
            cdp=self.cdp, rubro=self.rubro, fuente=self.fuente, proyecto=self.proyecto
        ).aggregate(total=Sum("valor_compromiso_def"))["total"] or 0
        self.saldo_calculado = self.valor_disponibilidad_def - comprometido
        self.save(update_fields=["saldo_calculado"])

    def __str__(self):
        proyecto = self.proyecto.nombre if self.proyecto else "sin proyecto"
        return f"{self.cdp.nro_cdp} - {self.rubro.codigo}: {self.rubro.nombre} - {self.fuente.nombre} - {proyecto}"


class Compromiso(Fechas):
    centro_costo = models.ForeignKey(CentroCosto, on_delete=models.PROTECT, related_name="compromisos",
                                     verbose_name="Dependencia")
    vigencia = models.IntegerField(choices=listado_vigencias)
    nro_rp = models.CharField(max_length=20, verbose_name="Numero")
    fecha_reg = models.DateField(verbose_name="Fecha expedicion RP")
    acto_admon = models.TextField(verbose_name="Acto administrativo", blank=True)
    objeto_reg = models.TextField(verbose_name="Objeto del registro", blank=True)

    class Meta:
        verbose_name = "Compromiso"
        verbose_name_plural = "Compromisos"
        constraints = [
            models.UniqueConstraint(fields=["vigencia", "nro_rp"], name="rp_unico_por_vigencia")
        ]

    def __str__(self):
        return f"{self.vigencia} - {self.nro_rp} - {self.fecha_reg}"


class CompromisoImputacion(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="compromisos_imputados", null=True, blank=True,
                                on_delete=models.PROTECT)
    compromiso = models.ForeignKey(Compromiso, on_delete=models.PROTECT, related_name="compromisos_imputados")
    cdp = models.ForeignKey(Cdp, on_delete=models.PROTECT, related_name="compromisos_imputados")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="compromisos_imputados")
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="compromisos_imputados")
    proyecto = models.ForeignKey(Proyecto, on_delete=models.PROTECT, related_name="compromisos_imputados",
                                 null=True, blank=True)
    valor_registro = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor registro")
    valor_compromiso_def = models.DecimalField(max_digits=20, decimal_places=2,
                                               verbose_name="Valor compromiso definitivo")
    saldo_rp = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Saldo compromiso")
    saldo_rp_calculado = models.DecimalField(max_digits=20, decimal_places=2,
                                             verbose_name="Saldo compromiso calculado", blank=True, null=True,
                                             help_text="Calculado desde la relacion para comprobar el de SIIFWEB")

    class Meta:
        verbose_name = "Imputacion del compromiso"
        verbose_name_plural = "Imputacion de los compromisos"

    def actualizar_saldo(self):
        obligado = ObligacionImputacion.objects.filter(
            compromiso=self.compromiso, rubro=self.rubro, fuente=self.fuente, proyecto=self.proyecto
        ).aggregate(total=Sum("valor_obligacion"))["total"] or 0
        self.saldo_rp_calculado = self.valor_compromiso_def - obligado
        self.save(update_fields=["saldo_rp_calculado"])

    def __str__(self):
        proyecto = self.proyecto.nombre if self.proyecto else "sin proyecto"
        return f"{self.cdp.nro_cdp} - {self.compromiso.nro_rp} - {self.rubro.codigo} - {proyecto}"


class Obligacion(Fechas):
    centro_costo = models.ForeignKey(CentroCosto, on_delete=models.PROTECT, related_name="obligaciones",
                                     verbose_name="Dependencia")
    tipo_orden_gasto = models.ForeignKey(OrdenGasto, on_delete=models.PROTECT, related_name="obligaciones",
                                         verbose_name="Tipo de orden de gasto")
    vigencia = models.IntegerField(choices=listado_vigencias)
    nro_obligacion = models.CharField(max_length=20, verbose_name="Numero")
    fecha_obli = models.DateField(verbose_name="Fecha obligacion")
    objeto_oblig = models.TextField(verbose_name="Objeto de la obligacion", blank=True,
                                    help_text="Columna OBJETO_OBLIG del consolidado")
    beneficiario = models.ForeignKey(Tercero, related_name="obligaciones", on_delete=models.PROTECT,
                                     null=True, blank=True, verbose_name="Beneficiario",
                                     help_text="Columnas NIT y BENEFICIARIO del consolidado")
    nro_orden_gasto = models.CharField(max_length=20, verbose_name="Numero de contrato asociado",
                                       null=True, blank=True)
    prefijo_orden = models.CharField(max_length=20, verbose_name="Vigencia del contrato", null=True, blank=True)
    orden_pago = models.CharField(max_length=20, verbose_name="Numero de orden de pago", null=True, blank=True)

    class Meta:
        verbose_name = "Obligacion"
        verbose_name_plural = "Obligaciones"
        constraints = [
            models.UniqueConstraint(fields=["vigencia", "nro_obligacion"], name="obligacion_unica_por_vigencia")
        ]

    def __str__(self):
        return f"{self.vigencia} - {self.nro_obligacion} - {self.fecha_obli}"


class ObligacionImputacion(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="obligaciones_imputadas", null=True, blank=True,
                                on_delete=models.PROTECT)
    obligacion = models.ForeignKey(Obligacion, on_delete=models.PROTECT, related_name="obligaciones_imputadas")
    compromiso = models.ForeignKey(Compromiso, on_delete=models.PROTECT, related_name="obligaciones_imputadas")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="obligaciones_imputadas")
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="obligaciones_imputadas")
    proyecto = models.ForeignKey(Proyecto, on_delete=models.PROTECT, related_name="obligaciones_imputadas",
                                 blank=True, null=True)
    valor_obligacion = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor obligacion")
    saldo_obli = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Saldo obligacion")
    pagos = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Pagos")
    saldo_obli_calculado = models.DecimalField(max_digits=20, decimal_places=2,
                                               verbose_name="Saldo obligacion calculado", blank=True, null=True,
                                               help_text="Calculado para comprobar el de SIIFWEB")

    class Meta:
        verbose_name = "Imputacion de la obligacion"
        verbose_name_plural = "Imputacion de las obligaciones"

    def actualizar_saldo(self):
        # No hay tabla hija de pagos: se valida la aritmetica del propio reporte
        self.saldo_obli_calculado = self.valor_obligacion - self.pagos
        self.save(update_fields=["saldo_obli_calculado"])

    def __str__(self):
        proyecto = self.proyecto.nombre if self.proyecto else "sin proyecto"
        return f"{self.obligacion.nro_obligacion} - {self.compromiso.nro_rp} - {self.rubro.codigo} - {proyecto}"


# 3. Cierre (reservas y cuentas por pagar)

class Reserva(Fechas):
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia de constitucion")
    nro_reserva = models.CharField(max_length=20, verbose_name="Numero")
    fecha_reserva = models.DateField(verbose_name="Fecha de reserva")
    beneficiario = models.ForeignKey(Tercero, related_name="reservas", on_delete=models.PROTECT)
    objeto_reserva = models.TextField(verbose_name="Objeto de la reserva", blank=True)
    acto_admon = models.TextField(verbose_name="Acto administrativo", blank=True)

    class Meta:
        verbose_name = "Reserva"
        verbose_name_plural = "Reservas"
        constraints = [
            models.UniqueConstraint(fields=["vigencia", "nro_reserva"], name="reserva_unica_por_vigencia")
        ]

    def __str__(self):
        return f"{self.vigencia} - {self.nro_reserva} - {self.fecha_reserva}"


class ReservaImputacion(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="reservas_imputadas", null=True, blank=True,
                                on_delete=models.PROTECT)
    reserva = models.ForeignKey(Reserva, related_name="reservas_imputadas", on_delete=models.PROTECT,
                                verbose_name="Reserva")
    cdp_origen = models.ForeignKey(Cdp, related_name="reservas_imputadas", on_delete=models.PROTECT,
                                   verbose_name="CDP de origen", null=True, blank=True,
                                   help_text="CDP de la vigencia anterior")
    rubro = models.ForeignKey(Rubro, related_name="reservas_imputadas", on_delete=models.PROTECT)
    fuente = models.ForeignKey(Fuente, related_name="reservas_imputadas", on_delete=models.PROTECT)
    proyecto = models.ForeignKey(Proyecto, related_name="reservas_imputadas", on_delete=models.PROTECT,
                                 null=True, blank=True)
    valor_reserva = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor reserva")
    valor_reserva_def = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor reserva definitiva")
    obligaciones_reserva = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Obligaciones reserva")
    pagos_reserva = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Pagos reserva")
    saldo_reserva = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Saldo reserva")

    class Meta:
        verbose_name = "Reserva imputada"
        verbose_name_plural = "Reservas imputadas"

    def __str__(self):
        proyecto = self.proyecto.nombre if self.proyecto else "sin proyecto"
        return f"{self.reserva.nro_reserva} - {self.rubro.codigo} - {self.fuente.nombre} - {proyecto}"


# 4. Contractual (del historial de orden de gasto)
# El contrato NO lleva vigencia en la llave: cruza anios. La vigencia entra por la imputacion.

class Contrato(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="contratos", null=True, blank=True,
                                on_delete=models.PROTECT)
    tipo_contrato = models.CharField(max_length=250, verbose_name="Tipo de contrato")
    nro_contrato = models.CharField(max_length=250, verbose_name="Numero de contrato")
    fecha_firma = models.DateField(verbose_name="Fecha de firma")
    tercero = models.ForeignKey(Tercero, related_name="contratos", on_delete=models.PROTECT,
                                verbose_name="Contratista")
    interventor = models.CharField(max_length=250, verbose_name="Interventor", blank=True, null=True)
    descripcion = models.TextField(verbose_name="Descripcion", blank=True, null=True)
    valor_contrato = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor",
                                         blank=True, null=True)
    fecha_inicio = models.DateField(verbose_name="Fecha de inicio", blank=True, null=True)
    fecha_final = models.DateField(verbose_name="Fecha final", blank=True, null=True)
    dependencia = models.ForeignKey(CentroCosto, related_name="contratos", verbose_name="Dependencia",
                                    on_delete=models.PROTECT, blank=True, null=True)

    class Meta:
        verbose_name = "Contrato"
        verbose_name_plural = "Contratos"
        constraints = [
            models.UniqueConstraint(fields=["tipo_contrato", "nro_contrato", "fecha_firma", "tercero"],
                                    name="contrato_unico")
        ]

    def __str__(self):
        return f"{self.tipo_contrato} {self.nro_contrato} ({self.fecha_firma}) - {self.tercero.nombre or ''}"


class ContratoActa(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="actas", null=True, blank=True,
                                on_delete=models.PROTECT)
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name="actas_del_contrato",
                                 verbose_name="Contrato")
    nro_orden = models.CharField(max_length=20, verbose_name="Numero de orden", blank=True)
    tipo_orden = models.CharField(max_length=250, verbose_name="Tipo de orden", blank=True)
    concepto = models.TextField(verbose_name="Concepto", blank=True)
    fecha_pago = models.DateField(verbose_name="Fecha de pago", null=True, blank=True)
    nrodoc_acta = models.CharField(max_length=20, verbose_name="Numero de documento acta", blank=True)
    valor_pago = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor")

    class Meta:
        verbose_name = "Acta del contrato"
        verbose_name_plural = "Actas del contrato"

    def __str__(self):
        return f"{self.contrato.nro_contrato} - acta {self.nrodoc_acta} - {self.fecha_pago}"


class ContratoImputacion(Fechas):
    reporte = models.ForeignKey(CargaReporte, related_name="imputaciones_del_contrato", null=True, blank=True,
                                on_delete=models.PROTECT)
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia", null=True, blank=True)
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name="imputaciones_del_contrato",
                                 verbose_name="Contrato")
    compromiso = models.ForeignKey(Compromiso, on_delete=models.PROTECT, related_name="imputaciones_del_contrato",
                                   null=True, blank=True, verbose_name="Compromiso (RP)")
    nro_comprobante = models.CharField(max_length=20, verbose_name="Comprobante presupuestal", blank=True,
                                       help_text="Ancla a la bitacora")
    rubro = models.ForeignKey(Rubro, related_name="imputaciones_del_contrato", on_delete=models.PROTECT)
    fuente = models.ForeignKey(Fuente, related_name="imputaciones_del_contrato", on_delete=models.PROTECT)
    proyecto = models.ForeignKey(Proyecto, on_delete=models.PROTECT, related_name="imputaciones_del_contrato",
                                 null=True, blank=True)

    class Meta:
        verbose_name = "Imputacion del contrato"
        verbose_name_plural = "Imputaciones del contrato"

    def __str__(self):
        rp = self.compromiso.nro_rp if self.compromiso else "sin RP"
        proyecto = self.proyecto.nombre if self.proyecto else "sin proyecto"
        return f"{self.vigencia} - {self.contrato.nro_contrato} - RP {rp} - {self.rubro.codigo} - {proyecto}"


# 5. Contratacion publica (SECOP II)
#
# Vienen del consolidado "BPIN por proceso", que junta tres bases de datos abiertos
# del DNP: BPIN por Proceso (la que trae el BPIN y las tres llaves), Procesos de
# Contratacion (las fechas de publicacion y el estado del procedimiento) y Contratos
# Electronicos (el contrato adjudicado). Una tabla por base de origen.
#
# El contrato de SECOP NO se enlaza con el Contrato de SIIFWEB: las dos numeraciones
# son independientes (la referencia CPS-872-2024 es el contrato 2666 en SIIFWEB) y el
# dato abierto no trae ninguna columna puente. El vinculo con el seguimiento es el
# BPIN, es decir, el proyecto.

class ProcesoSecop(Fechas):
    """El proceso de contratacion. Un portafolio puede agrupar varios procesos."""
    reporte = models.ForeignKey(CargaReporte, related_name="procesos_secop", null=True, blank=True,
                                on_delete=models.PROTECT)
    id_proceso = models.CharField(max_length=60, unique=True, verbose_name="ID del proceso")
    id_portafolio = models.CharField(max_length=60, blank=True, db_index=True,
                                     verbose_name="ID del portafolio",
                                     help_text="Agrupa procesos: 114 portafolios traen dos o tres")
    estado_procedimiento = models.CharField(max_length=60, blank=True,
                                            verbose_name="Estado del procedimiento")
    fecha_publicacion = models.DateField(verbose_name="Fecha de publicacion", null=True, blank=True)
    fecha_ultima_publicacion = models.DateField(verbose_name="Fecha de ultima publicacion",
                                                null=True, blank=True)
    fecha_recepcion_respuestas = models.DateField(verbose_name="Fecha de recepcion de respuestas",
                                                  null=True, blank=True)
    fecha_apertura_respuestas = models.DateField(verbose_name="Fecha de apertura de respuestas",
                                                 null=True, blank=True)
    fecha_apertura_efectiva = models.DateField(verbose_name="Fecha de apertura efectiva",
                                               null=True, blank=True)

    class Meta:
        verbose_name = "Proceso de SECOP II"
        verbose_name_plural = "Procesos de SECOP II"

    def __str__(self):
        return f"{self.id_proceso} ({self.estado_procedimiento or 'sin estado'})"


class ContratoSecop(Fechas):
    """El contrato electronico adjudicado. Cada contrato pertenece a un solo proceso."""
    reporte = models.ForeignKey(CargaReporte, related_name="contratos_secop", null=True, blank=True,
                                on_delete=models.PROTECT)
    id_contrato = models.CharField(max_length=60, unique=True, verbose_name="ID del contrato")
    proceso = models.ForeignKey(ProcesoSecop, on_delete=models.PROTECT,
                                related_name="contratos_del_proceso", verbose_name="Proceso")
    referencia = models.CharField(max_length=120, blank=True, verbose_name="Referencia del contrato",
                                  help_text="Numeracion de SECOP (CPS-872-2024); no es el numero "
                                            "de contrato de SIIFWEB")
    estado = models.CharField(max_length=60, blank=True, verbose_name="Estado del contrato")
    objeto = models.TextField(blank=True, verbose_name="Objeto del contrato")
    descripcion_proceso = models.TextField(blank=True, verbose_name="Descripcion del proceso")
    proveedor = models.ForeignKey(Tercero, related_name="contratos_secop", on_delete=models.PROTECT,
                                  null=True, blank=True, verbose_name="Proveedor")
    valor = models.DecimalField(max_digits=20, decimal_places=2, verbose_name="Valor del contrato",
                                null=True, blank=True)
    fecha_firma = models.DateField(verbose_name="Fecha de firma", null=True, blank=True)
    fecha_inicio = models.DateField(verbose_name="Fecha de inicio", null=True, blank=True)
    fecha_fin = models.DateField(verbose_name="Fecha de fin", null=True, blank=True)
    url_proceso = models.TextField(blank=True, verbose_name="URL del proceso")

    class Meta:
        verbose_name = "Contrato de SECOP II"
        verbose_name_plural = "Contratos de SECOP II"

    def __str__(self):
        return f"{self.referencia or self.id_contrato} - {self.estado or 'sin estado'}"


class BpinProceso(Fechas):
    """La fila del consolidado: que BPIN financia que proceso y que contrato.

    Es una tabla propia y no un campo del contrato porque el grano lo exige: 17
    contratos financian mas de un BPIN, y 250 procesos todavia no tienen contrato
    adjudicado (en evaluacion, cancelados, en borrador), que es el pipeline
    contractual del proyecto.

    El bpin se guarda siempre en texto aunque el proyecto quede nulo: un BPIN de
    SECOP que no esta en el catalogo tiene que quedar visible para que el equipo
    decida si crea el proyecto. La carga no crea proyectos desde esta fuente.
    """
    reporte = models.ForeignKey(CargaReporte, related_name="bpines_por_proceso", null=True, blank=True,
                                on_delete=models.PROTECT)
    bpin = models.CharField(max_length=25, db_index=True, verbose_name="BPIN")
    proyecto = models.ForeignKey(Proyecto, related_name="procesos_secop", on_delete=models.PROTECT,
                                 null=True, blank=True, verbose_name="Proyecto",
                                 help_text="Nulo si el BPIN no esta en el catalogo")
    proceso = models.ForeignKey(ProcesoSecop, related_name="bpines", on_delete=models.PROTECT,
                                verbose_name="Proceso")
    contrato_secop = models.ForeignKey(ContratoSecop, related_name="bpines", on_delete=models.PROTECT,
                                       null=True, blank=True, verbose_name="Contrato",
                                       help_text="Nulo si el proceso no tiene contrato adjudicado")
    anio = models.IntegerField(verbose_name="Anio del BPIN", null=True, blank=True)
    validacion_bpin = models.CharField(max_length=20, blank=True, verbose_name="Validacion del BPIN")

    class Meta:
        verbose_name = "BPIN por proceso"
        verbose_name_plural = "BPIN por proceso"
        constraints = [
            # Ojo: contrato_secop admite nulos y en SQL dos nulos no colisionan, asi que
            # esta restriccion no cubre las filas sin contrato. La carga deduplica antes
            # de insertar (el archivo trae 12 filas repetidas).
            models.UniqueConstraint(fields=["bpin", "proceso", "contrato_secop"],
                                    name="bpin_proceso_unico")
        ]

    def __str__(self):
        contrato = self.contrato_secop.referencia if self.contrato_secop else "sin contrato"
        return f"{self.bpin} - {self.proceso.id_proceso} - {contrato}"


# 6. Metas del plan de desarrollo (traidas de SUTEC)
#
# El catalogo del plan: PlanDesarrollo <- LineaEstrategica <- SectorPDD <- ProgramaPDD,
# con IndicadorPDD ligado a varios programas; la cadena MGA del DNP (SectorMGA <-
# ProgramaMGA <- ProductoMGA <- IndicadorMGA), que es otra clasificacion y no lleva al
# PDD; los ODS; y las metas con sus vigencias. La meta cuelga solo de su programa: sector,
# linea y plan suben desde el. Su dependencia es la DependenciaResponsable de siifweb.
# Los datos los carga la migracion 0012 desde el volcado de produccion de SUTEC.
# Decisiones de diseno y pasos: modelos-metas/PLAN_METAS_PDD.md.

class PlanDesarrollo(Fechas):
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    descripcion = models.CharField(max_length=255, verbose_name="Nombre")
    vigencia_inicio = models.CharField(max_length=255, verbose_name="Año en el que empieza")
    vigencia_fin = models.CharField(max_length=255, verbose_name="Año en el que finaliza")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Plan de desarrollo"
        verbose_name_plural="Planes de desarrollo"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class LineaEstrategica(Fechas):
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    plan_desarrollo = models.ForeignKey(PlanDesarrollo, verbose_name="Plan de desarrollo", on_delete=models.SET_NULL, blank=True, null=True)
    descripcion = models.CharField(max_length=255, verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Línea estratégica"
        verbose_name_plural="Líneas estratégicas"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class SectorPDD(Fechas):
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    linea_estrategica = models.ForeignKey(LineaEstrategica, verbose_name="Línea estratégica", on_delete=models.SET_NULL, blank=True, null=True)
    descripcion = models.CharField(max_length=255, verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Sector PDD"
        verbose_name_plural="Sectores PDD"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class ProgramaPDD(Fechas):
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    sector_pdd = models.ForeignKey(SectorPDD, verbose_name="Sector PDD", on_delete=models.SET_NULL, blank=True, null=True)
    descripcion = models.CharField(max_length=255, verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Programa PDD"
        verbose_name_plural="Programas PDD"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class IndicadorPDD(Fechas):
    programas_pdd = models.ManyToManyField(
        ProgramaPDD,
        verbose_name="Programas PDD",
        blank=True,
        related_name="indicadores_pdd",
    )
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    descripcion = models.TextField(verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Indicador PDD"
        verbose_name_plural="Indicadores PDD"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class SectorMGA(Fechas):
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    descripcion = models.TextField(verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Sector MGA"
        verbose_name_plural="Sectores MGA"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class ProgramaMGA(Fechas):
    sector_mga = models.ForeignKey(SectorMGA, verbose_name="Sector MGA", on_delete=models.SET_NULL, blank=True, null=True)
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    descripcion = models.TextField(verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Programa MGA"
        verbose_name_plural="Programas MGA"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class MedidoATravesDe(Fechas):
    """Como se mide un producto MGA ("Número de documentos"...), del catalogo de productos."""
    nombre = models.CharField(max_length=255, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Medido a través de"
        verbose_name_plural = "Medido a través de"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class UnidadMedida(Fechas):
    """La unidad de medida de un indicador MGA ("Número", "Porcentaje"...), del catalogo."""
    nombre = models.CharField(max_length=255, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Unidad de medida"
        verbose_name_plural = "Unidades de medida"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class ProductoMGA(Fechas):
    programa_mga = models.ForeignKey(ProgramaMGA, verbose_name="Programa MGA", on_delete=models.SET_NULL, blank=True, null=True)
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    descripcion = models.TextField(verbose_name="Nombre")
    # Del catalogo de productos MGA. "descripcion" ya es el nombre del producto, por eso
    # este campo lleva otro nombre
    descripcion_producto = models.TextField(blank=True, default="", verbose_name="Descripción")
    medido_a_traves_de = models.ForeignKey(MedidoATravesDe, on_delete=models.PROTECT, null=True, blank=True,
                                           related_name="productos", verbose_name="Medido a través de")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Producto MGA"
        verbose_name_plural="Productos MGA"

    def __str__(self):
        # Con el codigo delante: el catalogo tiene cientos de productos y la
        # descripcion sola no basta para distinguirlos al elegir uno.
        try:
            descripcion = strip_tags(self.descripcion)
        except Exception:
            descripcion = self.descripcion
        if self.codigo:
            return '%s - %s' % (self.codigo, descripcion)
        return descripcion


class IndicadorMGA(Fechas):
    producto_mga = models.ForeignKey(ProductoMGA, verbose_name="Producto MGA", on_delete=models.SET_NULL, blank=True, null=True)
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    ods = models.ManyToManyField('ODS', verbose_name="Objetivos de desarrollo sostenible", blank=True)
    descripcion = models.TextField(verbose_name="Nombre")
    # Del catalogo de productos MGA; vacios si el codigo ya no esta en el catalogo
    unidad_medida = models.ForeignKey(UnidadMedida, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="indicadores", verbose_name="Unidad de medida")
    es_nacional = models.BooleanField(null=True, blank=True, verbose_name="Es nacional")
    es_territorial = models.BooleanField(null=True, blank=True, verbose_name="Es territorial")

    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Indicador MGA"
        verbose_name_plural="Indicadores MGA"

    def __str__(self):
        if self.codigo:
            try:
                return f"{self.codigo} - {strip_tags(self.descripcion or '')}"
            except:
                return f"{self.codigo} - {self.descripcion or ''}"
        else:
            try:
                return strip_tags(self.descripcion or '')
            except:
                return self.descripcion or ''


class MetaIndicador(Fechas):
    codigo = models.CharField(max_length=50, verbose_name="Código", blank=True, null=True)
    indicador_mga = models.ForeignKey(IndicadorMGA, verbose_name="Indicador MGA", on_delete=models.CASCADE, related_name='metas')
    descripcion = models.TextField(verbose_name="Descripción")
    dependencias_responsables = models.ManyToManyField(DependenciaResponsable, verbose_name="Dependencias responsables", blank=True)
    ods = models.ManyToManyField('ODS', verbose_name="Objetivos de desarrollo sostenible", blank=True)
    # Decimal y no float, con tres decimales y no los dos del dinero: las metas
    # de vías van en kilómetros con precisión de metros (11,187 km).
    meta_cuatrenio = models.DecimalField(max_digits=20, decimal_places=3, verbose_name="Meta cuatrenio", blank=True, null=True)

    # El sitio de la meta en el plan es su programa, y solo él. El sector, la
    # línea estratégica y el plan no se guardan: se suben desde el programa
    # (ver las propiedades de abajo), así no hay forma de que se descuadren.
    #
    # Obligatorio, y por eso PROTECT: un programa con metas no se puede borrar.
    # SET_NULL no cabe en un campo sin nulos, y CASCADE borraría las metas con
    # sus vigencias por borrar una fila del catálogo.
    programa_pdd = models.ForeignKey(
        ProgramaPDD,
        verbose_name="Programa PDD",
        on_delete=models.PROTECT,
        related_name="metas_indicador",
    )
    # Indicadores de resultado del plan a los que aporta la meta. Son varios mas veces de las que
    # parece: en 55 de las 436 del Plan Indicativo, y en dos de ellas son catorce; por eso no puede
    # ser una sola clave ajena. Sin texto de ayuda en el formulario (pedido del usuario, 1/12/2026).
    indicadores_pdd = models.ManyToManyField(
        IndicadorPDD,
        verbose_name="Indicadores PDD",
        blank=True,
        related_name="metas_indicador",
    )

    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name = "Meta de Indicador MGA"
        verbose_name_plural = "Metas de Indicadores MGA"
        ordering = ['-codigo']

    def __str__(self):
        # La etiqueta se arma con el consecutivo de la meta y con el código y la
        # descripción **del indicador MGA**, no con la descripción propia.
        #
        # La descripción propia llegó irregular en la carga: unas filas dicen
        # «450203400 | Personas capacitadas» y otras «MT467 - 450203400 -
        # Personas capacitadas», así que anteponerle cualquier cosa producía
        # etiquetas repetidas —«MT467 - MT467 - …»—. El 06/09 eso se resolvió
        # dejando solo la descripción; el 07/09 el usuario pidió armarla desde
        # el indicador MGA, que sí es uniforme en las 468 filas cargadas:
        #
        #     MT467 - 450203400: Personas capacitadas
        #
        # El **sector PDD** va detrás del consecutivo porque es lo que separa
        # las que se leen igual. Hay 28 grupos de metas que comparten
        # consecutivo e indicador MGA —«MT467 - 450203400: Personas
        # capacitadas» aparece tres veces— y lo único que las distingue es el
        # sector del plan de desarrollo al que responden: Inclusión Social,
        # Comercio e Industria, Salud. Sin él, en el desplegable parecen
        # duplicados y no hay forma de saber cuál elegir.
        #
        # `indicador_mga` es obligatorio en el modelo, así que una meta guardada
        # siempre lo tiene; el sector PDD admite nulos, pero las 468 cargadas lo
        # traen.
        return f"{self.codigo} - {self.sector_pdd} - {self.indicador_mga.codigo}: {strip_tags(self.indicador_mga.descripcion)}"

    @property
    def sector_pdd(self):
        return self.programa_pdd.sector_pdd if self.programa_pdd else None

    @property
    def linea_estrategica(self):
        sector = self.sector_pdd
        return sector.linea_estrategica if sector else None

    @property
    def plan_desarrollo(self):
        linea = self.linea_estrategica
        return linea.plan_desarrollo if linea else None

    def clean(self):
        # Cambiar el programa de una meta que ya tiene indicadores no puede
        # dejarlos colgando de otro programa.
        super().clean()
        # Si el formulario trae los indicadores que va a guardar, se juzgan esos y
        # no los de la base: al cambiar programa e indicadores a la vez, los
        # guardados son los viejos y darian un error falso.
        indicadores = getattr(self, '_indicadores_pdd_por_guardar', None)
        if indicadores is None and self.pk:
            indicadores = self.indicadores_pdd.values_list('pk', flat=True)
        if indicadores is not None:
            fuera = indicadores_fuera_del_programa(self.programa_pdd_id, indicadores)
            if fuera:
                raise ValidationError({'programa_pdd': (
                    'Estos indicadores PDD de la meta no pertenecen al programa '
                    'elegido: %s.' % ', '.join(str(i) for i in fuera))})


def indicadores_fuera_del_programa(programa_id, indicador_ids):
    """Los indicadores PDD que no tienen al programa entre sus `programas_pdd`.

    Una meta pertenece a un solo programa y aporta a varios indicadores PDD,
    todos de ese programa. Un indicador puede compartirse entre programas, así
    que basta con que el de la meta esté entre los suyos. Sin programa, ningún
    indicador cuadra.
    """
    indicadores = IndicadorPDD.objects.filter(pk__in=list(indicador_ids))
    if programa_id is None:
        # No vale pasarle None al exclude: lo traduce a «sin ningún programa»
        # y dejaría entrar justo a los indicadores huérfanos.
        return list(indicadores)
    return list(indicadores.exclude(programas_pdd__pk=programa_id))


@receiver(m2m_changed, sender=MetaIndicador.indicadores_pdd.through)
def indicadores_pdd_del_programa_de_la_meta(sender, instance, action, reverse, pk_set, **kwargs):
    # Guardia de último recurso para cualquier vía (admin, guiones, cargues).
    # En un formulario conviene validarlo también en su `clean()`, porque una
    # excepción aquí llega como error 500 y no como aviso en el campo.
    if action != 'pre_add':
        return
    if reverse:
        # Se añaden metas desde el indicador: cada meta debe ser de un
        # programa del indicador.
        programas = set(instance.programas_pdd.values_list('pk', flat=True))
        malas = MetaIndicador.objects.filter(pk__in=pk_set).exclude(
            programa_pdd__in=programas)
        if malas.exists():
            raise ValidationError(
                'El indicador PDD %s no pertenece al programa de las metas: %s.'
                % (instance, ', '.join(str(m) for m in malas)))
    else:
        fuera = indicadores_fuera_del_programa(instance.programa_pdd_id, pk_set)
        if fuera:
            raise ValidationError(
                'Estos indicadores PDD no pertenecen al programa de la meta: %s.'
                % ', '.join(str(i) for i in fuera))


class VigenciaMeta(Fechas):
    meta_indicador = models.ForeignKey(MetaIndicador, verbose_name="Meta Indicador", on_delete=models.CASCADE, related_name='vigencias')
    vigencia = models.IntegerField(verbose_name="Vigencia", choices=listado_vigencias)
    valor = models.DecimalField(max_digits=20, decimal_places=3, verbose_name="Valor")

    class Meta:
        verbose_name = "Vigencia de Indicador MGA"
        verbose_name_plural = "Vigencias de Indicadores MGA"
        ordering = ['-vigencia']

    def __str__(self):
        return f"{self.meta_indicador} - {self.vigencia}: {self.valor}"

    def clean(self):
        # Que sea un año ya lo valida el campo; vacía la rechaza él también.
        if self.vigencia is not None and self.vigencia < 2020:
            raise ValidationError('La vigencia debe ser mayor a 2020')


class ODS(Fechas):
    descripcion = models.TextField(verbose_name="Nombre")
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Objetivo de desarrollo sostenible"
        verbose_name_plural="Objetivos de desarrollo sostenible"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


class MetaODS(Fechas):
    ods = models.ForeignKey(ODS, verbose_name="Objetivo de desarrollo sostenible", on_delete=models.SET_NULL, blank=True, null=True)
    descripcion = models.TextField(verbose_name="Nombre")
    # Productos del catalogo del DNP que aportan a la meta: con esta relacion, el ODS de un proyecto
    # se deduce de sus metas y no hace falta registrarlo a mano. Sin texto de ayuda en el formulario
    # (pedido del usuario, 1/12/2026).
    productos_mga = models.ManyToManyField(
        ProductoMGA, verbose_name="Productos MGA", blank=True,
        related_name='metas_ods')
    estado = models.BooleanField(default=True, verbose_name="Estado")

    class Meta:
        verbose_name="Meta ODS"
        verbose_name_plural="Metas ODS"

    def __str__(self):
        try:
            return strip_tags(self.descripcion)
        except:
            return self.descripcion


# 7. Programacion de proyectos en las metas del plan (traida del Access "Seguimiento PDD STO")
#
# Cada fila de tblProyectos era una programacion: un proyecto en una meta y una vigencia,
# con la meta del proyecto para ese ano. Aqui el proyecto queda una sola vez y sus
# programaciones y observaciones cuelgan de el. No es el Proyecto de SIIFWEB: muchos no
# tienen BPIN (iniciativas por gestion, recursos propios), asi que el BPIN es solo un dato.

class TipoBanco(Fechas):
    nombre = models.CharField(max_length=100, unique=True, verbose_name="Nombre")

    class Meta:
        verbose_name = "Tipo de banco"
        verbose_name_plural = "Tipos de banco"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class Departamento(Fechas):
    """El departamento de un municipio, con su region. Sucre casi siempre; los de fuera
    llegan con los proyectos que se ejecutan en otro departamento (una feria, un evento)."""
    nombre = models.CharField(max_length=150, unique=True, verbose_name="Nombre")
    region = models.CharField(max_length=60, blank=True, verbose_name="Región")

    class Meta:
        verbose_name = "Departamento"
        verbose_name_plural = "Departamentos"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class Municipio(Fechas):
    """Los 26 municipios de Sucre, mas "Todo el departamento de Sucre" para los proyectos que lo
    cubren entero, y los de otros departamentos donde se ejecuta algun proyecto.

    Desde el 6/12/2026 el catalogo se lleva en el admin, con el nombre y el departamento de la DIVIPOLA
    del DANE; las cargas no crean municipios. Los de otros departamentos los registro
    herramientas/registrar_municipios_dane.py."""
    nombre = models.CharField(max_length=100, unique=True, verbose_name="Nombre")
    departamento = models.ForeignKey(Departamento, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="municipios", verbose_name="Departamento")

    class Meta:
        verbose_name = "Municipio"
        verbose_name_plural = "Municipios"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class ProgramacionProyectos(Fechas):
    bpin = models.CharField(max_length=20, blank=True, verbose_name="BPIN")
    nombre = models.TextField(verbose_name="Nombre del proyecto")
    tipo_banco = models.ForeignKey(TipoBanco, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="proyectos", verbose_name="Tipo de banco")
    municipios = models.ManyToManyField(Municipio, blank=True, related_name="proyectos",
                                        verbose_name="Municipios")
    # Las vigencias en que el proyecto tiene programacion, separadas por coma ("2024, 2025").
    # Se recalculan desde sus programaciones al guardar en el admin.
    vigencias = models.CharField(max_length=60, blank=True, verbose_name="Vigencias")

    class Meta:
        verbose_name = "Programacion de proyecto"
        verbose_name_plural = "Programacion de proyectos"
        ordering = ("nombre",)

    def __str__(self):
        return f"{self.bpin} - {self.nombre}" if self.bpin else self.nombre

    def vigencias_programadas(self):
        """Las vigencias de sus programaciones, en el formato del campo."""
        anios = sorted({v for v in self.programaciones.values_list("vigencia", flat=True) if v})
        return ", ".join(str(a) for a in anios)

    def actualizar_vigencias(self):
        """Pone al dia el campo con sus programaciones. Lo llaman los dos admins que las
        editan: el del proyecto y el de la meta."""
        vigencias = self.vigencias_programadas()
        if self.vigencias != vigencias:
            self.vigencias = vigencias
            self.save(update_fields=["vigencias", "fecha_actualizacion"])


class ProgramacionMeta(Fechas):
    """El proyecto en una meta del plan y una vigencia, con lo que aporta a esa meta."""
    proyecto = models.ForeignKey(ProgramacionProyectos, on_delete=models.CASCADE,
                                 related_name="programaciones", verbose_name="Proyecto")
    meta = models.ForeignKey(MetaIndicador, on_delete=models.PROTECT,
                             related_name="programaciones_de_proyectos", verbose_name="Meta")
    vigencia = models.IntegerField(choices=listado_vigencias, null=True, blank=True,
                                   verbose_name="Vigencia")
    # Cinco decimales: en Access hay metas viales en kilometros con cuatro (3,0976 km), y
    # con tres se redondeaban. VigenciaMeta.valor sigue con tres, que es lo que trae SUTEC.
    meta_vigencia = models.DecimalField(max_digits=20, decimal_places=5, null=True, blank=True,
                                        verbose_name="Meta de la vigencia")
    # La fila de tblProyectos de la que salio, para rastrear el origen
    id_access = models.PositiveIntegerField(null=True, blank=True, unique=True, editable=False,
                                            verbose_name="Id en Access")

    class Meta:
        verbose_name = "Programacion en meta"
        verbose_name_plural = "Programacion en metas"
        ordering = ("vigencia", "meta__codigo")

    def __str__(self):
        return f"{self.meta.codigo} - {self.vigencia or 'sin vigencia'}: {self.meta_vigencia}"


class ObservacionProyecto(Fechas):
    proyecto = models.ForeignKey(ProgramacionProyectos, on_delete=models.CASCADE,
                                 related_name="observaciones", verbose_name="Proyecto")
    # Las traidas de Access no tenian fecha y quedan vacias; las nuevas llevan la del dia
    fecha = models.DateField(null=True, blank=True, default=timezone.localdate, verbose_name="Fecha")
    texto = models.TextField(verbose_name="Observacion")

    class Meta:
        verbose_name = "Observacion del proyecto"
        verbose_name_plural = "Observaciones del proyecto"
        ordering = ("-fecha", "-id")

    def __str__(self):
        return f"{self.fecha or 'sin fecha'}: {self.texto[:60]}"


# 8 - Seguimiento de las metas: lo que reportan los proyectos, mes a mes

MESES = [(1, "Enero"), (2, "Febrero"), (3, "Marzo"), (4, "Abril"), (5, "Mayo"), (6, "Junio"),
         (7, "Julio"), (8, "Agosto"), (9, "Septiembre"), (10, "Octubre"), (11, "Noviembre"),
         (12, "Diciembre")]


class PeriodoReporte(Fechas):
    """Entre que fechas se puede reportar el seguimiento de una vigencia.

    Cubre el cierre: la vigencia 2026 puede ir del 1 de enero de 2026 al 15 de febrero de
    2027, y en esas semanas de 2027 quedan abiertas dos vigencias a la vez.
    """
    vigencia = models.IntegerField(choices=listado_vigencias, unique=True, verbose_name="Vigencia")
    fecha_inicio = models.DateField(verbose_name="Fecha de inicio del reporte")
    fecha_fin = models.DateField(verbose_name="Fecha de fin del reporte")

    class Meta:
        verbose_name = "Periodo de reporte"
        verbose_name_plural = "Periodos de reporte"
        ordering = ("-vigencia",)

    def __str__(self):
        return f"{self.vigencia}: {self.fecha_inicio:%d/%m/%Y} a {self.fecha_fin:%d/%m/%Y}"

    def clean(self):
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin < self.fecha_inicio:
            raise ValidationError({"fecha_fin": "La fecha de fin no puede ser anterior a la de inicio."})

    def esta_abierto(self, fecha=None):
        fecha = fecha or timezone.localdate()
        return self.fecha_inicio <= fecha <= self.fecha_fin

    @classmethod
    def vigencias_abiertas(cls, fecha=None):
        """Las vigencias que se pueden reportar en esa fecha (hoy, si no se dice)."""
        fecha = fecha or timezone.localdate()
        return list(cls.objects.filter(fecha_inicio__lte=fecha, fecha_fin__gte=fecha)
                    .order_by("vigencia").values_list("vigencia", flat=True))


class SeguimientoMeta(Fechas):
    """Lo que un proyecto reporta en una meta, por vigencia y mes: lo del mes, no el acumulado."""
    meta = models.ForeignKey(MetaIndicador, on_delete=models.PROTECT, related_name="seguimientos",
                             verbose_name="Meta")
    proyecto = models.ForeignKey(ProgramacionProyectos, on_delete=models.CASCADE, related_name="seguimientos",
                                 verbose_name="Proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia")
    mes = models.PositiveSmallIntegerField(choices=MESES, verbose_name="Mes")
    # Cinco decimales, como la meta de la vigencia del proyecto (ProgramacionMeta). Es lo del
    # mes, no el acumulado: lo de la vigencia es la suma de sus meses
    valor = models.DecimalField(max_digits=20, decimal_places=5, verbose_name="Valor",
                                help_text="Lo logrado en el mes, no el acumulado.")
    observacion = models.TextField(blank=True, default="", verbose_name="Observación")
    reportado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                      blank=True, editable=False, related_name="seguimientos_reportados",
                                      verbose_name="Reportado por")

    class Meta:
        verbose_name = "Seguimiento de meta"
        verbose_name_plural = "Seguimiento de metas"
        ordering = ("-vigencia", "-mes", "meta__codigo")
        constraints = [models.UniqueConstraint(fields=["meta", "proyecto", "vigencia", "mes"],
                                               name="seguimiento_unico_por_mes",
                                               violation_error_message="Ya hay un seguimiento de esa meta "
                                               "y ese proyecto para esa vigencia y mes.")]

    def __str__(self):
        return f"{self.meta.codigo} - {self.get_mes_display()} {self.vigencia}: {self.valor}"

    def clean(self):
        errores = {}
        if self.valor is not None and self.valor < 0:
            errores["valor"] = "El valor no puede ser negativo."
        if self.vigencia:
            periodo = PeriodoReporte.objects.filter(vigencia=self.vigencia).first()
            if periodo is None:
                errores["vigencia"] = f"La vigencia {self.vigencia} no tiene periodo de reporte configurado."
            elif not periodo.esta_abierto():
                errores["vigencia"] = (f"El reporte de la vigencia {self.vigencia} está cerrado: se reporta "
                                       f"del {periodo.fecha_inicio:%d/%m/%Y} al {periodo.fecha_fin:%d/%m/%Y}.")
        if self.meta_id and self.proyecto_id:
            programadas = set(ProgramacionMeta.objects.filter(meta_id=self.meta_id, proyecto_id=self.proyecto_id)
                              .values_list("vigencia", flat=True))
            if not programadas:
                errores["proyecto"] = "El proyecto no está programado en esta meta."
            elif self.vigencia and self.vigencia not in programadas and "vigencia" not in errores:
                errores["vigencia"] = (f"El proyecto no está programado en esta meta para la vigencia "
                                       f"{self.vigencia}.")
        if errores:
            raise ValidationError(errores)



# 5 - Catalogo PIIP y formulacion de los proyectos
#
# El catalogo del plan de desarrollo (SectorMGA ... IndicadorMGA) no admite productos
# nuevos: cambiarlo pasa por la Asamblea. Los proyectos se formulan en PIIP con el catalogo
# MGA completo, asi que sus productos e indicadores van aparte. Cada indicador se vincula
# con el del plan, y de alla salen el producto, el programa y el sector del plan.

class VersionCatalogoMGA(Fechas):
    """Una version del catalogo de productos MGA (Julio de 2021, Junio de 2025, Junio de 2026).

    El catalogo PIIP las trae todas: un proyecto viejo pudo formularse con un producto o un
    indicador que ya no esta en la version actual. Las carga la 0031."""
    nombre = models.CharField(max_length=40, unique=True, verbose_name="Nombre")
    fecha = models.DateField(unique=True, verbose_name="Fecha", help_text="Para ordenarlas")

    class Meta:
        verbose_name = "Versión del catálogo MGA"
        verbose_name_plural = "Versiones del catálogo MGA"
        ordering = ("fecha",)

    def __str__(self):
        return self.nombre


class ProductoCatalogo(Fechas):
    """El producto MGA con que se formulo el proyecto: de el cuelga el objetivo especifico.

    Desde el 29/11/2026 es el catalogo MGA completo de las versiones 2021, 2025 y 2026. Su
    descripcion cambia entre versiones: va en DescripcionProductoCatalogo, una por version."""
    codigo = models.CharField(max_length=10, unique=True, verbose_name="Código")
    nombre = models.TextField(verbose_name="Nombre")
    medido_a_traves_de = models.ForeignKey(MedidoATravesDe, on_delete=models.PROTECT, null=True, blank=True,
                                           related_name="productos_catalogo",
                                           verbose_name="Medido a través de")

    class Meta:
        verbose_name = "Producto (catálogo PIIP)"
        verbose_name_plural = "Productos (catálogo PIIP)"
        ordering = ("codigo",)

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class DescripcionProductoCatalogo(Fechas):
    """La descripcion de un producto en una version del catalogo MGA: entre versiones cambia.

    Solo las que tienen texto (en algunas versiones el catalogo la trae vacia)."""
    producto = models.ForeignKey(ProductoCatalogo, on_delete=models.CASCADE, related_name="descripciones",
                                 verbose_name="Producto")
    version = models.ForeignKey(VersionCatalogoMGA, on_delete=models.PROTECT, related_name="descripciones_producto",
                                verbose_name="Versión")
    descripcion = models.TextField(verbose_name="Descripción")

    class Meta:
        verbose_name = "Descripción del producto por versión"
        verbose_name_plural = "Descripciones del producto por versión"
        ordering = ("producto__codigo", "version__fecha")
        constraints = [models.UniqueConstraint(fields=["producto", "version"],
                                               name="una_descripcion_por_producto_y_version")]

    def __str__(self):
        return f"{self.producto.codigo} - {self.version}"


class IndicadorCatalogo(Fechas):
    """Un indicador de producto con que se formulo algun proyecto, y su indicador del plan.

    La homologacion es el vinculo con el plan: por codigo cuando coinciden (lo hacen la
    migracion, la carga y el admin) o a mano cuando no.
    """
    producto = models.ForeignKey(ProductoCatalogo, on_delete=models.PROTECT, related_name="indicadores",
                                 verbose_name="Producto")
    codigo = models.CharField(max_length=12, unique=True, verbose_name="Código")
    nombre = models.TextField(verbose_name="Nombre")
    unidad_medida = models.ForeignKey(UnidadMedida, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="indicadores_catalogo", verbose_name="Unidad de medida")
    indicador_pdd = models.ForeignKey(IndicadorMGA, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="indicadores_piip",
                                      verbose_name="Indicador del plan de desarrollo",
                                      help_text="Con el que se homologa. De él salen producto, programa y "
                                                "sector del plan")
    homologado_por_codigo = models.BooleanField(default=False, editable=False, verbose_name="Por código",
                                                help_text="Homologado solo porque los dos tienen el mismo código")
    observacion = models.TextField(blank=True, default="", verbose_name="Observación",
                                   help_text="Por qué se consideran equivalentes")
    # Del catalogo MGA consolidado (29/11/2026): cada producto tiene un indicador principal, y cada
    # indicador esta en una o varias versiones del catalogo
    principal = models.BooleanField(default=False, verbose_name="Indicador principal")
    versiones = models.ManyToManyField(VersionCatalogoMGA, blank=True, related_name="indicadores",
                                       verbose_name="Versiones del catálogo MGA")

    class Meta:
        verbose_name = "Indicador (catálogo PIIP)"
        verbose_name_plural = "Indicadores (catálogo PIIP)"
        ordering = ("codigo",)

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    @classmethod
    def homologar_por_codigo(cls, indicadores):
        """Vincula cada indicador sin homologar con el del plan de su mismo codigo.

        Solo toca los que no tienen indicador del plan: uno que el equipo homologo a mano
        no se cambia. Devuelve cuantos homologo.
        """
        sin = [i for i in indicadores if i.pk and i.indicador_pdd_id is None]
        del_plan = dict(IndicadorMGA.objects.filter(codigo__in={i.codigo for i in sin})
                        .values_list("codigo", "pk"))
        homologados = []
        for i in sin:
            if i.codigo in del_plan:
                i.indicador_pdd_id, i.homologado_por_codigo = del_plan[i.codigo], True
                homologados.append(i)
        cls.objects.bulk_update(homologados, ["indicador_pdd", "homologado_por_codigo"])
        return len(homologados)


class FormulacionProyecto(Fechas):
    """Lo que el proyecto formulo en PIIP: datos generales e indicadores con sus metas.

    Se carga para todos los BPIN del PIIP. El enlace al proyecto de SIIFWEB se hace por el
    BPIN cuando el proyecto existe; si llega despues, se enlaza al crearse (Proyecto.save).
    Asi se ve que esta en el PIIP y no en SIIFWEB.
    """
    bpin = models.CharField(max_length=25, unique=True, verbose_name="BPIN")
    nombre = models.TextField(blank=True, default="", verbose_name="Nombre del proyecto (PIIP)")
    proyecto = models.OneToOneField(Proyecto, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="formulacion", verbose_name="Proyecto de SIIFWEB")
    reporte = models.ForeignKey(CargaReporte, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="formulaciones", verbose_name="Carga")
    archivo_ficha = models.CharField(max_length=255, blank=True, verbose_name="Ficha del PIIP",
                                     help_text="Archivo de la ficha del proyecto descargada del PIIP")
    # Como los trae el PIIP: el sector y el programa del plan salen de los indicadores
    sector = models.CharField(max_length=255, blank=True, verbose_name="Sector")
    programa = models.CharField(max_length=255, blank=True, verbose_name="Programa")
    vigencia_inicio = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Vigencia de inicio")
    vigencia_fin = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Vigencia de fin")
    objetivo_general = models.TextField(blank=True, default="", verbose_name="Objetivo general")
    problema = models.TextField(blank=True, default="", verbose_name="Problema")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")
    poblacion_afectada = models.PositiveIntegerField(null=True, blank=True, verbose_name="Población afectada")
    poblacion_objetivo = models.PositiveIntegerField(null=True, blank=True, verbose_name="Población objetivo")
    municipios = models.ManyToManyField(Municipio, blank=True, related_name="formulaciones",
                                        verbose_name="Municipios")

    class Meta:
        verbose_name = "Formulación del proyecto (PIIP)"
        verbose_name_plural = "Formulación de los proyectos (PIIP)"
        ordering = ("bpin",)

    def __str__(self):
        return f"Formulación de {self.bpin} - {self.nombre}"


class IndicadorProyecto(Fechas):
    """Un indicador de producto del proyecto. El producto sale del indicador."""

    class Etapa(models.TextChoices):
        PREINVERSION = "preinversion", _("Preinversión")
        INVERSION = "inversion", _("Inversión")
        OPERACION = "operacion", _("Operación")

    class Tipo(models.TextChoices):
        PRINCIPAL = "principal", _("Principal")
        SECUNDARIO = "secundario", _("Secundario")

    formulacion = models.ForeignKey(FormulacionProyecto, on_delete=models.CASCADE, related_name="indicadores",
                                    verbose_name="Formulación")
    indicador = models.ForeignKey(IndicadorCatalogo, on_delete=models.PROTECT, related_name="en_proyectos",
                                  verbose_name="Indicador")
    objetivo_especifico = models.TextField(blank=True, default="", verbose_name="Objetivo específico")
    etapa = models.CharField(max_length=15, choices=Etapa.choices, blank=True, verbose_name="Etapa")
    # Texto libre del formulador: el mismo indicador trae "Número" en un proyecto y
    # "Número de personas" en otro, asi que no es la unidad del catalogo
    unidad_medida = models.CharField(max_length=255, blank=True, verbose_name="Unidad de medida (UMI)")
    tipo = models.CharField(max_length=12, choices=Tipo.choices, blank=True, verbose_name="Tipo de indicador")
    acumula = models.BooleanField(null=True, blank=True, verbose_name="Acumula")
    meta_total = models.DecimalField(max_digits=20, decimal_places=5, null=True, blank=True,
                                     verbose_name="Meta total del indicador")

    class Meta:
        verbose_name = "Indicador del proyecto"
        verbose_name_plural = "Indicadores del proyecto"
        ordering = ("indicador__codigo",)
        constraints = [models.UniqueConstraint(fields=["formulacion", "indicador"],
                                               name="indicador_unico_por_formulacion")]

    def __str__(self):
        return f"{self.formulacion.bpin} - {self.indicador.codigo}"

    @property
    def producto(self):
        return self.indicador.producto


class MetaVigenciaIndicador(Fechas):
    indicador_proyecto = models.ForeignKey(IndicadorProyecto, on_delete=models.CASCADE, related_name="metas",
                                           verbose_name="Indicador del proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia")
    meta = models.DecimalField(max_digits=20, decimal_places=5, verbose_name="Meta de la vigencia")

    class Meta:
        verbose_name = "Meta del indicador por vigencia"
        verbose_name_plural = "Metas del indicador por vigencia"
        ordering = ("vigencia",)
        constraints = [models.UniqueConstraint(fields=["indicador_proyecto", "vigencia"],
                                               name="meta_unica_por_vigencia")]

    def __str__(self):
        return f"{self.indicador_proyecto} - {self.vigencia}: {self.meta}"


# 9 - Programacion financiera: los recursos de cada proyecto por vigencia, fuente y producto
#
# A principios de anio (o durante el anio, si cambian los recursos) el equipo programa cuanto
# va de cada fuente a cada producto del catalogo PIIP en el proyecto. Se diligencia en la
# pantalla "Programacion" del proyecto (siifweb/programacion_financiera.py, la misma de regalias).
# Hasta el 30/11/2026 iba por meta del plan de desarrollo: se cambio al catalogo PIIP porque hay
# proyectos formulados con indicadores que no estan en el plan, y para que sea igual a regalias.

class EntidadAportante(Fechas):
    """Quien pone los recursos de un proyecto: el Departamento, la Nacion, un municipio... Un
    proyecto puede tener recursos de varias, asi que la programacion financiera va por entidad.
    Catalogo que mantiene el equipo; lo usa tambien la app regalias."""
    nombre = models.CharField(max_length=255, unique=True, verbose_name="Nombre")
    nit = models.CharField(max_length=20, blank=True, verbose_name="NIT")

    class Meta:
        verbose_name = "Entidad aportante"
        verbose_name_plural = "Entidades aportantes"
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class ProgramacionFinanciera(Fechas):
    """Cuanto pone cada entidad aportante, de cada fuente, a cada producto del catalogo PIIP del
    proyecto en una vigencia. Como regalias.ProgramacionFinancieraRegalias, que desde el 30/11/2026 no
    va por producto."""
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="programacion_financiera",
                                 verbose_name="Proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia")
    # Vacia solo en lo programado antes de que existiera el campo (27/11/2026): la pantalla no
    # guarda esos valores hasta que se les asigna la entidad
    entidad_aportante = models.ForeignKey(EntidadAportante, on_delete=models.PROTECT, null=True, blank=False,
                                          related_name="programacion_financiera", verbose_name="Entidad aportante")
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="programacion_financiera",
                               verbose_name="Fuente")
    producto = models.ForeignKey(ProductoCatalogo, on_delete=models.PROTECT, related_name="programacion_siifweb",
                                 verbose_name="Producto")
    # 20 digitos: 15 enteros y 5 decimales
    valor = models.DecimalField(max_digits=20, decimal_places=5, verbose_name="Valor")

    class Meta:
        verbose_name = "Programación financiera"
        verbose_name_plural = "Programación financiera"
        ordering = ("proyecto__bpin", "-vigencia", "entidad_aportante__nombre", "fuente__codigo", "producto__codigo")
        constraints = [models.UniqueConstraint(fields=["proyecto", "vigencia", "entidad_aportante", "fuente", "producto"],
                                               name="programacion_financiera_unica",
                                               violation_error_message="Ya hay un valor programado para ese "
                                               "proyecto, vigencia, entidad aportante, fuente y producto.")]

    def __str__(self):
        entidad = self.entidad_aportante or "sin entidad aportante"
        return (f"{self.proyecto.bpin} - {self.vigencia} - {entidad} - {self.fuente.etiqueta} - "
                f"{self.producto.codigo}: {self.valor}")

    def clean(self):
        if self.valor is not None and self.valor < 0:
            raise ValidationError({"valor": "El valor no puede ser negativo."})


# ---------- Programacion fisica y seguimiento fisico (17/12/2026) ----------
# Lo mismo en SIIFWEB y en regalias: primero el listado de indicadores del proyecto, con su meta total; despues lo
# programado por vigencia; y cada mes el avance con sus evidencias. Aqui va lo comun (clases abstractas) y las tablas
# de SIIFWEB; las de regalias, en regalias/models.py. La logica tambien es una sola: siifweb/programacion_fisica.py y
# siifweb/seguimiento_fisico.py.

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


def valor_programado(nombre="Valor", **opciones):
    """20 digitos: 15 enteros y 5 decimales, como la programacion financiera."""
    return models.DecimalField(max_digits=20, decimal_places=5, verbose_name=nombre, **opciones)


class IndicadorProgramadoBase(Fechas):
    """Un indicador del catalogo PIIP en el proyecto, con su meta total, si acumula y si el proyecto se formulo con
    el. La programacion fisica reparte esa meta por vigencia y deberia cuadrar con ella:

    - Si acumula, la suma de las vigencias es la meta total (vias: 4 km en 2025 y 6 en 2026, meta 10).
    - Si no acumula, la meta total es el maximo o el promedio de las vigencias; cualquiera de los dos
      cuadra (decision del usuario, 4/12/2026).

    Lo revisa el boton Verificar de la pestana Fisica; no se exige al guardar. Lo que la base si asegura: un
    indicador una vez por proyecto y meta mayor que cero.

    Cada tabla pone sus llaves: proyecto (related_name="indicadores_programados"), indicador y metas_pdd."""
    acumula = models.BooleanField(verbose_name="Acumula")
    meta_total = valor_programado("Meta total")
    # Sin valor por omision (pedido del usuario, 8/12/2026): el equipo dice cual si y cual no
    formulado = models.BooleanField(verbose_name="El proyecto se formuló con este indicador")

    class Meta:
        abstract = True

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


class ProgramacionFisicaBase(Fechas):
    """Lo que el proyecto programa avanzar de un indicador en una vigencia. El proyecto y el indicador salen del
    indicador programado. Vacio no se guarda: la pantalla lo borra. El cero si (pedido del usuario, 5/12/2026): es
    una vigencia programada como las demas, se le puede reportar avance.

    Cada tabla pone su llave: indicador_programado (related_name="vigencias")."""
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia")
    valor = valor_programado()

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.proyecto.bpin} - {self.vigencia} - {self.indicador.codigo}: {self.valor}"

    @property
    def proyecto(self):
        return self.indicador_programado.proyecto

    @property
    def indicador(self):
        return self.indicador_programado.indicador


class SeguimientoFisicoBase(Fechas):
    """El reporte de un proyecto en un mes de una vigencia (la del reporte), sobre lo programado en una vigencia de
    la programacion fisica (la programada). El avance va por indicador programado y los soportes, aparte.

    En un mes puede haber varios (por ejemplo sobre lo programado en 2025 y en 2026), pero un indicador tiene un solo
    avance por proyecto, vigencia del reporte, mes y vigencia programada (decision del usuario, 1/12/2026): lo revisa
    el formulario (siifweb.seguimiento_fisico), porque esos datos estan en el seguimiento y el indicador en el
    avance. Solo quien lo reporto lo modifica, durante los dias de su PlazoModificacion.

    Cada tabla pone sus llaves: proyecto (related_name="seguimientos_fisicos") y usuario."""
    vigencia = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia del reporte")
    mes = models.IntegerField(choices=Mes.choices, verbose_name="Mes del reporte")
    # Una de las vigencias de la programacion fisica del proyecto; puede ser anterior a la del reporte
    vigencia_programada = models.IntegerField(choices=listado_vigencias, verbose_name="Vigencia programada")

    class Meta:
        abstract = True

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


class AvanceIndicadorBase(Fechas):
    """El avance fisico de un indicador en un seguimiento, en la unidad del indicador. Acumulado en la vigencia
    (decision del usuario, 1/12/2026): se compara directo con la meta de la programacion fisica de esa vigencia. No
    todos los indicadores se reportan cada mes.

    Dos llaves que pone cada tabla (decision del usuario, 7/12/2026): seguimiento (related_name="avances") e
    indicador_programado (related_name="avances", RESTRICT: un indicador con avances no se quita del listado). La
    programacion por vigencia y el avance van sin llave entre ellos: la programacion se cambia libremente. Que el
    indicador sea del proyecto del seguimiento lo asegura el formulario."""
    avance_fisico = valor_programado("Avance físico", validators=[MinValueValidator(0)])

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.seguimiento} - {self.indicador.codigo}: {self.avance_fisico}"

    @property
    def indicador(self):
        """El indicador del catalogo PIIP, por el indicador programado."""
        return self.indicador_programado.indicador


class ProgramacionIndicador(IndicadorProgramadoBase):
    """Un indicador del proyecto de SIIFWEB, con su meta total (17/12/2026, como en regalias). Es la base de la
    programacion por vigencia (ProgramacionFisica) y del avance (AvanceIndicador)."""
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="indicadores_programados",
                                 verbose_name="Proyecto")
    indicador = models.ForeignKey(IndicadorCatalogo, on_delete=models.PROTECT, related_name="programados_siifweb",
                                  verbose_name="Indicador")
    # Las elige el equipo a mano, sin sugerencias. Por MetaPDDIndicador, que protege la meta
    metas_pdd = models.ManyToManyField(MetaIndicador, through="MetaPDDIndicador", blank=True,
                                       related_name="indicadores_siifweb", verbose_name="Metas PDD")

    class Meta:
        verbose_name = "Indicador programado"
        verbose_name_plural = "Indicadores programados"
        ordering = ("proyecto__bpin", "indicador__codigo")
        constraints = [
            models.UniqueConstraint(fields=["proyecto", "indicador"], name="indicador_programado_unico"),
            models.CheckConstraint(condition=models.Q(meta_total__gt=0), name="meta_total_positiva"),
        ]


class MetaPDDIndicador(Fechas):
    """Una meta del plan de desarrollo a la que aporta un indicador programado. Se va con el indicador (CASCADE); la
    meta no se borra mientras la tenga (PROTECT)."""
    indicador_programado = models.ForeignKey(ProgramacionIndicador, on_delete=models.CASCADE,
                                             related_name="metas_pdd_asignadas", verbose_name="Indicador programado")
    meta = models.ForeignKey(MetaIndicador, on_delete=models.PROTECT, related_name="indicadores_siifweb_asignados",
                             verbose_name="Meta PDD")

    class Meta:
        verbose_name = "Meta PDD de un indicador programado"
        verbose_name_plural = "Metas PDD de los indicadores programados"
        ordering = ("indicador_programado", "meta__codigo")
        constraints = [models.UniqueConstraint(fields=["indicador_programado", "meta"], name="meta_pdd_indicador_unica")]

    def __str__(self):
        return f"{self.indicador_programado} - {self.meta.codigo}"


class ProgramacionFisica(ProgramacionFisicaBase):
    """Lo programado de un indicador en una vigencia. Se diligencia en la pestana Fisica de la programacion del
    proyecto. Hasta el 17/12/2026 tenia el proyecto y el indicador aqui; en la base de produccion esas dos columnas
    siguen, vacias en lo nuevo, hasta que se quiten (migracion 0044)."""
    indicador_programado = models.ForeignKey(ProgramacionIndicador, on_delete=models.CASCADE, related_name="vigencias",
                                             verbose_name="Indicador programado")

    class Meta:
        verbose_name = "Programación física"
        verbose_name_plural = "Programación física"
        ordering = ("indicador_programado__proyecto__bpin", "-vigencia", "indicador_programado__indicador__codigo")
        constraints = [
            models.UniqueConstraint(fields=["indicador_programado", "vigencia"], name="programacion_fisica_unica"),
            models.CheckConstraint(condition=models.Q(valor__gte=0), name="programacion_fisica_no_negativa"),
        ]


class SeguimientoFisico(SeguimientoFisicoBase):
    """El seguimiento fisico mensual de un proyecto de SIIFWEB (17/12/2026, como en regalias).

    El que viene del reporte de ejecucion del PIIP lleva su carga en `reporte` y no tiene usuario (23/12/2026):
    volver a cargar el periodo lo reemplaza. El que digita el equipo va sin reporte y la carga no lo toca."""
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="seguimientos_fisicos",
                                 verbose_name="Proyecto")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="seguimientos_siifweb", verbose_name="Usuario")
    reporte = models.ForeignKey(CargaReporte, on_delete=models.PROTECT, null=True, blank=True, editable=False,
                                related_name="seguimientos_fisicos", verbose_name="Reporte")

    class Meta:
        verbose_name = "Seguimiento físico"
        verbose_name_plural = "Seguimiento físico"
        ordering = ("proyecto__bpin", "-vigencia", "-mes", "-vigencia_programada")


class AvanceIndicador(AvanceIndicadorBase):
    seguimiento = models.ForeignKey(SeguimientoFisico, on_delete=models.CASCADE, related_name="avances",
                                    verbose_name="Seguimiento")
    indicador_programado = models.ForeignKey(ProgramacionIndicador, on_delete=models.RESTRICT, related_name="avances",
                                             verbose_name="Indicador programado")

    class Meta:
        verbose_name = "Avance de un indicador"
        verbose_name_plural = "Avances de los indicadores"
        ordering = ("seguimiento", "indicador_programado__indicador__codigo")
        constraints = [models.UniqueConstraint(fields=["seguimiento", "indicador_programado"],
                                               name="avance_indicador_unico")]


def ruta_evidencia(instancia, nombre):
    """proyectos/<bpin>/seguimiento/<vigencia>-<mes>/<archivo>: junto a los soportes del proyecto."""
    s = instancia.seguimiento
    return f"proyectos/{s.proyecto.bpin or 'sin_bpin'}/seguimiento/{s.vigencia}-{s.mes:02d}/{nombre}"


class EvidenciaBase(Fechas):
    """Un archivo que soporta un seguimiento fisico. Se puede repetir, por nombre o por contenido (decision del
    usuario, 1/12/2026); el hash queda como registro. Cada tabla pone seguimiento (related_name="evidencias"),
    evidencia (el archivo, con su ruta) y usuario."""
    descripcion = models.TextField(verbose_name="Descripción de la evidencia")
    # El nombre con que se cargo: el del almacenamiento queda limpio y puede llevar un sufijo
    nombre_archivo = models.CharField(max_length=255, verbose_name="Nombre del archivo")
    hash = models.CharField(max_length=64, verbose_name="Hash del archivo")

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.seguimiento} - {self.nombre_archivo}"


class EvidenciaSeguimiento(EvidenciaBase):
    seguimiento = models.ForeignKey(SeguimientoFisico, on_delete=models.CASCADE, related_name="evidencias",
                                    verbose_name="Seguimiento")
    evidencia = models.FileField(upload_to=ruta_evidencia, max_length=255, verbose_name="Evidencia")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="evidencias_siifweb", verbose_name="Usuario")

    class Meta:
        verbose_name = "Evidencia del seguimiento físico"
        verbose_name_plural = "Evidencias del seguimiento físico"
        ordering = ("seguimiento", "pk")


@receiver(post_save, sender=ProgramacionFinanciera)
@receiver(post_delete, sender=ProgramacionFinanciera)
def actualizar_valor_programado(sender, instance, **kwargs):
    """Al guardar, cambiar o borrar un valor (tambien en un borrado masivo del admin, que
    dispara post_delete por cada fila), el proyecto recalcula su valor programado. Si el
    proyecto se esta borrando, el update no encuentra la fila y no hace nada."""
    proyecto = Proyecto(pk=instance.proyecto_id)
    proyecto.actualizar_valor_programado()


class ObservacionProyectoSiifweb(Fechas):
    """Lo que el equipo anota sobre un proyecto de SIIFWEB. Se escriben y consultan en la
    pantalla "Observaciones" del proyecto. (ObservacionProyecto es otra: la de la programacion
    de proyectos que vino de Access.)

    Pasados DIAS_EDITABLE dias desde que se escribio ya no se modifica ni se borra: queda como
    registro. Lo revisan la pantalla y el admin con `editable`. Solo quien la escribio (`usuario`)
    la modifica o la borra (`es_de`).
    """
    DIAS_EDITABLE = 5
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="observaciones_siifweb",
                                 verbose_name="Proyecto")
    texto = models.TextField(verbose_name="Observación")
    # Quien la agrego (no cambia al editarla). Las escritas antes de este campo quedan vacias
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                editable=False, related_name="observaciones_proyecto", verbose_name="Usuario")

    class Meta:
        verbose_name = "Observación del proyecto (SIIFWEB)"
        verbose_name_plural = "Observaciones del proyecto (SIIFWEB)"
        ordering = ("-fecha_creacion", "-pk")

    def __str__(self):
        return f"{self.proyecto.bpin}: {self.texto[:60]}"

    @property
    def editable_hasta(self):
        return self.fecha_creacion + timedelta(days=self.DIAS_EDITABLE) if self.fecha_creacion else None

    @property
    def editable(self):
        """Se puede modificar o borrar hasta DIAS_EDITABLE dias despues de escrita."""
        return self.editable_hasta is None or timezone.now() <= self.editable_hasta

    def es_de(self, usuario):
        """La escribio ese usuario. Solo quien la escribio la modifica o la borra; las de antes
        del campo usuario no tienen autor y nadie las modifica ni las borra."""
        return self.usuario_id is not None and self.usuario_id == getattr(usuario, "pk", None)


class IntentoFallidoDeIngreso(models.Model):
    """Un ingreso al admin con usuario o clave equivocados (revision de codigo, 5/12/2026). Con cinco del
    mismo usuario en quince minutos, el ingreso de ese usuario queda bloqueado (siifweb/ingreso.py). Al
    ingresar bien se borran los suyos; los de mas de 30 dias se borran solos."""
    usuario = models.CharField(max_length=150, db_index=True, verbose_name="Usuario")
    ip = models.CharField(max_length=64, blank=True, verbose_name="IP")
    fecha = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="Fecha")

    class Meta:
        verbose_name = "Intento fallido de ingreso"
        verbose_name_plural = "Intentos fallidos de ingreso"

    def __str__(self):
        return f"{self.usuario} - {self.fecha:%Y-%m-%d %H:%M}"
