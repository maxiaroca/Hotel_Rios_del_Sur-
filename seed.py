import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hotel_rios_sur.settings')
django.setup()

from reservas.models import Usuario, TipoHabitacion, Habitacion, Huesped

def poblar_datos():
    admin, _ = Usuario.objects.get_or_create(email='admin@hotelriosdelsur.cl', defaults={'rol': Usuario.ROL_ADMIN, 'is_staff': True, 'is_superuser': True})
    admin.set_password('Admin2026*')
    admin.save()

    recepcion, _ = Usuario.objects.get_or_create(email='recepcion@hotelriosdelsur.cl', defaults={'rol': Usuario.ROL_RECEPCION, 'is_staff': True})
    recepcion.set_password('Recepcion2026*')
    recepcion.save()

    cliente_user, _ = Usuario.objects.get_or_create(email='juan.perez@gmail.com', defaults={'rol': Usuario.ROL_CLIENTE})
    cliente_user.set_password('Cliente2026*')
    cliente_user.save()

    huesped, _ = Huesped.objects.get_or_create(
        rut='15555444-3',
        defaults={'nombre_completo': 'Juan Pérez González', 'email': cliente_user.email, 'telefono': '+56912345678', 'usuario': cliente_user}
    )

    t_std, _ = TipoHabitacion.objects.get_or_create(nombre='Estándar Simple', defaults={'descripcion': 'Habitación individual equipada.', 'capacidad_personas': 1, 'precio_base_noche': 45000})
    t_dob, _ = TipoHabitacion.objects.get_or_create(nombre='Doble Matrimonial', defaults={'descripcion': 'Habitación con cama King y vista al lago.', 'capacidad_personas': 2, 'precio_base_noche': 75000})
    t_ste, _ = TipoHabitacion.objects.get_or_create(nombre='Suite Ejecutiva', defaults={'descripcion': 'Suite de lujo con jacuzzi y balcón.', 'capacidad_personas': 4, 'precio_base_noche': 130000})

    Habitacion.objects.get_or_create(numero=101, defaults={'piso': 1, 'tipo': t_std, 'estado': Habitacion.ESTADO_DISPONIBLE})
    Habitacion.objects.get_or_create(numero=102, defaults={'piso': 1, 'tipo': t_dob, 'estado': Habitacion.ESTADO_DISPONIBLE})
    Habitacion.objects.get_or_create(numero=201, defaults={'piso': 2, 'tipo': t_ste, 'estado': Habitacion.ESTADO_DISPONIBLE})

    print("Base de datos poblada exitosamente.")

if __name__ == '__main__':
    poblar_datos()