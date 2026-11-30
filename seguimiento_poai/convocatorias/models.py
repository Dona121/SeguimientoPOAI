"""Convocatorias (30/11/2026): las convocatorias a las que el departamento puede presentar proyectos y
los proyectos que presenta, con sus beneficiarios, metas del plan, fuentes y comentarios.

Los modelos vienen de la app de convocatorias del equipo (Estudio/Django/convocatorias, app
"contenido"), con estos cambios (decisiones del usuario):
- La dependencia es la de los proyectos y las metas (siifweb.DependenciaResponsable); los sectores,
  los del MGA (siifweb.SectorMGA), y los municipios, los del sistema (siifweb.Municipio).
- La ubicacion pasa a paises (catalogo Pais); quienes pueden participar y el publico priorizado,
  de texto a catalogos (Participante y Publico).
- Los indicadores MGA del proyecto van por meta del plan (siifweb.MetaIndicador), y las fuentes de
  financiacion son las del listado unico (siifweb.Fuente).
- Los valores son Decimal(20,5) como el resto del sistema, con su moneda (la app original usaba
  djmoney). La vigencia es de las del sistema (listado_vigencias_metas), no un catalogo.
- Lo que se quita de la app original: sus propias dependencias, sectores, municipios, vigencias,
  indicadores y fuentes (lo reemplazan los de siifweb) y el perfil de usuario por dependencia (el
  acceso es por el rol Convocatorias, que ve todo).
"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from siifweb.models import (DependenciaResponsable, Fechas, Fuente, MetaIndicador, Municipio, SectorMGA,
                            listado_vigencias_metas)


def _valor(nombre, **kwargs):
    # Como la programacion: 20 digitos, 15 enteros y 5 decimales, sin negativos
    return models.DecimalField(max_digits=20, decimal_places=5, validators=[MinValueValidator(0)],
                               verbose_name=nombre, **kwargs)


class Moneda(models.TextChoices):
    COP = "COP", "Pesos colombianos (COP)"
    USD = "USD", "Dólares (USD)"
    EUR = "EUR", "Euros (EUR)"
    # Monedas de los montos de la Matriz de Convocatorias SDP (30/11/2026)
    GBP = "GBP", "Libras esterlinas (GBP)"
    AUD = "AUD", "Dólares australianos (AUD)"
    JPY = "JPY", "Yenes (JPY)"
    NOK = "NOK", "Coronas noruegas (NOK)"


def _moneda():
    return models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.COP, verbose_name="Moneda")


# ---------- Catalogos que mantiene el equipo ----------

class Catalogo(Fechas):
    nombre = models.CharField(max_length=200, unique=True, verbose_name="Nombre")

    class Meta:
        abstract = True
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class Pais(Catalogo):
    class Meta(Catalogo.Meta):
        verbose_name = "País"
        verbose_name_plural = "Países"


class Participante(Catalogo):
    """Quienes pueden participar en una convocatoria (entidades territoriales, universidades...)."""

    class Meta(Catalogo.Meta):
        verbose_name = "Participante"
        verbose_name_plural = "Quiénes pueden participar"


class Publico(Catalogo):
    """El publico priorizado de una convocatoria (mujeres, jovenes, victimas...)."""

    class Meta(Catalogo.Meta):
        verbose_name = "Público priorizado"
        verbose_name_plural = "Públicos priorizados"


class Segmento(Catalogo):
    class Meta(Catalogo.Meta):
        verbose_name = "Segmento"
        verbose_name_plural = "Segmentos"


class ClasificacionAliado(Catalogo):
    class Meta(Catalogo.Meta):
        verbose_name = "Clasificación de aliados"
        verbose_name_plural = "Clasificaciones de aliados"


class Aliado(Catalogo):
    clasificacion = models.ForeignKey(ClasificacionAliado, on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="aliados", verbose_name="Clasificación")

    class Meta(Catalogo.Meta):
        verbose_name = "Aliado"
        verbose_name_plural = "Aliados"


class Responsable(Catalogo):
    """Quien lleva un proyecto de convocatoria."""

    class Meta(Catalogo.Meta):
        verbose_name = "Responsable"
        verbose_name_plural = "Responsables"


class TipoBeneficiario(Catalogo):
    class Meta(Catalogo.Meta):
        verbose_name = "Tipo de beneficiario"
        verbose_name_plural = "Tipos de beneficiario"


# ---------- Convocatoria ----------

def ruta_imagen(instancia, nombre):
    """convocatorias/imagenes/<archivo>. El almacenamiento limpia el nombre (sin tildes ni enes)."""
    return f"convocatorias/imagenes/{nombre}"


class Convocatoria(Fechas):
    class EstadoMonto(models.TextChoices):
        ESPECIFICA = "ES", "Especifica"
        NO_ESPECIFICA = "NE", "No especifica"

    # El estado no se guarda: sale de las fechas (estado)
    ABIERTA, PROXIMA, CERRADA, INCOMPLETA = "Abierta", "Próxima", "Cerrada", "Fechas incompletas"
    ESTADOS = (ABIERTA, PROXIMA, CERRADA, INCOMPLETA)

    nombre = models.TextField(verbose_name="Nombre de la convocatoria")
    objetivo = models.TextField(blank=True, verbose_name="Objetivo")
    dependencias = models.ManyToManyField(DependenciaResponsable, blank=True, related_name="convocatorias",
                                          verbose_name="Dependencias")
    # Quien abre la convocatoria (columna FUENTES de la Matriz de Convocatorias SDP, 30/11/2026).
    # Varios: hay convocatorias que abren dos o tres entidades juntas
    convocantes = models.ManyToManyField(Aliado, blank=True, related_name="convocatorias_que_abre",
                                         verbose_name="Convocantes")
    aliados = models.ManyToManyField(Aliado, blank=True, related_name="convocatorias", verbose_name="Aliados")
    segmentos = models.ManyToManyField(Segmento, blank=True, related_name="convocatorias", verbose_name="Segmentos")
    sectores = models.ManyToManyField(SectorMGA, blank=True, related_name="convocatorias", verbose_name="Sectores MGA")
    paises = models.ManyToManyField(Pais, blank=True, related_name="convocatorias", verbose_name="Países")
    fecha_apertura = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de apertura")
    fecha_cierre = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de cierre")
    estado_monto = models.CharField(max_length=2, choices=EstadoMonto.choices, default=EstadoMonto.NO_ESPECIFICA,
                                    verbose_name="Monto")
    monto = _valor("Valor del monto", null=True, blank=True)
    moneda = _moneda()
    observaciones_monto = models.TextField(blank=True, verbose_name="Observaciones del monto")
    enlace_convocatoria = models.URLField(max_length=500, blank=True, verbose_name="Enlace de la convocatoria")
    enlace_del_actor = models.URLField(max_length=500, blank=True, verbose_name="Enlace del actor")
    contacto = models.EmailField(max_length=300, blank=True, verbose_name="Correo de contacto")
    que_ofrece = models.TextField(blank=True, verbose_name="Qué ofrece")
    quienes_pueden_participar = models.ManyToManyField(Participante, blank=True, related_name="convocatorias",
                                                       verbose_name="Quiénes pueden participar")
    publico_priorizado = models.ManyToManyField(Publico, blank=True, related_name="convocatorias",
                                                verbose_name="Público priorizado")
    imagen = models.ImageField(upload_to=ruta_imagen, max_length=255, blank=True, verbose_name="Imagen de la convocatoria")

    class Meta:
        verbose_name = "Convocatoria"
        verbose_name_plural = "Convocatorias"
        ordering = ("-fecha_cierre", "-pk")

    def __str__(self):
        return self.nombre

    def clean(self):
        errores = {}
        if self.estado_monto == self.EstadoMonto.ESPECIFICA and self.monto is None:
            errores["monto"] = "Si la convocatoria especifica el monto, escriba su valor."
        if self.estado_monto == self.EstadoMonto.NO_ESPECIFICA:
            self.monto = None
        if self.fecha_apertura and self.fecha_cierre and self.fecha_cierre < self.fecha_apertura:
            errores["fecha_cierre"] = "La fecha de cierre no puede ser anterior a la de apertura."
        if errores:
            raise ValidationError(errores)

    def estado(self, ahora=None):
        """Abierta, Proxima, Cerrada o Fechas incompletas, por las fechas (como la app original)."""
        ahora = ahora or timezone.now()
        if not (self.fecha_apertura and self.fecha_cierre):
            return self.INCOMPLETA
        if ahora < self.fecha_apertura:
            return self.PROXIMA
        return self.ABIERTA if ahora <= self.fecha_cierre else self.CERRADA

    def dias_para_el_cierre(self, ahora=None):
        """Dias que faltan para el cierre (0 el mismo dia); None si no tiene fecha de cierre o ya cerro."""
        if not self.fecha_cierre:
            return None
        hoy = timezone.localdate(ahora) if ahora else timezone.localdate()
        dias = (timezone.localtime(self.fecha_cierre).date() - hoy).days
        return dias if dias >= 0 else None


# ---------- Proyecto de una convocatoria ----------

class ProyectoConvocatoria(Fechas):
    """Un proyecto que el departamento presenta a una convocatoria. No es el proyecto de SIIFWEB: el
    BPIN, si lo tiene, es solo un dato."""

    # La etapa no se guarda: es el ultimo paso con fecha (etapa)
    SIN_POSTULAR = "Sin postular"
    PASOS = (("fecha_publicacion_resultados", "Resultados publicados"),
             ("fecha_envio_subsanacion", "Subsanación enviada"),
             ("fecha_solicitud_subsanacion", "Subsanación solicitada"),
             ("fecha_postulacion", "Postulado"))

    convocatoria = models.ForeignKey(Convocatoria, on_delete=models.PROTECT, related_name="proyectos",
                                     verbose_name="Convocatoria")
    nombre = models.TextField(verbose_name="Nombre del proyecto")
    bpin = models.CharField(max_length=25, blank=True, verbose_name="BPIN")
    dependencia = models.ForeignKey(DependenciaResponsable, on_delete=models.PROTECT, null=True, blank=False,
                                    related_name="proyectos_convocatoria", verbose_name="Dependencia")
    responsable = models.ForeignKey(Responsable, on_delete=models.PROTECT, null=True, blank=False,
                                    related_name="proyectos", verbose_name="Responsable")
    municipios = models.ManyToManyField(Municipio, blank=True, related_name="proyectos_convocatoria",
                                        verbose_name="Municipios")
    aliados = models.ManyToManyField(Aliado, blank=True, related_name="proyectos", verbose_name="Aliados")
    fecha_postulacion = models.DateTimeField(null=True, blank=True, verbose_name="Envío de la postulación")
    fecha_solicitud_subsanacion = models.DateTimeField(null=True, blank=True,
                                                       verbose_name="Solicitud de subsanación")
    fecha_envio_subsanacion = models.DateTimeField(null=True, blank=True, verbose_name="Envío de las subsanaciones")
    fecha_publicacion_resultados = models.DateTimeField(null=True, blank=True,
                                                        verbose_name="Publicación de resultados")

    class Meta:
        verbose_name = "Proyecto"
        verbose_name_plural = "Proyectos"
        ordering = ("-pk",)

    def __str__(self):
        return self.nombre

    @property
    def etapa(self):
        """El ultimo paso con fecha: Resultados publicados, Subsanacion enviada, Subsanacion
        solicitada, Postulado o Sin postular."""
        return next((nombre for campo, nombre in self.PASOS if getattr(self, campo)), self.SIN_POSTULAR)


class BeneficiarioProyecto(Fechas):
    proyecto = models.ForeignKey(ProyectoConvocatoria, on_delete=models.CASCADE, related_name="beneficiarios",
                                 verbose_name="Proyecto")
    tipo = models.ForeignKey(TipoBeneficiario, on_delete=models.PROTECT, related_name="beneficiarios",
                             verbose_name="Tipo de beneficiario")
    numero = models.PositiveIntegerField(verbose_name="Número de beneficiarios")

    class Meta:
        verbose_name = "Beneficiario"
        verbose_name_plural = "Beneficiarios"
        ordering = ("tipo__nombre",)
        constraints = [models.UniqueConstraint(fields=["proyecto", "tipo"], name="beneficiario_unico_por_proyecto",
                                               violation_error_message="Ese tipo de beneficiario ya está en el proyecto.")]

    def __str__(self):
        return f"{self.tipo} - {self.numero}"


class MetaProyectoConvocatoria(Fechas):
    """Los indicadores MGA del proyecto: la meta del plan de desarrollo a la que aporta, con lo que
    el proyecto se propone en cada vigencia."""
    proyecto = models.ForeignKey(ProyectoConvocatoria, on_delete=models.CASCADE, related_name="metas",
                                 verbose_name="Proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias_metas, verbose_name="Vigencia")
    meta = models.ForeignKey(MetaIndicador, on_delete=models.PROTECT, related_name="proyectos_convocatoria",
                             verbose_name="Meta del plan")
    valor = _valor("Meta del proyecto")

    class Meta:
        verbose_name = "Indicador MGA"
        verbose_name_plural = "Indicadores MGA"
        ordering = ("vigencia", "meta__codigo")
        constraints = [models.UniqueConstraint(fields=["proyecto", "vigencia", "meta"],
                                               name="meta_de_convocatoria_unica_por_vigencia",
                                               violation_error_message="Esa meta ya está en el proyecto para esa vigencia.")]

    def __str__(self):
        return f"{self.meta.codigo} - {self.vigencia}"


class FuenteProyectoConvocatoria(Fechas):
    proyecto = models.ForeignKey(ProyectoConvocatoria, on_delete=models.CASCADE, related_name="fuentes",
                                 verbose_name="Proyecto")
    vigencia = models.IntegerField(choices=listado_vigencias_metas, verbose_name="Vigencia")
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="proyectos_convocatoria",
                               verbose_name="Fuente")
    valor_comprometido = _valor("Valor comprometido", null=True, blank=True)
    valor_pagado = _valor("Valor pagado", null=True, blank=True)
    moneda = _moneda()

    class Meta:
        verbose_name = "Fuente de financiación"
        verbose_name_plural = "Fuentes de financiación"
        ordering = ("vigencia", "fuente__nombre")
        constraints = [models.UniqueConstraint(fields=["proyecto", "vigencia", "fuente"],
                                               name="fuente_de_convocatoria_unica_por_vigencia",
                                               violation_error_message="Esa fuente ya está en el proyecto para esa vigencia.")]

    def __str__(self):
        return f"{self.fuente} - {self.vigencia}"


class ComentarioConPlazo(Fechas):
    """La logica de los comentarios de regalias: solo quien lo escribio lo modifica o lo borra, y solo
    durante DIAS_EDITABLE dias. Los que no tienen autor (importados de la matriz) nadie los modifica."""
    DIAS_EDITABLE = 5

    class Meta:
        abstract = True

    def __str__(self):
        return f"Comentario del {timezone.localtime(self.fecha_creacion):%d/%m/%Y}" if self.fecha_creacion else "Comentario"

    @property
    def editable_hasta(self):
        return self.fecha_creacion + timedelta(days=self.DIAS_EDITABLE) if self.fecha_creacion else None

    @property
    def editable(self):
        return self.editable_hasta is None or timezone.now() <= self.editable_hasta

    def es_de(self, usuario):
        """Lo escribio ese usuario. Los que no tienen autor nadie los modifica."""
        return self.usuario_id is not None and self.usuario_id == getattr(usuario, "pk", None)


class ComentarioProyectoConvocatoria(ComentarioConPlazo):
    """Lo que el equipo anota sobre un proyecto."""
    proyecto = models.ForeignKey(ProyectoConvocatoria, on_delete=models.CASCADE, related_name="comentarios",
                                 verbose_name="Proyecto")
    texto = models.TextField(verbose_name="Comentario")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="comentarios_convocatorias", verbose_name="Escrito por")

    class Meta:
        verbose_name = "Comentario"
        verbose_name_plural = "Comentarios"
        ordering = ("-fecha_creacion",)


class ComentarioConvocatoria(ComentarioConPlazo):
    """Lo que el equipo anota sobre una convocatoria (30/11/2026); los de la Matriz de Convocatorias SDP
    entran sin autor."""
    convocatoria = models.ForeignKey(Convocatoria, on_delete=models.CASCADE, related_name="comentarios",
                                     verbose_name="Convocatoria")
    texto = models.TextField(verbose_name="Comentario")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="comentarios_de_convocatorias", verbose_name="Escrito por")

    class Meta:
        verbose_name = "Comentario de la convocatoria"
        verbose_name_plural = "Comentarios de las convocatorias"
        ordering = ("-fecha_creacion",)
