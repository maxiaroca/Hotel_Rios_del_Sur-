# Sistema de Gestión Hotel Ríos del Sur

**Evaluación 3 — Ingeniería de Software**  
**Estudiante:** Maximiliano Aroca  
**Docente:** Cristian Mauricio Carrasco Venegas  
**Fecha de entrega:** 16 de noviembre de 2026

## Descripción

Prototipo funcional de un sistema de gestión hotelera desarrollado con Django y MySQL. Permite administrar huéspedes, habitaciones y reservas, consultar disponibilidad, cancelar reservas y realizar los procesos de check-in y check-out. Está preparado para ejecutarse **localmente**, con fines académicos; no es una aplicación desplegada en producción.

## Tecnologías utilizadas

- Python y Django 5.2.17: lógica, modelos, formularios, rutas y autenticación.
- MySQL: almacenamiento de datos.
- phpMyAdmin: administración e importación de la base de datos.
- HTML, CSS y Bootstrap: estructura y diseño adaptable de la interfaz.
- JavaScript: funciones interactivas puntuales de la interfaz.

## Funcionalidades principales

- Registro e inicio de sesión de clientes.
- Acceso diferenciado por roles: cliente, recepción y administración.
- Registro, consulta y edición de huéspedes desde recepción.
- Actualización del perfil del cliente.
- Registro y edición de habitaciones, con estados disponible, ocupada, limpieza y mantenimiento.
- Consulta de disponibilidad por fechas y cantidad de personas.
- Creación, consulta, confirmación y cancelación de reservas.
- Check-in y check-out.
- Validaciones de RUT, fechas, capacidad, reservas coincidentes y permisos de acceso.

## Estructura principal

```text
hotel_rios_sur/
├── hotel_rios_sur/       Configuración general y rutas principales
├── reservas/             Modelos, vistas, formularios, rutas, plantillas y migraciones
├── static/               Archivos estáticos, si corresponde
├── manage.py             Comandos de administración de Django
├── requirements.txt      Dependencias de Python
├── README.md             Instrucciones del proyecto
└── hotel_rios_del_sur.sql  Exportación de la base de datos 
```

## Requisitos previos

1. Python 3 compatible con Django 5.2.
2. MySQL en funcionamiento (por ejemplo, mediante XAMPP).
3. phpMyAdmin para importar el archivo SQL.
4. Conexión para instalar las dependencias la primera vez.

## Instalación en Windows

### 1. Obtener el código

Descargar el repositorio desde GitHub con **Code > Download ZIP** y descomprimirlo, o clonarlo mediante Git. Abrir una terminal en la carpeta que contiene `manage.py`.

### 2. Instalar dependencias

```powershell
python -m pip install -r requirements.txt
```

### 3. Preparar MySQL

Iniciar MySQL y abrir phpMyAdmin. Crear una base de datos llamada `hotel_rios_del_sur` con codificación `utf8mb4` e importar el archivo `hotel_rios_del_sur.sql` desde la pestaña **Importar**, si se entrega una exportación completa.

La configuración local utilizada en `hotel_rios_sur/settings.py` es:

```python
'ENGINE': 'django.db.backends.mysql',
'NAME': 'hotel_rios_del_sur',
'USER': 'root',
'PASSWORD': '',
'HOST': 'localhost',
'PORT': '3306'
```

Si el laboratorio utiliza una contraseña de MySQL diferente, ajustar `USER`, `PASSWORD`, `HOST` o `PORT` según corresponda.

### 4. Aplicar migraciones

Si se importa una base de datos completa **con tablas y el historial `django_migrations`**, ejecutar:

```powershell
python manage.py migrate
```

Si no se importa el SQL y la base de datos está vacía, crear las tablas mediante las migraciones existentes:

```powershell
python manage.py migrate
```

**Importante:** no usar `makemigrations` como sustituto de las migraciones entregadas. Tampoco ejecutar `migrate --fake` sin comprobar el estado de la base de datos. Si se importa una estructura SQL sin historial de migraciones, pueden producirse conflictos por tablas existentes.

### 5. Ejecutar el sistema

```powershell
python manage.py check
python manage.py runserver
```

Abrir en el navegador:

- Página principal: http://127.0.0.1:8000/
- Registro: http://127.0.0.1:8000/registro/
- Inicio de sesión: http://127.0.0.1:8000/login/
- Disponibilidad: http://127.0.0.1:8000/disponibilidad/
- Administración Django: http://127.0.0.1:8000/admin/

Para detener el servidor, presionar **Ctrl+C** en la terminal.

## Usuarios y roles

- **Cliente:** consulta disponibilidad y administra sus propias reservas y perfil.
- **Recepción:** registra o edita huéspedes, gestiona reservas, check-in y check-out y actualiza estados operativos de habitaciones.
- **Administrador:** también crea y edita habitaciones y administra el sistema.

Si se importa la base de datos de prueba, las cuentas existentes se conservarán. Las contraseñas no se incluyen en este README. Si se parte de una base de datos vacía, puede crearse un administrador con:

```powershell
python manage.py createsuperuser
```
