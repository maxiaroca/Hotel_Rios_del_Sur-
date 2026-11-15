import logging
from datetime import date, timedelta
from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from .models import Usuario, Huesped, Habitacion, TipoHabitacion, Reserva, NocheOcupada
from .forms import RegistroClienteForm, HuespedForm, PerfilHuespedForm, HabitacionForm, ConsultaDisponibilidadForm, ReservaForm


logger = logging.getLogger('django')


def requerir_roles(*roles_permitidos):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')

            if request.user.rol in roles_permitidos or request.user.is_superuser:
                return view_func(request, *args, **kwargs)

            messages.error(
                request,
                'No posee los permisos necesarios para acceder a esta función.'
            )
            return redirect('dashboard')

        return _wrapped_view

    return decorator


def registro_cliente_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegistroClienteForm(request.POST)

        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    user.set_password(form.cleaned_data['password'])
                    user.rol = Usuario.ROL_CLIENTE
                    user.save()

                    Huesped.objects.create(
                        rut=form.cleaned_data['rut'],
                        nombre_completo=form.cleaned_data['nombre_completo'],
                        email=user.email,
                        telefono=form.cleaned_data['telefono'],
                        usuario=user
                    )

                    login(request, user)

                    logger.info(
                        'Nuevo registro y login exitoso: usuario %s',
                        user.pk
                    )

                    messages.success(
                        request,
                        'Registro completado exitosamente.'
                    )

                    return redirect('dashboard')

            except (IntegrityError, ValidationError):
                messages.error(
                    request,
                    'No se pudo completar el registro. Compruebe que el RUT y el correo no estén registrados.'
                )
    else:
        form = RegistroClienteForm()

    return render(
        request,
        'registro.html',
        {'form': form}
    )


@login_required
def dashboard_view(request):
    rol = request.user.rol
    context = {'rol': rol}

    if rol == Usuario.ROL_CLIENTE and not request.user.is_superuser:
        huesped = getattr(request.user, 'huesped', None)

        context['reservas'] = (
            Reserva.objects.filter(
                huesped=huesped
            ).select_related(
                'habitacion',
                'habitacion__tipo'
            ).order_by('-fecha_creacion')
            if huesped else []
        )

    elif rol in [Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN] or request.user.is_superuser:
        context['totales_habitaciones'] = {
            'disponibles': Habitacion.objects.filter(
                estado=Habitacion.ESTADO_DISPONIBLE
            ).count(),
            'ocupadas': Habitacion.objects.filter(
                estado=Habitacion.ESTADO_OCUPADA
            ).count(),
            'limpieza': Habitacion.objects.filter(
                estado=Habitacion.ESTADO_LIMPIEZA
            ).count(),
            'mantenimiento': Habitacion.objects.filter(
                estado=Habitacion.ESTADO_MANTENIMIENTO
            ).count(),
        }

        reservas_list = Reserva.objects.select_related(
            'huesped',
            'habitacion'
        ).order_by('-fecha_creacion')

        paginator = Paginator(reservas_list, 10)
        page_number = request.GET.get('page')

        context['reservas_recientes'] = paginator.get_page(
            page_number
        )

    else:
        messages.error(request, 'Su cuenta no tiene un rol válido.')
        return redirect('landing_page')

    return render(
        request,
        'dashboard.html',
        context
    )


def consulta_disponibilidad_view(request):
    habitaciones_libres = []
    fi, fs, cant = None, None, 1

    if request.method == 'GET' and 'fecha_ingreso' in request.GET:
        form = ConsultaDisponibilidadForm(request.GET)

        if form.is_valid():
            fi = form.cleaned_data['fecha_ingreso']
            fs = form.cleaned_data['fecha_salida']
            cant = form.cleaned_data['cantidad_personas']

            estados_activos = [
                Reserva.ESTADO_PENDIENTE,
                Reserva.ESTADO_CONFIRMADA,
                Reserva.ESTADO_EN_ESTADIA
            ]

            noches_solicitadas = [
                fi + timedelta(days=i)
                for i in range((fs - fi).days)
            ]

            habs_ocupadas_ids = NocheOcupada.objects.filter(
                fecha__in=noches_solicitadas
            ).values_list(
                'habitacion_id',
                flat=True
            )

            reservas_solapadas_ids = Reserva.objects.filter(
                fecha_ingreso__lt=fs,
                fecha_salida__gt=fi,
                estado__in=estados_activos
            ).values_list(
                'habitacion_id',
                flat=True
            )

            habitaciones_libres = Habitacion.objects.filter(
                tipo__capacidad_personas__gte=cant
            ).exclude(
                id__in=habs_ocupadas_ids
            ).exclude(
                id__in=reservas_solapadas_ids
            ).exclude(
                estado=Habitacion.ESTADO_MANTENIMIENTO
            ).exclude(
                estado=Habitacion.ESTADO_LIMPIEZA
            ).select_related('tipo')

            if fi <= timezone.localdate():
                habitaciones_libres = habitaciones_libres.exclude(
                    estado=Habitacion.ESTADO_OCUPADA
                )

    else:
        form = ConsultaDisponibilidadForm()

    return render(
        request,
        'disponibilidad.html',
        {
            'form': form,
            'habitaciones': habitaciones_libres,
            'fecha_ingreso': fi,
            'fecha_salida': fs,
            'cantidad_personas': cant,
        }
    )


@login_required
def crear_reserva_view(request):
    if request.user.rol not in [
        Usuario.ROL_CLIENTE,
        Usuario.ROL_RECEPCION,
        Usuario.ROL_ADMIN
    ] and not request.user.is_superuser:
        messages.error(request, 'No tiene permisos para crear reservas.')
        return redirect('dashboard')

    es_cliente = (
        request.user.rol == Usuario.ROL_CLIENTE
        and not request.user.is_superuser
    )

    fi_str = request.GET.get('fecha_ingreso', '')
    fs_str = request.GET.get('fecha_salida', '')
    hab_id = request.GET.get('habitacion_id', '')

    initial_data = {}

    if fi_str:
        try:
            initial_data['fecha_ingreso'] = date.fromisoformat(fi_str)
        except ValueError:
            pass

    if fs_str:
        try:
            initial_data['fecha_salida'] = date.fromisoformat(fs_str)
        except ValueError:
            pass

    if hab_id:
        try:
            initial_data['habitacion'] = int(hab_id)
        except ValueError:
            pass

    if request.method == 'POST':
        post_data = request.POST.copy()

        if es_cliente:
            huesped = getattr(request.user, 'huesped', None)

            if not huesped:
                messages.error(
                    request,
                    'El perfil de cliente no tiene un registro de huésped asociado.'
                )
                return redirect('dashboard')

            post_data['huesped'] = str(huesped.pk)

        form = ReservaForm(post_data)

        if form.is_valid():
            fi = form.cleaned_data['fecha_ingreso']
            fs = form.cleaned_data['fecha_salida']
            habitacion = form.cleaned_data['habitacion']
            huesped = form.cleaned_data['huesped']

            noches_solicitadas = [
                fi + timedelta(days=i)
                for i in range((fs - fi).days)
            ]

            try:
                with transaction.atomic():
                    hab_locked = Habitacion.objects.select_for_update().select_related(
                        'tipo'
                    ).get(pk=habitacion.pk)

                    if hab_locked.estado in [
                        Habitacion.ESTADO_MANTENIMIENTO,
                        Habitacion.ESTADO_LIMPIEZA
                    ]:
                        form.add_error(
                            'habitacion',
                            'La habitación no está habilitada para recibir huéspedes.'
                        )

                    elif (
                        hab_locked.estado == Habitacion.ESTADO_OCUPADA
                        and fi <= timezone.localdate()
                    ):
                        form.add_error(
                            'habitacion',
                            'La habitación se encuentra ocupada actualmente.'
                        )

                    elif form.cleaned_data['cantidad_huespedes'] > hab_locked.tipo.capacidad_personas:
                        form.add_error(
                            'cantidad_huespedes',
                            'La cantidad de huéspedes supera la capacidad de la habitación.'
                        )

                    else:
                        reservas_solapadas = Reserva.objects.filter(
                            habitacion=hab_locked,
                            fecha_ingreso__lt=fs,
                            fecha_salida__gt=fi,
                            estado__in=[
                                Reserva.ESTADO_PENDIENTE,
                                Reserva.ESTADO_CONFIRMADA,
                                Reserva.ESTADO_EN_ESTADIA
                            ]
                        ).exists()

                        noches_ocupadas = NocheOcupada.objects.filter(
                            habitacion=hab_locked,
                            fecha__in=noches_solicitadas
                        ).exists()

                        if reservas_solapadas or noches_ocupadas:
                            form.add_error(
                                'habitacion',
                                'La habitación ya está reservada para las fechas seleccionadas.'
                            )

                        else:
                            reserva = form.save(commit=False)
                            reserva.huesped = huesped
                            reserva.habitacion = hab_locked
                            reserva.estado = Reserva.ESTADO_PENDIENTE
                            reserva.save()

                            noches_objs = [
                                NocheOcupada(
                                    habitacion=hab_locked,
                                    fecha=noche,
                                    reserva=reserva
                                )
                                for noche in noches_solicitadas
                            ]

                            NocheOcupada.objects.bulk_create(
                                noches_objs
                            )

                            logger.info(
                                'Reserva %s creada exitosamente.',
                                reserva.pk
                            )

                            messages.success(
                                request,
                                f'Reserva #{reserva.pk} creada exitosamente.'
                            )

                            return redirect(
                                'detalle_reserva',
                                reserva_id=reserva.pk
                            )

            except IntegrityError:
                form.add_error(
                    None,
                    'Se produjo un conflicto al crear la reserva. Compruebe nuevamente la disponibilidad.'
                )

            except ValidationError as error:
                form.add_error(
                    None,
                    error.messages
                )

    else:
        form = ReservaForm(initial=initial_data)

        if es_cliente:
            huesped = getattr(request.user, 'huesped', None)

            if huesped:
                form.initial['huesped'] = huesped.pk

    if es_cliente:
        form.fields['huesped'].widget = form.fields['huesped'].hidden_widget()

        huesped = getattr(request.user, 'huesped', None)

        if huesped:
            form.fields['huesped'].queryset = Huesped.objects.filter(
                pk=huesped.pk
            )

    if request.method == 'POST':
        fi_str = request.POST.get('fecha_ingreso', '')
        fs_str = request.POST.get('fecha_salida', '')
        hab_id = request.POST.get('habitacion', '')

    context = {
        'form': form,
        'habitaciones': Habitacion.objects.exclude(
            estado__in=[
                Habitacion.ESTADO_MANTENIMIENTO,
                Habitacion.ESTADO_LIMPIEZA
            ]
        ).select_related('tipo'),
        'huespedes': (
            Huesped.objects.order_by('nombre_completo')
            if not es_cliente else Huesped.objects.none()
        ),
        'fi': fi_str,
        'fs': fs_str,
        'hab_id': hab_id,
    }

    return render(
        request,
        'crear_reservas.html',
        context
    )


@login_required
def detalle_reserva_view(request, reserva_id):
    reserva = get_object_or_404(
        Reserva.objects.select_related(
            'huesped',
            'habitacion',
            'habitacion__tipo'
        ),
        pk=reserva_id
    )

    if request.user.rol == Usuario.ROL_CLIENTE and not request.user.is_superuser:
        huesped = getattr(request.user, 'huesped', None)

        if not huesped or reserva.huesped_id != huesped.pk:
            messages.error(request, 'Acceso denegado.')
            return redirect('dashboard')

    elif request.user.rol not in [
        Usuario.ROL_RECEPCION,
        Usuario.ROL_ADMIN
    ] and not request.user.is_superuser:
        messages.error(request, 'Acceso denegado.')
        return redirect('dashboard')

    return render(
        request,
        'detalle_reserva.html',
        {'reserva': reserva}
    )


@login_required
@require_POST
def cancelar_reserva_view(request, reserva_id):
    es_cliente = (
        request.user.rol == Usuario.ROL_CLIENTE
        and not request.user.is_superuser
    )

    if not es_cliente and request.user.rol not in [
        Usuario.ROL_RECEPCION,
        Usuario.ROL_ADMIN
    ] and not request.user.is_superuser:
        messages.error(request, 'No tiene permisos para cancelar reservas.')
        return redirect('dashboard')

    with transaction.atomic():
        reserva = get_object_or_404(
            Reserva.objects.select_for_update(),
            pk=reserva_id
        )

        if es_cliente:
            huesped = getattr(request.user, 'huesped', None)

            if not huesped or reserva.huesped_id != huesped.pk:
                messages.error(request, 'Acceso denegado.')
                return redirect('dashboard')

            limite_cancelacion = reserva.fecha_ingreso - timedelta(days=2)

            if timezone.localdate() > limite_cancelacion:
                messages.error(request, 'Fuera de plazo para cancelación.')
                return redirect(
                    'detalle_reserva',
                    reserva_id=reserva.pk
                )

        if reserva.estado not in [
            Reserva.ESTADO_PENDIENTE,
            Reserva.ESTADO_CONFIRMADA
        ]:
            messages.error(
                request,
                'No se puede cancelar esta reserva.'
            )
            return redirect(
                'detalle_reserva',
                reserva_id=reserva.pk
            )

        reserva.estado = Reserva.ESTADO_CANCELADA
        reserva.save()

        NocheOcupada.objects.filter(
            reserva=reserva
        ).delete()

        logger.info(
            'Reserva %s cancelada.',
            reserva.pk
        )

        messages.success(
            request,
            f'La reserva #{reserva.pk} ha sido cancelada.'
        )

    return redirect(
        'detalle_reserva',
        reserva_id=reserva.pk
    )


@login_required
@require_POST
@requerir_roles(Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN)
def cambiar_estado_reserva_view(request, reserva_id, accion):
    if accion not in ['confirmar', 'checkin', 'checkout']:
        messages.error(request, 'Acción no válida.')
        return redirect('dashboard')

    with transaction.atomic():
        reserva = get_object_or_404(
            Reserva.objects.select_for_update().select_related(
                'habitacion'
            ),
            pk=reserva_id
        )

        habitacion = Habitacion.objects.select_for_update().get(
            pk=reserva.habitacion_id
        )

        if accion == 'confirmar':
            if reserva.estado != Reserva.ESTADO_PENDIENTE:
                messages.error(
                    request,
                    'Solamente se pueden confirmar reservas pendientes.'
                )
            else:
                reserva.estado = Reserva.ESTADO_CONFIRMADA
                reserva.save()

                messages.success(
                    request,
                    f'Reserva #{reserva.pk} confirmada.'
                )

        elif accion == 'checkin':
            if reserva.estado != Reserva.ESTADO_CONFIRMADA:
                messages.error(
                    request,
                    'La reserva debe estar confirmada para realizar el check-in.'
                )

            elif not (
                reserva.fecha_ingreso <= timezone.localdate() < reserva.fecha_salida
            ):
                messages.error(
                    request,
                    'El check-in debe realizarse dentro del período reservado.'
                )

            elif habitacion.estado != Habitacion.ESTADO_DISPONIBLE:
                messages.error(
                    request,
                    'La habitación no está disponible para realizar el check-in.'
                )

            else:
                reserva.estado = Reserva.ESTADO_EN_ESTADIA
                reserva.fecha_checkin_real = timezone.now()
                reserva.save()

                habitacion.estado = Habitacion.ESTADO_OCUPADA
                habitacion.save()

                messages.success(
                    request,
                    f'Check-in registrado para la reserva #{reserva.pk}.'
                )

        elif accion == 'checkout':
            if reserva.estado != Reserva.ESTADO_EN_ESTADIA:
                messages.error(
                    request,
                    'Solamente se puede realizar check-out de una reserva en estadía.'
                )

            elif habitacion.estado != Habitacion.ESTADO_OCUPADA:
                messages.error(
                    request,
                    'La habitación no tiene un estado válido para realizar el check-out.'
                )

            else:
                reserva.estado = Reserva.ESTADO_FINALIZADA
                reserva.fecha_checkout_real = timezone.now()
                reserva.save()

                habitacion.estado = Habitacion.ESTADO_LIMPIEZA
                habitacion.save()

                NocheOcupada.objects.filter(
                    reserva=reserva,
                    fecha__gte=timezone.localdate()
                ).delete()

                messages.success(
                    request,
                    f'Check-out registrado para la reserva #{reserva.pk}.'
                )

    return redirect(
        'detalle_reserva',
        reserva_id=reserva.pk
    )


@login_required
@requerir_roles(Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN)
def gestion_habitaciones_view(request):
    habitaciones = Habitacion.objects.select_related(
        'tipo'
    ).order_by('numero')

    return render(
        request,
        'gestion_habitaciones.html',
        {'habitaciones': habitaciones}
    )


@login_required
@requerir_roles(Usuario.ROL_ADMIN)
def crear_habitacion_view(request):
    if request.method == 'POST':
        form = HabitacionForm(request.POST)

        if form.is_valid():
            habitacion = form.save(commit=False)

            if habitacion.estado == Habitacion.ESTADO_OCUPADA:
                form.add_error(
                    'estado',
                    'Una habitación nueva no puede crearse como ocupada.'
                )

            else:
                form.save()

                messages.success(
                    request,
                    'Habitación creada exitosamente.'
                )

                return redirect('gestion_habitaciones')

    else:
        form = HabitacionForm()

    return render(
        request,
        'crear_habitacion.html',
        {'form': form}
    )


@login_required
@requerir_roles(Usuario.ROL_ADMIN)
def editar_habitacion_view(request, habitacion_id):
    habitacion = get_object_or_404(
        Habitacion,
        pk=habitacion_id
    )

    if request.method == 'POST':
        form = HabitacionForm(
            request.POST,
            instance=habitacion
        )

        if form.is_valid():
            nuevo_estado = form.cleaned_data['estado']

            with transaction.atomic():
                habitacion_locked = Habitacion.objects.select_for_update().get(
                    pk=habitacion_id
                )

                estadia_activa = Reserva.objects.filter(
                    habitacion=habitacion_locked,
                    estado=Reserva.ESTADO_EN_ESTADIA
                ).exists()

                reservas_activas = Reserva.objects.filter(
                    habitacion=habitacion_locked,
                    estado__in=[
                        Reserva.ESTADO_PENDIENTE,
                        Reserva.ESTADO_CONFIRMADA,
                        Reserva.ESTADO_EN_ESTADIA
                    ]
                ).exists()

                if estadia_activa and nuevo_estado != Habitacion.ESTADO_OCUPADA:
                    form.add_error(
                        'estado',
                        'No puede cambiar el estado de una habitación con una estadía activa.'
                    )

                elif nuevo_estado == Habitacion.ESTADO_OCUPADA and not estadia_activa:
                    form.add_error(
                        'estado',
                        'El estado ocupada se establece mediante el check-in.'
                    )

                elif nuevo_estado == Habitacion.ESTADO_MANTENIMIENTO and reservas_activas:
                    form.add_error(
                        'estado',
                        'No puede enviar a mantenimiento una habitación que tiene reservas activas.'
                    )

                else:
                    habitacion_actualizada = form.save(commit=False)

                    habitacion_locked.numero = habitacion_actualizada.numero
                    habitacion_locked.piso = habitacion_actualizada.piso
                    habitacion_locked.tipo = habitacion_actualizada.tipo
                    habitacion_locked.estado = habitacion_actualizada.estado

                    habitacion_locked.save()

                    messages.success(
                        request,
                        'Habitación actualizada exitosamente.'
                    )

                    return redirect('gestion_habitaciones')

    else:
        form = HabitacionForm(instance=habitacion)

    return render(
        request,
        'editar_habitacion.html',
        {
            'form': form,
            'habitacion': habitacion
        }
    )


@login_required
@require_POST
@requerir_roles(Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN)
def cambiar_estado_habitacion_view(request, habitacion_id):
    nuevo_estado = request.POST.get('nuevo_estado')

    if nuevo_estado not in dict(Habitacion.ESTADOS_CHOICES):
        messages.error(request, 'Estado de habitación no válido.')
        return redirect('gestion_habitaciones')

    with transaction.atomic():
        habitacion = get_object_or_404(
            Habitacion.objects.select_for_update(),
            pk=habitacion_id
        )

        estadia_activa = Reserva.objects.filter(
            habitacion=habitacion,
            estado=Reserva.ESTADO_EN_ESTADIA
        ).exists()

        reservas_activas = Reserva.objects.filter(
            habitacion=habitacion,
            estado__in=[
                Reserva.ESTADO_PENDIENTE,
                Reserva.ESTADO_CONFIRMADA,
                Reserva.ESTADO_EN_ESTADIA
            ]
        ).exists()

        if estadia_activa and nuevo_estado != Habitacion.ESTADO_OCUPADA:
            messages.error(
                request,
                'No se puede modificar una habitación con una estadía activa.'
            )

        elif nuevo_estado == Habitacion.ESTADO_OCUPADA:
            messages.error(
                request,
                'El estado ocupada solamente se establece mediante el check-in.'
            )

        elif nuevo_estado == Habitacion.ESTADO_MANTENIMIENTO and reservas_activas:
            messages.error(
                request,
                'No se puede enviar a mantenimiento una habitación con reservas activas.'
            )

        else:
            habitacion.estado = nuevo_estado
            habitacion.save()

            messages.success(
                request,
                'Estado de habitación actualizado.'
            )

    return redirect('gestion_habitaciones')


@login_required
@requerir_roles(Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN)
def lista_huespedes_view(request):
    query = request.GET.get('q', '').strip()

    if query:
        huespedes = Huesped.objects.filter(
            Q(rut__icontains=query) |
            Q(nombre_completo__icontains=query) |
            Q(email__icontains=query)
        ).order_by('nombre_completo')

    else:
        huespedes = Huesped.objects.all().order_by(
            'nombre_completo'
        )

    return render(
        request,
        'huespedes.html',
        {
            'huespedes': huespedes,
            'query': query
        }
    )


@login_required
@requerir_roles(Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN)
def crear_huesped_view(request):
    if request.method == 'POST':
        form = HuespedForm(request.POST)

        if form.is_valid():
            try:
                with transaction.atomic():
                    huesped = form.save()

                logger.info(
                    'Huésped %s registrado por recepción.',
                    huesped.pk
                )

                messages.success(
                    request,
                    'Huésped registrado exitosamente.'
                )

                return redirect('lista_huespedes')

            except (IntegrityError, ValidationError):
                form.add_error(
                    None,
                    'No se pudo registrar el huésped. Compruebe el RUT y el correo electrónico.'
                )

    else:
        form = HuespedForm()

    return render(
        request,
        'crear_huesped.html',
        {'form': form}
    )


@login_required
@requerir_roles(Usuario.ROL_RECEPCION, Usuario.ROL_ADMIN)
def editar_huesped_view(request, huesped_id):
    huesped = get_object_or_404(
        Huesped,
        pk=huesped_id
    )

    if request.method == 'POST':
        form = HuespedForm(
            request.POST,
            instance=huesped
        )

        if form.is_valid():
            try:
                with transaction.atomic():
                    huesped_actualizado = form.save()

                    if (
                        huesped_actualizado.usuario
                        and huesped_actualizado.usuario.email != huesped_actualizado.email
                    ):
                        usuario = huesped_actualizado.usuario
                        usuario.email = huesped_actualizado.email
                        usuario.username = huesped_actualizado.email
                        usuario.save()

                logger.info(
                    'Huésped %s actualizado por recepción.',
                    huesped_actualizado.pk
                )

                messages.success(
                    request,
                    'Datos del huésped actualizados exitosamente.'
                )

                return redirect('lista_huespedes')

            except (IntegrityError, ValidationError):
                form.add_error(
                    None,
                    'No se pudieron actualizar los datos del huésped.'
                )

    else:
        form = HuespedForm(instance=huesped)

    return render(
        request,
        'editar_huesped.html',
        {
            'form': form,
            'huesped': huesped
        }
    )


@login_required
def perfil_huesped_view(request):
    if request.user.rol != Usuario.ROL_CLIENTE:
        messages.error(
            request,
            'Esta función está destinada a los clientes.'
        )
        return redirect('dashboard')

    huesped = getattr(request.user, 'huesped', None)

    if not huesped:
        messages.error(
            request,
            'No tiene un perfil de huésped asociado.'
        )
        return redirect('dashboard')

    if request.method == 'POST':
        form = PerfilHuespedForm(
            request.POST,
            instance=huesped
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Perfil actualizado exitosamente.'
            )

            return redirect('perfil_huesped')

    else:
        form = PerfilHuespedForm(instance=huesped)

    return render(
        request,
        'perfil_huesped.html',
        {
            'form': form,
            'huesped': huesped
        }
    )


def landing_page_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    return render(
        request,
        'landing_page.html'
    )
