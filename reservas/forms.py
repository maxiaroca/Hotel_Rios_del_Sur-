
import re
from datetime import timedelta
from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import Usuario, Huesped, Habitacion, TipoHabitacion, Reserva


def validar_telefono_chileno(value):
    if value:
        val_clean = value.strip()

        if not val_clean.startswith('+56'):
            raise ValidationError('El teléfono debe comenzar con el código de país chileno (+56).')

        digits = re.sub(r'[^0-9]', '', val_clean[3:])

        if len(digits) != 9:
            raise ValidationError('El número de teléfono chileno debe tener 9 dígitos después de +56 (ej: +56912345678).')


class RegistroClienteForm(forms.ModelForm):
    rut = forms.CharField(
        label='RUT (ej: 12345678-9)',
        max_length=12,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )

    nombre_completo = forms.CharField(
        label='Nombre Completo',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': '100'})
    )

    telefono = forms.CharField(
        label='Teléfono de Contacto (ej: +56912345678)',
        max_length=15,
        validators=[validar_telefono_chileno],
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+569...'})
    )

    password = forms.CharField(
        label='Contraseña',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        min_length=8
    )

    password_confirm = forms.CharField(
        label='Confirmar Contraseña',
        widget=forms.PasswordInput(attrs={'class': 'form-control'})
    )

    aceptar_terminos = forms.BooleanField(
        label='Acepto el tratamiento de mis datos personales para la gestión de reservas',
        required=True
    )

    class Meta:
        model = Usuario
        fields = ['email']

        widgets = {
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

    def clean_email(self):
        email = self.cleaned_data.get('email')

        if email and Usuario.objects.filter(email__iexact=email).exists():
            raise ValidationError('El correo electrónico ya se encuentra registrado en el sistema.')

        if email and Huesped.objects.filter(email__iexact=email).exists():
            raise ValidationError('Este correo ya pertenece a un huésped. Solicite ayuda a recepción para vincular su cuenta.')

        return email

    def clean_nombre_completo(self):
        nombre = self.cleaned_data.get('nombre_completo')

        if nombre and len(nombre) > 100:
            raise ValidationError('El nombre completo no puede superar los 100 caracteres.')

        return nombre

    def clean_rut(self):
        rut = self.cleaned_data.get('rut')

        if rut:
            rut_clean = re.sub(r'[^0-9kK]', '', rut).upper()

            if len(rut_clean) < 8 or len(rut_clean) > 9:
                raise ValidationError('El RUT ingresado no tiene un largo válido.')

            cuerpo = rut_clean[:-1]
            dv = rut_clean[-1]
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
                raise ValidationError('El dígito verificador del RUT es incorrecto.')

            formatted_rut = f"{cuerpo}-{dv}"

            if Huesped.objects.filter(rut=formatted_rut).exists():
                raise ValidationError('Este RUT ya se encuentra registrado como huésped.')

            return formatted_rut

        return rut

    def clean(self):
        cleaned_data = super().clean()

        p1 = cleaned_data.get('password')
        p2 = cleaned_data.get('password_confirm')

        if p1 and p2 and p1 != p2:
            self.add_error('password_confirm', 'Las contraseñas no coinciden.')

        if p1:
            usuario = Usuario(
                email=cleaned_data.get('email') or ''
            )

            try:
                validate_password(p1, user=usuario)
            except ValidationError as error:
                self.add_error('password', error)

        return cleaned_data


class HuespedForm(forms.ModelForm):
    nombre_completo = forms.CharField(
        label='Nombre Completo',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': '100'})
    )

    telefono = forms.CharField(
        label='Teléfono de Contacto (ej: +56912345678)',
        max_length=15,
        validators=[validar_telefono_chileno],
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+569...'})
    )

    aceptar_terminos = forms.BooleanField(
        label='Consentimiento de Protección de Datos Registrado',
        required=True,
        initial=True
    )

    class Meta:
        model = Huesped
        fields = ['rut', 'nombre_completo', 'email', 'telefono']

        widgets = {
            'rut': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance and self.instance.pk:
            self.fields['rut'].disabled = True
            self.fields['rut'].widget.attrs['readonly'] = True
            self.fields.pop('aceptar_terminos', None)

    def clean_nombre_completo(self):
        nombre = self.cleaned_data.get('nombre_completo')

        if nombre and len(nombre) > 100:
            raise ValidationError('El nombre completo no puede superar los 100 caracteres.')

        return nombre

    def clean_email(self):
        email = self.cleaned_data.get('email')

        if email:
            qs = Huesped.objects.filter(email__iexact=email)

            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)

            if qs.exists():
                raise ValidationError('Este correo electrónico ya está asociado a otro huésped.')

            user_qs = Usuario.objects.filter(email__iexact=email)

            if self.instance.pk and self.instance.usuario:
                user_qs = user_qs.exclude(pk=self.instance.usuario.pk)

            if user_qs.exists():
                raise ValidationError('Este correo electrónico ya pertenece a otra cuenta de usuario.')

        return email

    def clean_rut(self):
        if self.instance and self.instance.pk:
            return self.instance.rut

        rut = self.cleaned_data.get('rut')

        if rut:
            rut_clean = re.sub(r'[^0-9kK]', '', rut).upper()

            if len(rut_clean) < 8 or len(rut_clean) > 9:
                raise ValidationError('El RUT ingresado no tiene un largo válido.')

            cuerpo = rut_clean[:-1]
            dv = rut_clean[-1]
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
                raise ValidationError('El dígito verificador del RUT es incorrecto.')

            formatted_rut = f"{cuerpo}-{dv}"

            if Huesped.objects.filter(rut=formatted_rut).exists():
                raise ValidationError('Este RUT ya se encuentra registrado.')

            return formatted_rut

        return rut


class PerfilHuespedForm(forms.ModelForm):
    nombre_completo = forms.CharField(
        label='Nombre Completo',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': '100'})
    )

    telefono = forms.CharField(
        label='Teléfono de Contacto (ej: +56912345678)',
        max_length=15,
        validators=[validar_telefono_chileno],
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+569...'})
    )

    class Meta:
        model = Huesped
        fields = ['nombre_completo', 'telefono']

    def clean_nombre_completo(self):
        nombre = self.cleaned_data.get('nombre_completo')

        if nombre and len(nombre) > 100:
            raise ValidationError('El nombre completo no puede superar los 100 caracteres.')

        return nombre


class HabitacionForm(forms.ModelForm):
    class Meta:
        model = Habitacion
        fields = ['numero', 'piso', 'tipo', 'estado']

        widgets = {
            'numero': forms.NumberInput(attrs={'class': 'form-control'}),
            'piso': forms.NumberInput(attrs={'class': 'form-control'}),
            'tipo': forms.Select(attrs={'class': 'form-control'}),
            'estado': forms.Select(attrs={'class': 'form-control'}),
        }

    def clean_numero(self):
        numero = self.cleaned_data.get('numero')

        if numero is not None:
            if numero <= 0:
                raise ValidationError('El número de habitación debe ser mayor a cero.')

            if numero > 2000:
                raise ValidationError('El número de habitación excede el límite lógico.')

        return numero

    def clean_piso(self):
        piso = self.cleaned_data.get('piso')

        if piso is not None:
            if piso > 200:
                raise ValidationError('El piso excede el límite permitido.')

        return piso


class ConsultaDisponibilidadForm(forms.Form):
    fecha_ingreso = forms.DateField(
        label='Fecha de Ingreso',
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        initial=timezone.localdate
    )

    fecha_salida = forms.DateField(
        label='Fecha de Salida',
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        initial=lambda: timezone.localdate() + timedelta(days=1)
    )

    cantidad_personas = forms.IntegerField(
        label='Cantidad de Personas',
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control'})
    )

    def clean(self):
        cleaned_data = super().clean()

        fi = cleaned_data.get('fecha_ingreso')
        fs = cleaned_data.get('fecha_salida')

        if fi and fs:
            if fi < timezone.localdate():
                self.add_error(
                    'fecha_ingreso',
                    'La fecha de ingreso no puede ser anterior al día de hoy.'
                )

            if fs <= timezone.localdate():
                self.add_error(
                    'fecha_salida',
                    'La fecha de salida debe ser una fecha futura.'
                )

            if fi >= fs:
                self.add_error(
                    'fecha_salida',
                    'La fecha de salida debe ser posterior a la fecha de ingreso.'
                )

            elif (fs - fi).days > 30:
                self.add_error(
                    'fecha_salida',
                    'La estadía máxima permitida es de 30 noches.'
                )

        return cleaned_data


class ReservaForm(forms.ModelForm):
    class Meta:
        model = Reserva
        fields = [
            'huesped',
            'habitacion',
            'fecha_ingreso',
            'fecha_salida',
            'cantidad_huespedes'
        ]

        widgets = {
            'huesped': forms.Select(attrs={'class': 'form-control'}),
            'habitacion': forms.Select(attrs={'class': 'form-control'}),
            'fecha_ingreso': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'fecha_salida': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'cantidad_huespedes': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
        }

    def clean(self):
        cleaned_data = super().clean()

        fi = cleaned_data.get('fecha_ingreso')
        fs = cleaned_data.get('fecha_salida')
        habitacion = cleaned_data.get('habitacion')
        cantidad = cleaned_data.get('cantidad_huespedes')

        if fi and fs:
            if fs <= timezone.localdate():
                self.add_error(
                    'fecha_salida',
                    'La fecha de salida debe ser una fecha futura.'
                )

            if fi >= fs:
                self.add_error(
                    'fecha_salida',
                    'La fecha de salida debe ser posterior a la fecha de ingreso.'
                )

            if fi < timezone.localdate() and not self.instance.pk:
                self.add_error(
                    'fecha_ingreso',
                    'La fecha de ingreso no puede ser anterior al día de hoy.'
                )

            if fi < fs and (fs - fi).days > 30:
                self.add_error(
                    'fecha_salida',
                    'La estadía máxima permitida es de 30 noches.'
                )

        if habitacion and cantidad:
            if cantidad > habitacion.tipo.capacidad_personas:
                self.add_error(
                    'cantidad_huespedes',
                    f'La cantidad de huéspedes excede la capacidad máxima ({habitacion.tipo.capacidad_personas} personas).'
                )

        if habitacion:
            if habitacion.estado == Habitacion.ESTADO_MANTENIMIENTO:
                self.add_error(
                    'habitacion',
                    'La habitación se encuentra en mantenimiento.'
                )

            if habitacion.estado == Habitacion.ESTADO_LIMPIEZA:
                self.add_error(
                    'habitacion',
                    'La habitación se encuentra en limpieza.'
                )

            if habitacion.estado == Habitacion.ESTADO_OCUPADA:
                if fi and fi <= timezone.localdate():
                    self.add_error(
                        'habitacion',
                        'La habitación se encuentra ocupada actualmente.'
                    )

        if habitacion and fi and fs and fi < fs:
            estados_activos = [
                Reserva.ESTADO_PENDIENTE,
                Reserva.ESTADO_CONFIRMADA,
                Reserva.ESTADO_EN_ESTADIA
            ]

            qs = Reserva.objects.filter(
                habitacion=habitacion,
                fecha_ingreso__lt=fs,
                fecha_salida__gt=fi,
                estado__in=estados_activos
            )

            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)

            if qs.exists():
                self.add_error(
                    'habitacion',
                    'La habitación ya se encuentra reservada para las fechas seleccionadas.'
                )

        return cleaned_data
