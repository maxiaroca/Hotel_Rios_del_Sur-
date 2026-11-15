
import re
from django.contrib.auth.models import AbstractUser, BaseUserManager, Group, Permission
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def validar_rut_chileno(value):
    rut_clean = re.sub(r'[^0-9kK]', '', str(value))
    if len(rut_clean) < 8 or len(rut_clean) > 9:
        raise ValidationError('El RUT ingresado no tiene un largo válido.')

    cuerpo = rut_clean[:-1]
    dv = rut_clean[-1].upper()
    suma = 0
    multiplicador = 2

    for c in reversed(cuerpo):
        suma += int(c) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1

    resto = suma % 11
    dv_esperado = 11 - resto

    if dv_esperado == 11:
        dv_calc = '0'
    elif dv_esperado == 10:
        dv_calc = 'K'
    else:
        dv_calc = str(dv_esperado)

    if dv != dv_calc:
        raise ValidationError('El RUT ingresado no es válido.')


class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('El usuario debe tener un correo electrónico válido.')

        email = self.normalize_email(email)
        extra_fields.setdefault('username', email)

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('rol', 'ADMIN')
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('El superusuario debe tener is_staff=True.')

        if extra_fields.get('is_superuser') is not True:
            raise ValueError('El superusuario debe tener is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


class Usuario(AbstractUser):
    ROL_CLIENTE = 'CLIENTE'
    ROL_RECEPCION = 'RECEPCION'
    ROL_ADMIN = 'ADMIN'

    ROLES_CHOICES = [
        (ROL_CLIENTE, 'Cliente'),
        (ROL_RECEPCION, 'Recepcionista'),
        (ROL_ADMIN, 'Administrador'),
    ]

    email = models.EmailField('Correo Electrónico', unique=True)

    rol = models.CharField(
        'Rol de Usuario',
        max_length=20,
        choices=ROLES_CHOICES,
        default=ROL_CLIENTE
    )

    groups = models.ManyToManyField(
        Group,
        verbose_name='groups',
        blank=True,
        help_text='The user this user belongs to.',
        related_name='reservas_usuario_set',
        related_query_name='reservas_usuario',
    )

    user_permissions = models.ManyToManyField(
        Permission,
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name='reservas_usuario_set',
        related_query_name='reservas_usuario',
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = UsuarioManager()

    def save(self, *args, **kwargs):
        if self.email:
            self.email = Usuario.objects.normalize_email(self.email)
            self.username = self.email
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} ({self.get_rol_display()})"


class TipoHabitacion(models.Model):
    nombre = models.CharField(
        'Nombre del Tipo',
        max_length=50,
        unique=True
    )

    descripcion = models.TextField(
        'Descripción',
        blank=True
    )

    capacidad_personas = models.PositiveIntegerField(
        'Capacidad Máxima',
        default=2,
        validators=[
            MinValueValidator(
                1,
                message='La capacidad debe ser al menos 1 persona.'
            )
        ]
    )

    precio_base_noche = models.DecimalField(
        'Precio Base por Noche ($)',
        max_digits=10,
        decimal_places=0
    )

    class Meta:
        verbose_name = 'Tipo de Habitación'
        verbose_name_plural = 'Tipos de Habitaciones'

    def clean(self):
        super().clean()

        if self.precio_base_noche is not None and self.precio_base_noche < 0:
            raise ValidationError({
                'precio_base_noche': 'El precio no puede ser negativo.'
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre} (Capacidad: {self.capacidad_personas} pers. - ${self.precio_base_noche:,.0f}/noche)"


class Habitacion(models.Model):
    ESTADO_DISPONIBLE = 'DISPONIBLE'
    ESTADO_OCUPADA = 'OCUPADA'
    ESTADO_LIMPIEZA = 'LIMPIEZA'
    ESTADO_MANTENIMIENTO = 'MANTENIMIENTO'

    ESTADOS_CHOICES = [
        (ESTADO_DISPONIBLE, 'Disponible'),
        (ESTADO_OCUPADA, 'Ocupada'),
        (ESTADO_LIMPIEZA, 'Limpieza'),
        (ESTADO_MANTENIMIENTO, 'Mantenimiento'),
    ]

    numero = models.PositiveIntegerField(
        'Número de Habitación',
        unique=True
    )

    piso = models.PositiveIntegerField(
        'Piso',
        default=1
    )

    tipo = models.ForeignKey(
        TipoHabitacion,
        on_delete=models.PROTECT,
        related_name='habitaciones'
    )

    estado = models.CharField(
        'Estado Actual',
        max_length=20,
        choices=ESTADOS_CHOICES,
        default=ESTADO_DISPONIBLE
    )

    class Meta:
        verbose_name = 'Habitación'
        verbose_name_plural = 'Habitaciones'

    def __str__(self):
        return f"Habitación {self.numero} (Piso {self.piso}) - {self.tipo.nombre} [{self.get_estado_display()}]"


class Huesped(models.Model):
    rut = models.CharField(
        'RUT / Documento',
        max_length=12,
        unique=True,
        validators=[validar_rut_chileno]
    )

    nombre_completo = models.CharField(
        'Nombre Completo',
        max_length=150
    )

    email = models.EmailField(
        'Correo Electrónico',
        unique=True
    )

    telefono = models.CharField(
        'Teléfono de Contacto',
        max_length=20,
        blank=True
    )

    fecha_consentimiento = models.DateTimeField(
        'Fecha Consentimiento Datos',
        auto_now_add=True
    )

    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='huesped'
    )

    class Meta:
        verbose_name = 'Huésped'
        verbose_name_plural = 'Huéspedes'

    def clean(self):
        super().clean()

        if self.rut:
            rut_clean = re.sub(r'[^0-9kK]', '', str(self.rut)).upper()
            self.rut = f"{rut_clean[:-1]}-{rut_clean[-1]}"

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre_completo} (RUT: {self.rut})"


class Reserva(models.Model):
    ESTADO_PENDIENTE = 'PENDIENTE'
    ESTADO_CONFIRMADA = 'CONFIRMADA'
    ESTADO_EN_ESTADIA = 'EN_ESTADIA'
    ESTADO_FINALIZADA = 'FINALIZADA'
    ESTADO_CANCELADA = 'CANCELADA'

    ESTADOS_CHOICES = [
        (ESTADO_PENDIENTE, 'Pendiente de Confirmación'),
        (ESTADO_CONFIRMADA, 'Confirmada'),
        (ESTADO_EN_ESTADIA, 'En Estadía (Check-In Realizado)'),
        (ESTADO_FINALIZADA, 'Finalizada (Check-Out Realizado)'),
        (ESTADO_CANCELADA, 'Cancelada'),
    ]

    huesped = models.ForeignKey(
        Huesped,
        on_delete=models.PROTECT,
        related_name='reservas'
    )

    habitacion = models.ForeignKey(
        Habitacion,
        on_delete=models.PROTECT,
        related_name='reservas'
    )

    fecha_ingreso = models.DateField(
        'Fecha de Ingreso'
    )

    fecha_salida = models.DateField(
        'Fecha de Salida'
    )

    cantidad_huespedes = models.PositiveIntegerField(
        'Cantidad de Huéspedes',
        default=1,
        validators=[
            MinValueValidator(
                1,
                message='Debe registrarse al menos un huésped.'
            )
        ]
    )

    monto_total = models.DecimalField(
        'Monto Total ($)',
        max_digits=12,
        decimal_places=0,
        default=0
    )

    estado = models.CharField(
        'Estado de la Reserva',
        max_length=20,
        choices=ESTADOS_CHOICES,
        default=ESTADO_PENDIENTE
    )

    fecha_creacion = models.DateTimeField(
        'Fecha de Creación',
        auto_now_add=True
    )

    fecha_checkin_real = models.DateTimeField(
        'Fecha/Hora Real Check-In',
        null=True,
        blank=True
    )

    fecha_checkout_real = models.DateTimeField(
        'Fecha/Hora Real Check-Out',
        null=True,
        blank=True
    )

    class Meta:
        verbose_name = 'Reserva'
        verbose_name_plural = 'Reservas'

    def clean(self):
        super().clean()

        if self.fecha_ingreso and self.fecha_salida:
            if self.fecha_ingreso >= self.fecha_salida:
                raise ValidationError({
                    'fecha_salida': 'La fecha de salida debe ser posterior a la fecha de ingreso.'
                })

            if self.fecha_ingreso < timezone.localdate() and not self.pk:
                raise ValidationError({
                    'fecha_ingreso': 'La fecha de ingreso no puede ser anterior al día de hoy.'
                })

        if self.habitacion_id and self.cantidad_huespedes:
            if self.cantidad_huespedes > self.habitacion.tipo.capacidad_personas:
                raise ValidationError({
                    'cantidad_huespedes': f'La habitación excede la capacidad máxima ({self.habitacion.tipo.capacidad_personas} personas).'
                })

        if (
            self.habitacion_id
            and self.fecha_ingreso
            and self.fecha_salida
            and self.estado in [
                self.ESTADO_PENDIENTE,
                self.ESTADO_CONFIRMADA,
                self.ESTADO_EN_ESTADIA
            ]
        ):
            qs = Reserva.objects.filter(
                habitacion_id=self.habitacion_id,
                fecha_ingreso__lt=self.fecha_salida,
                fecha_salida__gt=self.fecha_ingreso,
                estado__in=[
                    self.ESTADO_PENDIENTE,
                    self.ESTADO_CONFIRMADA,
                    self.ESTADO_EN_ESTADIA
                ]
            )

            if self.pk:
                qs = qs.exclude(pk=self.pk)

            if qs.exists():
                raise ValidationError(
                    'La habitación ya se encuentra reservada para las fechas seleccionadas.'
                )

    def save(self, *args, **kwargs):
        if self.fecha_ingreso and self.fecha_salida and self.habitacion_id:
            if not self.pk:
                noches = (self.fecha_salida - self.fecha_ingreso).days

                if noches > 0:
                    self.monto_total = noches * self.habitacion.tipo.precio_base_noche

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Reserva #{self.pk or 'Nueva'} - Hab. {self.habitacion.numero} ({self.huesped.nombre_completo}) [{self.estado}]"


class NocheOcupada(models.Model):
    habitacion = models.ForeignKey(
        Habitacion,
        on_delete=models.CASCADE,
        related_name='noches_ocupadas'
    )

    fecha = models.DateField(
        'Fecha de la Noche'
    )

    reserva = models.ForeignKey(
        Reserva,
        on_delete=models.CASCADE,
        related_name='noches_bloqueadas'
    )

    class Meta:
        verbose_name = 'Noche Ocupada'
        verbose_name_plural = 'Noches Ocupadas'
        unique_together = ('habitacion', 'fecha')

    def __str__(self):
        return f"Hab. {self.habitacion.numero} ocupada noche {self.fecha} (Reserva #{self.reserva.id})"
