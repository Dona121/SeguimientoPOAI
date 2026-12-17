"""Errores encontrados en la revision de codigo del modulo (17/12/2026)."""
from datetime import date
from decimal import Decimal
from unittest import mock

from botocore.exceptions import ClientError, EndpointConnectionError
from django.contrib.auth.models import Permission, User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from s3transfer.exceptions import RetriesExceededError

from cuipo import distribucion, ejecucion, listas, plano, validacion
from cuipo.admin import DistribucionBPINAdmin
from cuipo.models import (CPC, CorteEjecucionGastos, DistribucionBPIN, ProductoCUIPO, ReglaSituacionFondos,
                          SeccionPresupuestal, SituacionFondos, TerceroCUIPO, VersionListas, VigenciaGasto)

from .fabricas import (ENCABEZADO, corte_con, corte_t3, distribuir_manual, fila, formular, homologar, libro_ejecucion,
                       libro_listas, listas_distribucion, preparar_plano)
from .test_plano import PRESUPUESTO

CORTES = "admin:cuipo_corteejecuciongastos_changelist"
DISTRIBUCIONES = "admin:cuipo_distribucionbpin_changelist"


def con_permisos(nombre, *permisos):
    usuario = User.objects.create_user(nombre, f"{nombre}@example.com", "clave", is_staff=True)
    usuario.user_permissions.set(Permission.objects.filter(content_type__app_label="cuipo", codename__in=permisos))
    return usuario


class AccionesConPermiso(TestCase):
    """Las acciones de las listas que escriben piden permiso: con solo ver no salen ni se ejecutan."""

    def setUp(self):
        listas_distribucion()
        formular("202500000039332", "2201006", "2201048")
        self.corte = corte_t3()
        distribucion.precargar(self.corte)
        self.d = DistribucionBPIN.objects.get(corte=self.corte, bpin="202500000039332")
        f, v1 = self.d.filas().get(), VigenciaGasto.objects.get(codigo="1")
        producto = ProductoCUIPO.objects.get(codigo="2201048")
        for campo, valor in (("compromisos", f.rp), ("obligaciones", f.obligacion), ("pagos", f.pago)):
            distribucion.guardar_valor(self.d, f.pk, producto.pk, v1.pk, campo, valor)

    def acciones(self, lista):
        formulario = self.client.get(reverse(lista)).context["action_form"]
        return {valor for valor, _ in formulario.fields["action"].choices} if formulario else set()

    def ejecutar(self, lista, accion, pk):
        return self.client.post(reverse(lista), {"action": accion, "_selected_action": [pk]}, follow=True)

    def test_con_solo_ver_no_se_ejecutan(self):
        self.client.force_login(con_permisos("lector", "view_distribucionbpin", "view_corteejecuciongastos",
                                             "view_versionlistas"))
        self.assertFalse(self.acciones(DISTRIBUCIONES) & {"volver_a_precargar", "validar_seleccionadas"})
        self.assertNotIn("volver_a_procesar", self.acciones(CORTES))
        self.assertNotIn("volver_a_importar", self.acciones("admin:cuipo_versionlistas_changelist"))
        self.ejecutar(DISTRIBUCIONES, "volver_a_precargar", self.d.pk)
        self.assertTrue(DistribucionBPIN.objects.filter(pk=self.d.pk).exists())      # lo digitado sigue ahi
        self.assertEqual(self.d.lineas.count(), 1)

    def test_con_los_permisos_de_la_pantalla_si(self):
        self.client.force_login(con_permisos(
            "equipo", "view_distribucionbpin", "change_distribucionbpin", "add_distribucionbpin", "add_lineacuipo",
            "change_lineacuipo", "delete_lineacuipo", "view_corteejecuciongastos", "change_corteejecuciongastos",
            "view_versionlistas", "change_versionlistas"))
        self.assertLessEqual({"volver_a_precargar", "validar_seleccionadas"}, self.acciones(DISTRIBUCIONES))
        self.assertIn("volver_a_procesar", self.acciones(CORTES))
        self.assertIn("volver_a_importar", self.acciones("admin:cuipo_versionlistas_changelist"))
        self.assertContains(self.ejecutar(DISTRIBUCIONES, "volver_a_precargar", self.d.pk), "1 distribuciones nuevas")


class CorteConDistribuciones(TestCase):
    """Las distribuciones guardan su periodo y sus productos salen de la vigencia del corte."""

    def setUp(self):
        listas_distribucion()
        self.corte = corte_con([fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "0")],
                               fecha_fin=date(2026, 9, 30))
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        self.url = reverse("admin:cuipo_corteejecuciongastos_change", args=(self.corte.pk,))

    def guardar(self, **cambios):
        return self.client.post(self.url, {"vigencia": 2026, "fecha_inicio": "01/01/2026", "fecha_fin": "30/09/2026",
                                           "fecha_descarga": "02/10/2026", "activo": "on", **cambios})

    def test_no_cambia_de_vigencia_ni_de_rango(self):
        distribucion.precargar(self.corte)
        self.assertContains(self.guardar(fecha_fin="30/06/2026"), "no se cambian su vigencia ni sus fechas")
        self.corte.refresh_from_db()
        self.assertEqual(self.corte.fecha_fin, date(2026, 9, 30))
        self.assertEqual(self.guardar(fecha_descarga="05/10/2026").status_code, 302)      # lo demas si se corrige

    def test_sin_distribuciones_si(self):
        self.assertEqual(self.guardar(fecha_fin="30/06/2026").status_code, 302)

    def test_un_corte_con_error_no_se_precarga(self):
        """Al reemplazar el archivo por uno que falla quedan las filas del anterior."""
        CorteEjecucionGastos.objects.filter(pk=self.corte.pk).update(estado=CorteEjecucionGastos.Estado.ERROR)
        self.corte.refresh_from_db()
        with self.assertRaisesMessage(ValueError, "no está procesado"):
            distribucion.precargar(self.corte)
        self.assertFalse(self.corte.distribuciones.exists())


class EstadoAlDia(TestCase):
    """El estado se mira en la base, no en el objeto cargado antes de que otro lo cambiara."""

    def setUp(self):
        listas_distribucion()
        corte = corte_con([fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "202500000039332")],
                          fecha_fin=date(2026, 9, 30))
        formular("202500000039332", "2201006")
        homologar("3", "1.2.4.1.01")
        distribucion.precargar(corte)
        self.ana = User.objects.create_superuser("ana", "ana@example.com", "clave")
        self.luis = User.objects.create_superuser("luis", "luis@example.com", "clave")

    def test_no_se_edita_lo_que_otro_ya_valido(self):
        vieja = DistribucionBPIN.objects.get()
        validacion.cambiar_estado(DistribucionBPIN.objects.get(), "validado", self.ana)
        linea = vieja.lineas.get()
        with self.assertRaisesMessage(ValueError, "no está en borrador"):
            distribucion.guardar_valor(vieja, linea.fila_id, linea.producto_id, linea.vigencia_gasto_id,
                                       "compromisos", "5")

    def test_validar_dos_veces_conserva_quien_valido(self):
        vieja = DistribucionBPIN.objects.get()
        validacion.cambiar_estado(DistribucionBPIN.objects.get(), "validado", self.ana)
        validacion.cambiar_estado(vieja, "validado", self.luis)
        self.assertEqual(DistribucionBPIN.objects.get().validado_por, self.ana)

    def test_no_se_devuelve_lo_que_otro_ya_envio(self):
        validacion.cambiar_estado(DistribucionBPIN.objects.get(), "validado", self.ana)
        vieja = DistribucionBPIN.objects.get()
        validacion.cambiar_estado(DistribucionBPIN.objects.get(), "enviado", self.ana)
        with self.assertRaisesMessage(ValueError, "De enviado no se pasa a borrador"):
            validacion.cambiar_estado(vieja, "borrador", self.luis)

    def test_solo_se_bloquea_la_distribucion(self):
        """Con el orden del modelo la consulta unia el corte y en Postgres lo bloqueaba: editar un BPIN hacia esperar
        a quienes editaban los demas."""
        with CaptureQueriesContext(connection) as consultas:
            self.assertEqual(distribucion.estado_al_dia(DistribucionBPIN(pk=DistribucionBPIN.objects.get().pk)), "borrador")
        self.assertNotIn("cuipo_corteejecuciongastos", consultas[-1]["sql"])

    def test_no_se_vuelve_a_precargar_lo_que_otro_ya_valido(self):
        vieja = DistribucionBPIN.objects.get()
        validacion.cambiar_estado(DistribucionBPIN.objects.get(), "validado", self.ana)
        with self.assertRaisesMessage(ValueError, "solo se vuelve a precargar una distribución en borrador"):
            distribucion.precargar_de_nuevo(vieja)
        self.assertEqual(DistribucionBPIN.objects.get().validado_por, self.ana)

    def test_un_formulario_viejo_no_la_devuelve_a_borrador(self):
        """Luis tiene abierto el formulario en borrador, Ana la valida y Luis guarda sin tocar el estado."""
        d = DistribucionBPIN.objects.get()
        self.client.force_login(self.luis)
        url = reverse("admin:cuipo_distribucionbpin_change", args=(d.pk,))
        formulario = self.client.get(url).context["adminform"].form
        datos = {"estado": formulario["estado"].value(), "lineas-TOTAL_FORMS": "0", "lineas-INITIAL_FORMS": "0"}
        self.assertContains(self.client.get(url), 'name="initial-estado" value="borrador"')
        validacion.cambiar_estado(DistribucionBPIN.objects.get(), "validado", self.ana)
        respuesta = self.client.post(url, {**datos, "initial-estado": "borrador"}, follow=True)
        self.assertContains(respuesta, "El estado cambió mientras tenía abierto el formulario")
        d.refresh_from_db()
        self.assertEqual((d.estado, d.validado_por), ("validado", self.ana))
        self.client.post(url, {"estado": "borrador", "initial-estado": "validado", "lineas-TOTAL_FORMS": "0",
                               "lineas-INITIAL_FORMS": "0"})                      # si la devuelve a proposito, si
        d.refresh_from_db()
        self.assertEqual((d.estado, d.validado_por), ("borrador", None))

    def test_marcar_enviadas_avisa_si_otro_la_devolvio(self):
        d = DistribucionBPIN.objects.get()
        validacion.cambiar_estado(d, "validado", self.ana)
        self.client.force_login(self.ana)
        # La devuelven a borrador despues de leer la lista de validadas y antes de marcarla
        with mock.patch.object(validacion, "estado_al_dia", return_value="borrador"):
            respuesta = self.client.post(reverse("admin:cuipo_corte_plano", args=(d.corte_id,)),
                                         {"marcar_enviadas": "1"}, follow=True)
        self.assertContains(respuesta, "De borrador no se pasa a enviado")
        self.assertContains(respuesta, "Marcadas como enviadas: 0.")


class VigenciasParaRepartir(TestCase):
    def test_la_usada_en_otra_fila_o_producto_se_ofrece(self):
        listas_distribucion()
        formular("202500000029628", "4502034", "4502038")
        corte = corte_t3()
        distribucion.precargar(corte)
        d = DistribucionBPIN.objects.get(corte=corte, bpin="202500000029628")
        f35, f54 = d.filas().get(recurso="35"), d.filas().get(recurso="54")
        p34, p38 = (ProductoCUIPO.objects.get(codigo=c).pk for c in ("4502034", "4502038"))
        v4 = VigenciaGasto.objects.get(codigo="4").pk
        distribucion.agregar_vigencia(d, f35.pk, p34, v4)
        distribucion.agregar_vigencia(d, f54.pk, p38, v4)
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))

        def ofrecidas(f, p):
            respuesta = self.client.get(reverse("admin:cuipo_distribuir_elegir", args=(d.pk,)),
                                        {"campo": "vigencia_gasto", "fila": f.pk, "producto": p})
            return {o.codigo for o in respuesta.context["opciones"]}
        self.assertEqual(ofrecidas(f35, p38), {"1", "4"})
        self.assertEqual(ofrecidas(f35, p34), {"1"})


class CodigosInactivos(TestCase):
    def test_la_seccion_y_la_situacion_inactivas_bloquean(self):
        corte = preparar_plano()
        distribuir_manual(corte)
        self.assertEqual(plano.revisar(corte), [])
        SeccionPresupuestal.objects.filter(codigo="16.0").update(activo=False)
        self.assertIn("la sección 16.0 está inactiva", " ".join(plano.revisar(corte)))
        SeccionPresupuestal.objects.update(activo=True)
        SituacionFondos.objects.filter(codigo="C").update(activo=False)
        self.assertIn("la situación de fondos C está inactiva", " ".join(plano.revisar(corte)))


class PlanoDePresupuesto(TestCase):
    def setUp(self):
        self.corte = preparar_plano()
        distribuir_manual(self.corte)

    def test_un_valor_ilegible_dice_la_linea(self):
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        archivo = SimpleUploadedFile("p.txt", PRESUPUESTO.replace("1000\t900\t800", "1.000,00\t900\t800").encode())
        respuesta = self.client.post(reverse("admin:cuipo_corte_plano", args=(self.corte.pk,)),
                                     {"presupuesto": archivo}, follow=True)
        self.assertContains(respuesta, "Línea 2 del bloque D_EJECUCION_DE_GASTOS")

    def test_las_demas_categorias_quedan_identicas(self):
        """El "..." de Windows (byte 85) leido como latin-1 no es un salto de renglon."""
        texto = PRESUPUESTO.replace("ADMINISTRACION CENTRAL", "ADMINISTRACION\x85 CENTRAL")
        resultado = plano.integrar(texto, self.corte)
        self.assertEqual(resultado.split("\r\n")[:3], texto.split("\r\n")[:3])


class PrefijoDeLaRegla(TestCase):
    def test_repetida_con_punto_final_avisa(self):
        listas_distribucion()
        situacion = SituacionFondos.objects.get(codigo="S")
        ReglaSituacionFondos.objects.create(prefijo_rubro="2.3.1", situacion=situacion)
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        respuesta = self.client.post(reverse("admin:cuipo_reglasituacionfondos_add"),
                                     {"prefijo_rubro": "2.3.1.", "situacion": situacion.pk, "observacion": ""})
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["errors"])
        self.assertEqual(ReglaSituacionFondos.objects.count(), 1)


class ValorFueraDeRango(TestCase):
    def test_se_muestra_el_error_en_la_fila(self):
        listas_distribucion()
        formular("202500000039332", "2201006", "2201048")
        distribucion.precargar(corte_t3())
        d = DistribucionBPIN.objects.get(bpin="202500000039332")
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        datos = {"fila": d.filas().get().pk, "producto": ProductoCUIPO.objects.get(codigo="2201048").pk,
                 "vigencia": VigenciaGasto.objects.get(codigo="1").pk, "campo": "compromisos"}
        for valor in ("1054759012834182726", "1" * 40, "nan", "999999999999999999.999"):       # dos valores pegados juntos, por ejemplo
            respuesta = self.client.post(reverse("admin:cuipo_distribuir_celda", args=(d.pk,)), {**datos, "valor": valor})
            self.assertContains(respuesta, "fuera de rango")
        self.assertFalse(d.lineas.exists())


class VersionSinSuArchivo(TestCase):
    """El archivo guardado puede faltar en el almacenamiento (en local, los que estaban en el bucket)."""

    def setUp(self):
        self.version = VersionListas(nombre="09-2026", estado=VersionListas.Estado.PROCESADO)
        self.version.archivo.save("listas.xlsx", ContentFile(libro_listas().read()), save=True)
        self.version.archivo.storage.delete(self.version.archivo.name)
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))

    def test_se_puede_cambiar_el_nombre(self):
        respuesta = self.client.post(reverse("admin:cuipo_versionlistas_change", args=(self.version.pk,)),
                                     {"nombre": "09-2026 b"})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(VersionListas.objects.get().nombre, "09-2026 b")

    def test_volver_a_importar_lo_avisa(self):
        respuesta = self.client.post(reverse("admin:cuipo_versionlistas_changelist"),
                                     {"action": "volver_a_importar", "_selected_action": [self.version.pk]}, follow=True)
        self.assertContains(respuesta, "su archivo no está en el almacenamiento")
        self.assertEqual(VersionListas.objects.get().estado, VersionListas.Estado.PROCESADO)


class LineaQueYaNoEsta(TestCase):
    """La linea se quito en otra ventana, o su id llega mal."""

    def setUp(self):
        listas_distribucion()
        formular("202500000039332", "2201006", "2201048")
        distribucion.precargar(corte_t3())
        self.d = DistribucionBPIN.objects.get(bpin="202500000039332")
        self.fila, v1 = self.d.filas().get(), VigenciaGasto.objects.get(codigo="1")
        distribucion.guardar_valor(self.d, self.fila.pk, ProductoCUIPO.objects.get(codigo="2201048").pk, v1.pk,
                                   "compromisos", "5")
        self.linea = self.d.lineas.get()
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))

    def url(self, nombre):
        return reverse(f"admin:cuipo_distribuir_{nombre}", args=(self.d.pk,))

    def test_responde_con_la_fila_y_no_con_toda_la_matriz(self):
        """La respuesta reemplaza la fila: con la matriz completa quedaba una pantalla dentro de otra."""
        pantalla = self.client.get(reverse("admin:cuipo_distribuir", args=(self.d.pk,))).content.decode()
        valores = f'"linea": {self.linea.pk}, "fila": {self.fila.pk}'
        self.assertIn(f"hx-vals='{{{valores}}}'", pantalla)                         # quitar
        opciones = self.client.get(self.url("elegir"), {"campo": "cpc", "linea": self.linea.pk}).content.decode()
        self.assertEqual(opciones.count(valores), CPC.objects.count() + 1)            # cada opcion y "Dejar vacío"
        datos = {"linea": self.linea.pk, "fila": self.fila.pk}
        self.linea.delete()
        for nombre, mas in (("quitar", {}), ("cualitativo", {"campo": "cpc", "codigo": "0"})):
            html = self.client.post(self.url(nombre), {**datos, **mas}).content.decode()
            self.assertIn("La línea no es de esta distribución", html)
            self.assertIn(f'id="fila-{self.fila.pk}"', html)
            self.assertNotIn('id="matriz"', html)

    def test_un_id_manipulado_no_es_un_error_500(self):
        self.assertEqual(self.client.post(self.url("quitar"), {"linea": "abc"}).status_code, 200)
        self.assertEqual(self.client.get(self.url("elegir"), {"campo": "cpc", "linea": "abc"}).status_code, 404)


class AntecedentePorVigencia(TestCase):
    def test_cada_linea_toma_la_de_su_vigencia_del_gasto(self):
        """La fila se envio en las vigencias 1 y 4 con CPC distintos: la 1 no lleva el de la 4."""
        listas_distribucion()
        formular("202500000039332", "2201048")
        detalle = [fila(101, "2.3.2.02.02.009", Decimal("100"), "3", "2", "202500000039332")]
        junio = corte_con(detalle, fecha_fin=date(2026, 6, 30))
        distribucion.precargar(junio)
        d = junio.distribuciones.get()
        producto, v4 = ProductoCUIPO.objects.get(codigo="2201048"), VigenciaGasto.objects.get(codigo="4")
        distribucion.cambiar_cualitativo(d, d.lineas.get().pk, "cpc", "85999")
        distribucion.agregar_vigencia(d, d.filas().get().pk, producto.pk, v4.pk)
        DistribucionBPIN.objects.filter(pk=d.pk).update(estado=DistribucionBPIN.Estado.ENVIADO)
        septiembre = corte_con(detalle, fecha_fin=date(2026, 9, 30))
        distribucion.precargar(septiembre)
        nueva = septiembre.distribuciones.get()
        self.assertEqual(nueva.lineas.get().cpc.codigo, "85999")
        distribucion.agregar_vigencia(nueva, nueva.filas().get().pk, producto.pk, v4.pk)
        self.assertEqual(nueva.lineas.get(vigencia_gasto=v4).cpc.codigo, "0")


class PlanoConMarcaDeOrden(TestCase):
    def test_un_plano_que_empieza_por_el_bloque_de_gastos(self):
        """El Bloc de notas pone una marca invisible (BOM) al comienzo: el bloque no se encontraba."""
        corte = preparar_plano()
        distribuir_manual(corte)
        bloque = PRESUPUESTO[PRESUPUESTO.index(ENCABEZADO):]
        self.assertEqual(plano.integrar("\ufeff" + bloque, corte), "\ufeff" + plano.integrar(bloque, corte))


class FormularioDeLaDistribucion(TestCase):
    """El formulario del admin con las lineas, abierto mientras la distribucion cambia por otro lado."""

    def setUp(self):
        listas_distribucion()
        corte = corte_con([fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "202500000039332")],
                          fecha_fin=date(2026, 9, 30))
        formular("202500000039332", "2201006")
        homologar("3", "1.2.4.1.01")
        distribucion.precargar(corte)
        self.d = DistribucionBPIN.objects.get()
        self.linea = self.d.lineas.get()
        self.ana = User.objects.create_superuser("ana", "ana@example.com", "clave")
        self.client.force_login(self.ana)
        self.url = reverse("admin:cuipo_distribucionbpin_change", args=(self.d.pk,))

    def formulario(self):
        """Lo que enviaria el navegador: todos los campos de la pagina, tambien los ocultos."""
        from html.parser import HTMLParser
        datos, seleccion = {}, []

        class Lector(HTMLParser):
            def handle_starttag(self, etiqueta, atributos):
                a = dict(atributos)
                if etiqueta == "input" and a.get("name") and a.get("type") not in ("checkbox", "submit", "file"):
                    datos[a["name"]] = a.get("value") or ""
                elif etiqueta == "select":
                    seleccion[:] = [a.get("name")]
                elif etiqueta == "option" and "selected" in a and seleccion and seleccion[0]:
                    datos[seleccion[0]] = a.get("value") or ""
        Lector().feed(self.client.get(self.url).content.decode())
        return {c: v for c, v in datos.items() if "__prefix__" not in c}

    def digitar(self, campo, valor):
        distribucion.guardar_valor(self.d, self.linea.fila_id, self.linea.producto_id, self.linea.vigencia_gasto_id,
                                   campo, valor)

    def test_guardar_no_devuelve_las_lineas_a_lo_que_tenian_al_abrir(self):
        """Se abre el formulario, se digita en Distribuir, se vuelve atras y se guarda."""
        datos = self.formulario()
        self.digitar("compromisos", "700")
        self.assertEqual(self.client.post(self.url, datos).status_code, 302)
        self.linea.refresh_from_db()
        self.assertEqual(self.linea.compromisos, Decimal("700"))
        datos = self.formulario()
        self.digitar("compromisos", "600")
        self.assertEqual(self.client.post(self.url, {**datos, "lineas-0-pagos": "5"}).status_code, 302)
        self.linea.refresh_from_db()      # solo lo que se cambio en el formulario
        self.assertEqual((self.linea.compromisos, self.linea.pagos, self.linea.origen_valores),
                         (Decimal("600"), Decimal("5"), "manual"))

    def test_otro_la_valida_mientras_se_guarda(self):
        datos = {**self.formulario(), "lineas-0-compromisos": "1"}
        luis = User.objects.create_superuser("luis", "luis@example.com", "clave")
        guardar = DistribucionBPINAdmin.save_form

        def con_validacion(admin, request, form, change):
            validacion.cambiar_estado(DistribucionBPIN.objects.get(), "validado", luis)
            return guardar(admin, request, form, change)
        with mock.patch.object(DistribucionBPINAdmin, "save_form", con_validacion):
            respuesta = self.client.post(self.url, datos, follow=True)
        self.d.refresh_from_db()
        self.linea.refresh_from_db()
        self.assertEqual((self.d.estado, self.d.validado_por), ("validado", luis))
        self.assertEqual(self.linea.compromisos, Decimal("1000"))
        self.assertContains(respuesta, "no se guardaron los cambios de las líneas")

    def test_una_linea_que_se_quito_mientras_tanto_lo_dice(self):
        """El error era del id, que va oculto: la pagina pedia corregir los errores y no mostraba ninguno."""
        v4 = VigenciaGasto.objects.get(codigo="4")
        distribucion.agregar_vigencia(self.d, self.linea.fila_id, self.linea.producto_id, v4.pk)
        datos = self.formulario()
        otra = next(i for i in "01" if datos[f"lineas-{i}-id"] != str(self.linea.pk))
        quitada = "1" if otra == "0" else "0"
        datos[f"lineas-{otra}-pagos"] = "5"
        distribucion.quitar_linea(self.d, self.linea.pk)
        respuesta = self.client.post(self.url, datos)
        self.assertContains(respuesta, "Una de las líneas ya no está en la distribución")
        self.assertEqual(self.d.lineas.get().pagos, 0)
        self.assertEqual(self.client.post(self.url, {**datos, f"lineas-{quitada}-DELETE": "on"}).status_code, 302)
        self.assertEqual(self.d.lineas.get().pagos, 5)         # si tambien se borra aqui, se guarda lo demas

    def test_con_muchas_lineas_se_guarda(self):
        """La del BPIN 0 al 30/09/2026 tiene 54 lineas: con el valor inicial de cada campo pasaba de los 1000 campos
        que acepta Django y respondia un error 400."""
        corte = corte_con([fila(101 + i, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "0") for i in range(54)],
                          fecha_fin=date(2026, 6, 30))
        distribucion.precargar(corte)
        self.url = reverse("admin:cuipo_distribucionbpin_change", args=(corte.distribuciones.get().pk,))
        respuesta = self.client.post(self.url, {**self.formulario(), "lineas-0-pagos": "5"})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(corte.distribuciones.get().lineas.filter(pagos=5).count(), 1)


class CorteSinSuArchivo(TestCase):
    def test_volver_a_procesarlo_no_lo_deja_con_error(self):
        """Como en las versiones de las listas: no se leyo nada nuevo y sus filas siguen siendo las suyas."""
        listas_distribucion()
        corte = corte_con([fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "0")], fecha_fin=date(2026, 9, 30))
        corte.archivo.storage.delete(corte.archivo.name)
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        respuesta = self.client.post(reverse(CORTES), {"action": "volver_a_procesar", "_selected_action": [corte.pk]},
                                     follow=True)
        self.assertContains(respuesta, "su archivo no está en el almacenamiento")
        corte.refresh_from_db()
        self.assertEqual(corte.estado, CorteEjecucionGastos.Estado.PROCESADO)
        self.assertIn("1 distribuciones nuevas", distribucion.precargar(corte))


class AlmacenamientoSinRespuesta(TestCase):
    """El bucket no responde o niega la lectura: sus errores no son OSError y la pagina quedaba en error 500."""
    ERRORES = (EndpointConnectionError(endpoint_url="https://bucket"),
               ClientError({"Error": {"Code": "503"}, "ResponseMetadata": {"HTTPStatusCode": 503}}, "HeadObject"),
               RetriesExceededError(ConnectionResetError()))      # se corta a mitad de la descarga

    def setUp(self):
        listas_distribucion()
        self.detalle = [fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "0")]
        self.corte = corte_con(self.detalle, fecha_fin=date(2026, 9, 30))
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))

    def test_volver_a_procesar_o_a_importar_lo_avisa(self):
        version = VersionListas(nombre="10-2026", estado=VersionListas.Estado.PROCESADO)
        version.archivo.save("listas.xlsx", ContentFile(libro_listas().read()), save=True)
        for lista, accion, registro in ((CORTES, "volver_a_procesar", self.corte),
                                        ("admin:cuipo_versionlistas_changelist", "volver_a_importar", version)):
            for error in self.ERRORES:
                with mock.patch("siifweb.cargas.stream", side_effect=error):
                    respuesta = self.client.post(reverse(lista), {"action": accion, "_selected_action": [registro.pk]},
                                                 follow=True)
                self.assertContains(respuesta, "no se pudo leer su archivo del almacenamiento")
            registro.refresh_from_db()
            self.assertEqual(registro.estado, "OK")

    def test_el_archivo_nuevo_que_no_se_leyo_no_queda_como_procesado(self):
        """Las filas son todavia las del archivo anterior: con ellas no se precarga."""
        nuevo = SimpleUploadedFile("nuevo.xlsx", libro_ejecucion([fila(100, "2", Decimal("7")), self.detalle[0]]))
        with mock.patch("siifweb.cargas.stream", side_effect=self.ERRORES[0]):
            self.client.post(reverse("admin:cuipo_corteejecuciongastos_change", args=(self.corte.pk,)), {
                "vigencia": 2026, "fecha_inicio": "01/01/2026", "fecha_fin": "30/09/2026",
                "fecha_descarga": "02/10/2026", "activo": "on", "archivo": nuevo})
        self.corte.refresh_from_db()
        self.assertEqual(self.corte.estado, CorteEjecucionGastos.Estado.PENDIENTE)
        with self.assertRaisesMessage(ValueError, "no está procesado"):
            distribucion.precargar(self.corte)


class PrecargaRepetida(TestCase):
    def test_dos_a_la_vez_avisa(self):
        """Doble clic en la accion: la segunda empieza antes de que termine la primera."""
        listas_distribucion()
        corte = corte_con([fila(101, "2.3.2.02.02.009", Decimal("1000"), "3", "2", "0")], fecha_fin=date(2026, 9, 30))
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))

        def la_otra(*_):
            DistribucionBPIN.objects.create(corte=corte, periodo="10909", bpin="0", regla="sin_bpin")
            return {}
        with mock.patch.object(distribucion, "productos_piip", la_otra):
            respuesta = self.client.post(reverse(CORTES), {"action": "precargar_distribucion",
                                                           "_selected_action": [corte.pk]}, follow=True)
        self.assertContains(respuesta, "otra precarga de este corte")


class RecursosDeLaFuente(TestCase):
    def test_el_mismo_recurso_en_dos_vigencias_es_uno(self):
        """La homologacion es por vigencia: al hacer la de 2027 cada recurso salia contado dos veces."""
        listas_distribucion()
        for recurso, vigencia in (("3", 2025), ("3", 2026), ("7", 2026)):
            homologar(recurso, "1.2.4.1.01", vigencia=vigencia)
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        lista = self.client.get(reverse("admin:cuipo_fuentecuipo_changelist")).context["cl"].result_list
        self.assertEqual({f.codigo: f.n for f in lista if f.n}, {"1.2.4.1.01": 2})

    def test_el_buscador_las_ofrece_por_codigo(self):
        """Al contar los recursos se perdia el orden de la lista: las 231 salian revueltas, de 20 en 20."""
        listas_distribucion()
        self.client.force_login(User.objects.create_superuser("admin", "admin@example.com", "clave"))
        opciones = self.client.get(reverse("admin:autocomplete"), {
            "app_label": "cuipo", "model_name": "homologacionfuente", "field_name": "fuente_cuipo"}).json()["results"]
        codigos = [o["text"].split(" - ")[0] for o in opciones]
        self.assertEqual(codigos, ["1.2.1.0.00", "1.2.3.3.03", "1.2.4.1.01", "1.3.3.3.20"])


class HojaVacia(TestCase):
    def test_no_deja_inactiva_toda_la_lista(self):
        version = VersionListas.objects.create(nombre="09-2026")
        self.assertTrue(listas.procesar(version, libro_listas()), version.mensaje)
        activos = TerceroCUIPO.objects.filter(activo=True).count()
        self.assertFalse(listas.procesar(version, libro_listas(Tercero=[["Código", "Entidad"]])))
        self.assertIn('La hoja "Tercero" no trae códigos', version.mensaje)
        self.assertEqual(TerceroCUIPO.objects.filter(activo=True).count(), activos)
