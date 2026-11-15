from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Usuario, TipoHabitacion, Habitacion, Huesped, Reserva, NocheOcupada


# Register your models here.

@admin.register(Usuario)
class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'rol', 'is_staff', 'is_active')
    list_filter = ('rol', 'is_staff', 'is_active')
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Información Personal', {'fields': ('first_name', 'last_name')}),
        ('Permisos y Rol', {'fields': ('rol', 'is_active', 'is_staff', 'is_superuser')}),
    )
    ordering = ('email',)
    search_fields = ('email',)

@admin.register(TipoHabitacion)
class TipoHabitacionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'capacidad_personas', 'precio_base_noche')

@admin.register(Habitacion)
class HabitacionAdmin(admin.ModelAdmin):
    list_display = ('numero', 'piso', 'tipo', 'estado')
    list_filter = ('estado', 'tipo', 'piso')

@admin.register(Huesped)
class HuespedAdmin(admin.ModelAdmin):
    list_display = ('rut', 'nombre_completo', 'email', 'fecha_consentimiento')
    search_fields = ('rut', 'nombre_completo', 'email')

@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ('id', 'huesped', 'habitacion', 'fecha_ingreso', 'fecha_salida', 'estado', 'monto_total')
    list_filter = ('estado', 'fecha_ingreso')
    search_fields = ('huesped__rut', 'huesped__nombre_completo', 'habitacion__numero')

@admin.register(NocheOcupada)
class NocheOcupadaAdmin(admin.ModelAdmin):
    list_display = ('habitacion', 'fecha', 'reserva')
    list_filter = ('fecha',)