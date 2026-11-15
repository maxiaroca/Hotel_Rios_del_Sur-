from django.urls import path
from django.contrib.auth import views as auth_views
from . import views


urlpatterns = [
    path('', views.landing_page_view, name='landing_page'),
    path('registro/', views.registro_cliente_view, name='registro'),
    path('login/', auth_views.LoginView.as_view(template_name='login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('disponibilidad/', views.consulta_disponibilidad_view, name='disponibilidad'),
    path('perfil/', views.perfil_huesped_view, name='perfil_huesped'),

    path('reservas/crear/', views.crear_reserva_view, name='crear_reserva'),
    path('reservas/<int:reserva_id>/', views.detalle_reserva_view, name='detalle_reserva'),
    path('reservas/<int:reserva_id>/cancelar/', views.cancelar_reserva_view, name='cancelar_reserva'),
    path('reservas/<int:reserva_id>/<str:accion>/', views.cambiar_estado_reserva_view, name='cambiar_estado_reserva'),

    path('huespedes/', views.lista_huespedes_view, name='lista_huespedes'),
    path('huespedes/crear/', views.crear_huesped_view, name='crear_huesped'),
    path('huespedes/<int:huesped_id>/editar/', views.editar_huesped_view, name='editar_huesped'),

    path('habitaciones/', views.gestion_habitaciones_view, name='gestion_habitaciones'),
    path('habitaciones/crear/', views.crear_habitacion_view, name='crear_habitacion'),
    path('habitaciones/<int:habitacion_id>/editar/', views.editar_habitacion_view, name='editar_habitacion'),
    path('habitaciones/<int:habitacion_id>/estado/', views.cambiar_estado_habitacion_view, name='cambiar_estado_habitacion'),
]
