from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from reservas.forms import ConsultaDisponibilidadForm, ReservaForm
from reservas.models import Habitacion, Huesped, NocheOcupada, Reserva, TipoHabitacion, Usuario


@pytest.fixture
def escenario(db):
    tipo = TipoHabitacion.objects.create(
        nombre='Doble de prueba',
        descripcion='Habitación de uso académico',
        capacidad_personas=2,
        precio_base_noche=75000,
    )
    habitacion = Habitacion.objects.create(
        numero=901,
        piso=9,
        tipo=tipo,
        estado=Habitacion.ESTADO_DISPONIBLE,
    )
    cliente_1 = Usuario.objects.create_user(
        email='cliente1@example.com',
        password='Seguro!2026ClienteA',
        rol=Usuario.ROL_CLIENTE,
    )
    cliente_2 = Usuario.objects.create_user(
        email='cliente2@example.com',
        password='Seguro!2026ClienteB',
        rol=Usuario.ROL_CLIENTE,
    )
    recepcion = Usuario.objects.create_user(
        email='recepcion@example.com',
        password='Seguro!2026Recepcion',
        rol=Usuario.ROL_RECEPCION,
        is_staff=True,
    )
    huesped_1 = Huesped.objects.create(
        rut='18765432-7',
        nombre_completo='Cliente Uno de Prueba',
        email=cliente_1.email,
        telefono='+56912345678',
        usuario=cliente_1,
    )
    huesped_2 = Huesped.objects.create(
        rut='19482736-9',
        nombre_completo='Cliente Dos de Prueba',
        email=cliente_2.email,
        telefono='+56912345679',
        usuario=cliente_2,
    )
    return {
        'tipo': tipo,
        'habitacion': habitacion,
        'cliente_1': cliente_1,
        'cliente_2': cliente_2,
        'recepcion': recepcion,
        'huesped_1': huesped_1,
        'huesped_2': huesped_2,
    }


def crear_reserva(escenario, inicio=5, noches=2):
    ingreso = timezone.localdate() + timedelta(days=inicio)
    return Reserva.objects.create(
        huesped=escenario['huesped_1'],
        habitacion=escenario['habitacion'],
        fecha_ingreso=ingreso,
        fecha_salida=ingreso + timedelta(days=noches),
        cantidad_huespedes=1,
    )


def test_p01_fecha_pasada_rechazada():
    ayer = timezone.localdate() - timedelta(days=1)
    manana = timezone.localdate() + timedelta(days=1)
    form = ConsultaDisponibilidadForm({
        'fecha_ingreso': ayer.isoformat(),
        'fecha_salida': manana.isoformat(),
        'cantidad_personas': '1',
    })
    assert not form.is_valid()
    assert 'fecha_ingreso' in form.errors


@pytest.mark.django_db
def test_p02_contrasena_guardada_como_hash():
    usuario = Usuario.objects.create_user(
        email='seguridad@example.com', password='ClaveDePrueba!2026'
    )
    assert usuario.password != 'ClaveDePrueba!2026'
    assert usuario.check_password('ClaveDePrueba!2026')


@pytest.mark.django_db
def test_p03_cliente_no_abre_gestion_huespedes(client, escenario):
    client.force_login(escenario['cliente_1'])
    response = client.get(reverse('lista_huespedes'))
    assert response.status_code == 302
    assert response.url.endswith(reverse('dashboard'))


@pytest.mark.django_db
def test_p04_cliente_no_consulta_reserva_ajena(client, escenario):
    reserva = crear_reserva(escenario)
    client.force_login(escenario['cliente_2'])
    response = client.get(reverse('detalle_reserva', args=[reserva.pk]))
    assert response.status_code == 302
    assert response.url.endswith(reverse('dashboard'))


@pytest.mark.django_db
def test_p05_reserva_duplicada_rechazada(escenario):
    reserva = crear_reserva(escenario)
    with pytest.raises(ValidationError):
        Reserva.objects.create(
            huesped=escenario['huesped_2'],
            habitacion=escenario['habitacion'],
            fecha_ingreso=reserva.fecha_ingreso + timedelta(days=1),
            fecha_salida=reserva.fecha_salida + timedelta(days=1),
            cantidad_huespedes=1,
        )


@pytest.mark.django_db
def test_p06_capacidad_excedida_rechazada(escenario):
    inicio = timezone.localdate() + timedelta(days=5)
    form = ReservaForm({
        'huesped': escenario['huesped_1'].pk,
        'habitacion': escenario['habitacion'].pk,
        'fecha_ingreso': inicio.isoformat(),
        'fecha_salida': (inicio + timedelta(days=2)).isoformat(),
        'cantidad_huespedes': 3,
    })
    assert not form.is_valid()
    assert 'cantidad_huespedes' in form.errors


@pytest.mark.django_db
def test_p07_cancelacion_solo_por_post(client, escenario):
    reserva = crear_reserva(escenario)
    client.force_login(escenario['cliente_1'])
    response = client.get(reverse('cancelar_reserva', args=[reserva.pk]))
    assert response.status_code == 405
    reserva.refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_PENDIENTE


@pytest.mark.django_db
def test_p08_cancelacion_libera_noches(client, escenario):
    reserva = crear_reserva(escenario)
    NocheOcupada.objects.create(
        habitacion=escenario['habitacion'],
        reserva=reserva,
        fecha=reserva.fecha_ingreso,
    )
    client.force_login(escenario['cliente_1'])
    response = client.post(reverse('cancelar_reserva', args=[reserva.pk]))
    assert response.status_code == 302
    reserva.refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_CANCELADA
    assert not NocheOcupada.objects.filter(reserva=reserva).exists()


@pytest.mark.django_db
def test_p09_cliente_no_cancela_reserva_ajena(client, escenario):
    reserva = crear_reserva(escenario)
    client.force_login(escenario['cliente_2'])
    response = client.post(reverse('cancelar_reserva', args=[reserva.pk]))
    assert response.status_code == 302
    reserva.refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_PENDIENTE


@pytest.mark.django_db
def test_p10_checkin_y_checkout_actualizan_estados(client, escenario):
    reserva = crear_reserva(escenario, inicio=0, noches=1)
    client.force_login(escenario['recepcion'])
    ruta = 'cambiar_estado_reserva'

    assert client.post(reverse(ruta, args=[reserva.pk, 'confirmar'])).status_code == 302
    reserva.refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_CONFIRMADA

    assert client.post(reverse(ruta, args=[reserva.pk, 'checkin'])).status_code == 302
    reserva.refresh_from_db()
    escenario['habitacion'].refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_EN_ESTADIA
    assert escenario['habitacion'].estado == Habitacion.ESTADO_OCUPADA

    assert client.post(reverse(ruta, args=[reserva.pk, 'checkout'])).status_code == 302
    reserva.refresh_from_db()
    escenario['habitacion'].refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_FINALIZADA
    assert escenario['habitacion'].estado == Habitacion.ESTADO_LIMPIEZA


@pytest.mark.django_db
def test_p11_registro_rechaza_contrasena_comun():
    from reservas.forms import RegistroClienteForm

    form = RegistroClienteForm({
        'email': 'debil@example.com',
        'rut': '18765432-7',
        'nombre_completo': 'Persona de Prueba',
        'telefono': '+56912345678',
        'password': 'password',
        'password_confirm': 'password',
        'aceptar_terminos': 'on',
    })
    assert not form.is_valid()
    assert 'password' in form.errors


@pytest.mark.django_db
def test_p12_disponibilidad_descarta_reserva_aunque_falten_noches(client, escenario):
    reserva = crear_reserva(escenario)
    assert not NocheOcupada.objects.filter(reserva=reserva).exists()
    response = client.get(reverse('disponibilidad'), {
        'fecha_ingreso': reserva.fecha_ingreso.isoformat(),
        'fecha_salida': reserva.fecha_salida.isoformat(),
        'cantidad_personas': '1',
    })
    assert response.status_code == 200
    ids = [h.pk for h in response.context['habitaciones']]
    assert escenario['habitacion'].pk not in ids


@pytest.mark.django_db
def test_p13_checkin_anticipado_rechazado(client, escenario):
    reserva = crear_reserva(escenario, inicio=5, noches=2)
    reserva.estado = Reserva.ESTADO_CONFIRMADA
    reserva.save()
    client.force_login(escenario['recepcion'])
    response = client.post(reverse('cambiar_estado_reserva', args=[reserva.pk, 'checkin']))
    assert response.status_code == 302
    reserva.refresh_from_db()
    escenario['habitacion'].refresh_from_db()
    assert reserva.estado == Reserva.ESTADO_CONFIRMADA
    assert escenario['habitacion'].estado == Habitacion.ESTADO_DISPONIBLE
