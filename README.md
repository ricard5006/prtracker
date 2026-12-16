# PR Tracker

Aplicación web multiusuario para registrar, consultar y compartir récords personales (PR) y progresos de CrossFit o gimnasio.

Cada atleta inicia sesión con Google, registra sus resultados —con o sin entrenamiento— y la aplicación calcula automáticamente sus récords por movimiento y modalidad. El perfil y los resultados son **privados por defecto**; solo se muestran públicamente los logros que el usuario marque como públicos y el perfil que decida abrir.

---

## Funcionalidades

- **Acceso con Google** mediante `django-allauth`; registro público y sin contraseña.
- **Perfil independiente del correo**: nombre público único (`/u/usuario`), nombre visible, foto por URL, biografía y zona horaria.
- **Biblioteca inicial** con *Deadlift* y *Back Squat*; cada usuario puede crear movimientos personalizados (Power Snatch, Double Unders, Box Jumps, etc.).
- **Seis tipos de medición**: peso, repeticiones, tiempo, distancia, rondas y calorías. Unidades admitidas: kg/lb, reps, s/min, m/km, rounds, cal/kcal.
- **Registro rápido** de un resultado sin crear sesión, o asociado a una sesión de entrenamiento.
- **PR automáticos** calculados desde el historial, separados por modalidad:
  - Peso: `1RM`, `3RM`, `5RM`, etc.
  - Repeticiones: series *unbroken* y series con cortes compiten por separado.
  - Tiempo: gana el menor tiempo; el resto de tipos, el mayor valor.
- **Historial completo**, edición y eliminación con recálculo automático de PR.
- **Estadísticas** con evolución por movimiento/modalidad y gráficas Chart.js.
- **Privacidad en dos niveles**: perfil público/privado y resultado público/privado. El backend filtra siempre los datos, no el frontend.
- **Movimientos archivables** sin borrar el historial; los movimientos del sistema se archivan solo para el usuario que lo decide.
- **API REST v1** con paginación, filtros y endpoints públicos.
- **Panel de administración Django** para usuarios, catálogo, sesiones y resultados.
- **Interfaz responsive en español**, con Bootstrap 5, Chart.js y recursos estáticos servidos localmente (sin CDN).

---

## Stack

| Componente | Tecnología |
| --- | --- |
| Lenguaje | Python 3.12+ (probado con 3.14) |
| Backend | Django 6 + Django REST Framework |
| Autenticación | Google OAuth 2.0 con django-allauth |
| Base de datos | PostgreSQL 16 en contenedores (Podman) y producción; SQLite si desarrollas sin contenedores |
| Frontend | Plantillas Django, Bootstrap 5, Chart.js |
| Estáticos | WhiteNoise |
| Contenedores | Podman + podman-compose (`Containerfile` y `compose.yaml`) |
| Producción | Gunicorn + Nginx + HTTPS |

---

## Estructura del proyecto

```
PRT/
├── config/
│   ├── settings/
│   │   ├── base.py          # configuración común
│   │   ├── dev.py           # desarrollo (SQLite, login demo)
│   │   └── prod.py          # producción (PostgreSQL, HTTPS, seguridad)
│   ├── api_urls.py          # API REST v1
│   └── urls.py
├── apps/
│   ├── accounts/            # usuario por email, login y landing
│   ├── profiles/            # perfil, privacidad, dashboard y perfil público
│   ├── movements/           # catálogo, movimientos personalizados y archivado
│   ├── training/            # sesiones de entrenamiento
│   └── performance/         # resultados, PR, estadísticas y servicios de negocio
├── templates/
├── static/
├── scripts/
│   ├── container-entrypoint.sh # espera PostgreSQL, migra, collectstatic y arranca Gunicorn
│   ├── container-healthcheck.py # healthcheck HTTP compatible con HTTPS de producción
│   ├── podman-up.ps1           # arranque local en Windows con Podman
│   └── podman-down.ps1         # detención local en Windows con Podman
├── Containerfile               # imagen de la app (Python 3.12 + Gunicorn)
├── compose.yaml                # desarrollo local: PostgreSQL 16 + web (settings.dev)
├── compose.prod.yaml           # producción: PostgreSQL 16 + web (settings.prod)
├── .containerignore            # excluye secretos y datos locales del contexto de build
├── .env.container.example      # variables del entorno local con contenedores
├── deploy/
│   ├── .env.production.example # variables de producción para Podman
│   └── nginx.conf.example      # ejemplo de proxy inverso con TLS
├── manage.py
├── requirements.txt
└── .env.example
```

La lógica de normalización y cálculo de PR vive en `apps/performance/services.py`, no en las vistas. `PersonalRecord` es una proyección del historial y se recalcula con señales al crear, editar o borrar resultados.

---

## Puesta en marcha local

### 1. Requisitos

- Python 3.12 o superior.
- Git (opcional, para clonar el repositorio).
- No necesitas PostgreSQL para desarrollo: sin `DATABASE_URL`, se usa `db.sqlite3`.

### 2. Instalar dependencias

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configurar el entorno

Copia `.env.example` como `.env`:

```powershell
Copy-Item .env.example .env
```

En Linux/macOS:

```bash
cp .env.example .env
```

Para desarrollo puedes dejar los valores por defecto. `SECRET_KEY` de desarrollo es insegura a propósito; **cámbiala en producción**.

### 4. Crear la base de datos y cargar datos

```bash
python manage.py migrate
python manage.py seed_demo
```

`seed_demo` crea el atleta demo `demo@prtracker.local` con perfil público `danirojas`, movimientos personalizados, sesiones y resultados públicos y privados. Para reconstruir su historial:

```bash
python manage.py seed_demo --reset
```

### 5. Arrancar el servidor

```bash
python manage.py runserver 127.0.0.1:8000
```

Abre <http://127.0.0.1:8000/>.

### 6. Entrar en desarrollo

En la pantalla de acceso pulsa **“Entrar como usuario demo”**. Este botón solo aparece si `DEBUG=True` y `ENABLE_DEV_LOGIN=True`.

Perfil público de ejemplo: <http://127.0.0.1:8000/u/danirojas/>.

> El acceso demo se desactiva siempre en producción (`config/settings/prod.py` fuerza `ENABLE_DEV_LOGIN=False`).

---

## Contenedores con Podman (PostgreSQL local)

Esta es la vía recomendada si quieres el entorno completo con **PostgreSQL 16** sin instalarlo en tu equipo. La pila local consta de dos contenedores:

- `db`: PostgreSQL 16 con volumen persistente `prt_pgdata`. Su puerto no se publica en el host.
- `web`: Django + Gunicorn construido desde `Containerfile`, expuesto solo en `127.0.0.1:8000`.

> **Importante:** este `compose.yaml` usa `DJANGO_SETTINGS_MODULE=config.settings.dev` (HTTP local, login demo y Google OAuth opcional). Para producción usa `config.settings.prod` detrás de un proxy con TLS tal como se describe en la sección **Producción**.

### 1. Requisitos

- Podman instalado y funcionando (en Windows puede usar el proveedor WSL).
- `podman-compose` disponible en el `PATH` para que `podman compose` funcione:

  ```powershell
  python -m pip install --upgrade podman-compose
  ```

- Una máquina de Podman inicializada y arrancada (en Windows, una sola vez):

  ```powershell
  podman machine init --cpus 2 --memory 4096 --disk-size 30
  podman machine start
  podman machine inspect --format '{{.State}}'
  ```

### 2. Configurar `.env.container`

Copia la plantilla y completa los valores:

```powershell
Copy-Item .env.container.example .env.container
```

En Linux/macOS:

```bash
cp .env.container.example .env.container
```

Genera secretos aleatorios para `POSTGRES_PASSWORD` y `DJANGO_SECRET_KEY`:

```powershell
python -c "import secrets; print(secrets.token_hex(24))"
python -c "import secrets; print(secrets.token_hex(32))"
```

Si quieres probar Google OAuth en local, añade `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` y registra `http://localhost:8000/accounts/google/login/callback/` y `http://127.0.0.1:8000/accounts/google/login/callback/` en Google Cloud Console.

`.env.container` está en `.gitignore`: **no lo subas al repositorio**. Tras cambiar `.env.container` hay que recrear los contenedores.

### 3. Levantar la pila

```powershell
podman compose --env-file .env.container up -d --build
```

Al arrancar, `web` espera a que PostgreSQL responda, aplica migraciones, ejecuta `collectstatic` y arranca Gunicorn. Para cargar o reconstruir los datos demo:

```powershell
podman compose --env-file .env.container exec web python manage.py seed_demo --reset
```

En Windows también puedes usar los helpers de PowerShell, que arrancan la máquina si hace falta y esperan a `/health`:

```powershell
.\scripts\podman-up.ps1
.\scripts\podman-up.ps1 -Seed    # además reconstruye los datos demo
```

### 4. Comprobar y operar

```powershell
podman compose --env-file .env.container ps
podman compose --env-file .env.container logs -f web
podman compose --env-file .env.container exec web python manage.py check
podman compose --env-file .env.container exec web python manage.py test
```

- Aplicación: <http://127.0.0.1:8000/>
- Salud: <http://127.0.0.1:8000/health> → `{"status": "ok", "database": "ok"}`
- Login demo: <http://127.0.0.1:8000/accounts/login/> → **Entrar como usuario demo**
- Perfil público demo: <http://127.0.0.1:8000/u/danirojas/>

### 5. Detener y conservar datos

```powershell
podman compose --env-file .env.container down
# o en Windows:
.\scripts\podman-down.ps1
```

Los datos de PostgreSQL viven en el volumen `prt_pgdata` y se conservan al detener los contenedores. Solo se eliminan si usas `down -v` o `.\scripts\podman-down.ps1 -RemoveVolume`.

Para cambiar el código o el `Containerfile`:

```powershell
podman compose --env-file .env.container up -d --build
```

El `compose.yaml` fija `SEED_DEMO=0` por defecto; puedes poner `SEED_DEMO=1` en `.env.container` si quieres que cada arranque reconstruya los datos demo. No uses este compose local tal cual como despliegue de producción.

---

## Configurar Google OAuth

1. Entra en [Google Cloud Console](https://console.cloud.google.com/) y crea un proyecto.
2. Configura la pantalla de consentimiento OAuth (tipo *External*). Mientras la app esté en modo prueba, añade tu cuenta como *test user*.
3. Crea credenciales → **ID de cliente de OAuth** → **Aplicación web**.
4. Registra estas URI de redirección autorizadas:

   - Desarrollo: `http://localhost:8000/accounts/google/login/callback/`
   - Desarrollo alternativo: `http://127.0.0.1:8000/accounts/google/login/callback/`
   - Producción: `https://TU-DOMINIO/accounts/google/login/callback/`

5. Copia el cliente y el secreto en `.env`:

```env
GOOGLE_CLIENT_ID=tu-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=tu-secreto
```

6. Reinicia el servidor. La pantalla de login mostrará **Continuar con Google** en lugar de las instrucciones de configuración.

Al primer acceso con Google se crea el usuario y su perfil automáticamente. El correo nunca se usa como identidad pública.

---

## Reglas de negocio

### Normalización

- Los pesos se guardan siempre en **kilogramos** (`normalized_value`); se conserva la unidad introducida para mostrarla.
- El tiempo se normaliza a segundos, la distancia a metros y las calorías a calorías.
- `1 lb = 0.45359237 kg`.
- La unidad preferida del perfil (`kg` o `lb`) solo afecta a la visualización.

### Cálculo de PR

- Un PR existe por combinación **(usuario, movimiento, modalidad)**.
- Las modalidades son comparables entre sí:
  - `load:1rm`, `load:3rm`, `load:5rm`, …
  - `reps:unbroken` y `reps:standard`
  - `time`, `distance`, `rounds`, `calories`
- En peso, repeticiones, distancia, rondas y calorías gana el **mayor** valor.
- En tiempo gana el **menor** valor.
- En empate gana el resultado **más antiguo**.
- Si se edita o elimina el resultado que sostenía un PR, el siguiente mejor resultado ocupa su lugar. Un resultado solo puede respaldar un PR vigente.

### Privacidad y perfiles públicos

- Perfil privado: solo el propietario puede verlo. Un visitante recibe una página 404 amable.
- Perfil público: muestra únicamente los PR cuyo resultado de respaldo sea público.
- Si el mejor resultado de una modalidad es privado, no se muestra un resultado público inferior como si fuera el PR. Así no se revela información indirecta del historial privado.
- El filtrado se aplica en el queryset del backend, tanto en la web como en la API.

---

## API REST v1

Base: `/api/v1/`

| Método | Endpoint | Función |
| --- | --- | --- |
| GET / PATCH | `/api/v1/me/` | Usuario actual y edición de perfil |
| GET / POST | `/api/v1/movements/` | Catálogo y creación de movimientos |
| GET / PATCH / DELETE | `/api/v1/movements/{id}/` | Detalle, edición y borrado (solo propietario) |
| GET / POST | `/api/v1/sessions/` | Sesiones del usuario |
| GET / PATCH / DELETE | `/api/v1/sessions/{id}/` | Detalle y edición (solo propietario) |
| GET / POST | `/api/v1/performance/` | Historial y registro de resultados |
| GET / PATCH / DELETE | `/api/v1/performance/{id}/` | Detalle, edición y borrado (solo propietario) |
| GET | `/api/v1/personal-records/` | PR vigentes del usuario |
| GET | `/api/v1/profiles/{username}/` | Perfil público |
| GET | `/api/v1/profiles/{username}/records/` | PR públicos del perfil |

### Autenticación

La API usa **sesión de Django** (la misma del navegador) y **Basic Auth** para pruebas y herramientas. Al iniciar sesión en la web, el navegador puede consumir la API con la cookie de sesión y el token CSRF.

Para probar con `curl` crea un superusuario o usuario local con contraseña:

```bash
python manage.py createsuperuser
```

```bash
curl -u correo@ejemplo.com:tu-clave \
  http://127.0.0.1:8000/api/v1/personal-records/
```

> En producción el acceso normal es Google OAuth, por lo que los usuarios no tienen contraseña local. La autenticación por token para clientes móviles queda como evolución futura.

### Filtros útiles

`performance/` y `personal-records/` aceptan:

- `movement` (id o slug), `category` (id o slug)
- `visibility=PUBLIC|PRIVATE`
- `search=texto` (nombre del movimiento u observaciones; solo en `performance/`)
- `date_from=AAAA-MM-DD`, `date_to=AAAA-MM-DD`
- `ordering` (`-performed_at`, `normalized_value`, `-achieved_at`, `movement__name`, etc.)
- `page` para paginación (20 elementos por página)

Ejemplo de registro de un resultado:

```bash
curl -u correo@ejemplo.com:tu-clave \
  -H "Content-Type: application/json" \
  -d '{
    "movement": 1,
    "result_value": "225",
    "unit": "lb",
    "repetitions": 1,
    "visibility": "PUBLIC",
    "notes": "PR del día"
  }' \
  http://127.0.0.1:8000/api/v1/performance/
```

La respuesta incluye `normalized_value`, `metric_key`, `display_value` y `is_current_pr`.

---

## Pruebas y verificación

```bash
python manage.py check
python manage.py test
python manage.py collectstatic --noinput
```

La suite actual contiene **89 pruebas** que cubren:

- Normalización de unidades y validaciones.
- Cálculo y recálculo de PR, empates y cambios de modalidad.
- Privacidad de perfil y resultados, y ausencia de fugas en la API.
- Permisos de propietario e intentos de IDOR.
- Flujos web de registro, edición, historial, estadísticas y sesiones.
- Archivado de movimientos y movimientos personalizados/compartidos.
- Acceso demo y su desactivación fuera de desarrollo.
- Endpoint de salud `/health` (comprueba también la conexión a la base de datos).

---

## Producción en AlmaLinux con Podman

La configuración de producción (`config/settings/prod.py`) exige PostgreSQL, HTTPS y credenciales de Google; si falta alguno de esos valores, Django no arranca. El despliegue recomendado en AlmaLinux usa `compose.prod.yaml`: PostgreSQL 16 y Gunicorn en contenedores Podman, con un proxy inverso en el host que termina TLS.

### Arquitectura

- `db`: PostgreSQL 16 en un contenedor, sin puertos publicados; datos en el volumen `prt_prod_pgdata`.
- `web`: imagen construida desde `Containerfile`, Gunicorn con `config.settings.prod`, publicada solo en `127.0.0.1:${PRT_BIND_PORT:-8001}`.
- Proxy inverso del host (Nginx, Caddy o Traefik, preferiblemente el que ya usas para otros proyectos): recibe HTTPS en 80/443 y pasa `Host` y `X-Forwarded-Proto: https` a `127.0.0.1:8001`.
- Estáticos: WhiteNoise dentro del contenedor (`collectstatic` se ejecuta al arrancar). No hace falta montar `staticfiles` en el host.
- SELinux: al usar volúmenes gestionados por Podman y no bind mounts, no es necesario desactivar SELinux.

### 1. Requisitos en el servidor

- AlmaLinux con Podman (y `podman-compose` para `podman compose`; si no lo tienes: `python3 -m pip install --user podman-compose` o el paquete de tu distribución).
- Git.
- Proxy inverso con TLS para el dominio elegido.
- DNS del dominio/subdominio apuntando al servidor.

> Usa el mismo modo de Podman (rootless o rootful) y el mismo usuario/servicio que ya empleas para tus otros proyectos. Con Podman rootless, el usuario que ejecuta los contenedores debe tener `loginctl enable-linger` si quieres que arranquen sin sesión abierta.

### 2. Clonar el repositorio

```bash
sudo mkdir -p /srv/prtracker
sudo chown "$USER":"$USER" /srv/prtracker
git clone https://github.com/ricard5006/prtracker.git /srv/prtracker
cd /srv/prtracker
```

Ajusta propietario y ruta según tu convención (por ejemplo `/opt/prtracker` o tu usuario de despliegue).

### 3. Configurar `.env.production`

```bash
cp deploy/.env.production.example .env.production
chmod 600 .env.production
```

Genera secretos:

```bash
python3 -c "import secrets; print(secrets.token_hex(24))"  # POSTGRES_PASSWORD
python3 -c "import secrets; print(secrets.token_hex(32))"  # DJANGO_SECRET_KEY
```

Edita `.env.production` y completa:

- `POSTGRES_PASSWORD` y `DJANGO_SECRET_KEY` con los valores generados.
- `DJANGO_ALLOWED_HOSTS=prtracker.tudominio.com` (solo el dominio, sin `https://`).
- `CSRF_TRUSTED_ORIGINS=https://prtracker.tudominio.com`.
- `DEFAULT_FROM_EMAIL`.
- `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`.
- `PRT_BIND_PORT=8001` salvo que ese puerto esté ocupado en el host; en ese caso usa otro y ajusta el proxy.

En Google Cloud Console, en el cliente OAuth de tipo *Aplicación web*, añade la URI de redirección autorizada:

```
https://prtracker.tudominio.com/accounts/google/login/callback/
```

Si la pantalla de consentimiento sigue en modo *Testing*, añade como usuarios de prueba las cuentas de Google que vayan a entrar (o publica la app cuando esté lista).

> `.env.production` está en `.gitignore`. Nunca lo subas al repositorio. El repositorio de GitHub es público.

### 4. Construir y levantar los contenedores

```bash
cd /srv/prtracker
podman compose -f compose.prod.yaml --env-file .env.production up -d --build
```

Al arrancar, el contenedor `web` espera a PostgreSQL, ejecuta `migrate` y `collectstatic`, y levanta Gunicorn. No se cargan los datos demo ni el login de desarrollo.

Comprobar estado y salud:

```bash
podman compose -f compose.prod.yaml --env-file .env.production ps
podman compose -f compose.prod.yaml --env-file .env.production logs --tail 50 web
curl -fsS -H "Host: prtracker.tudominio.com" -H "X-Forwarded-Proto: https" http://127.0.0.1:8001/health
# {"status": "ok", "database": "ok"}
```

### 5. Publicar con HTTPS en el proxy inverso

Configura tu proxy para enviar el dominio al puerto local del contenedor. En `deploy/nginx.conf.example` tienes un ejemplo de bloque Nginx con:

- `server_name prtracker.tudominio.com;`
- `proxy_pass http://127.0.0.1:8001;`
- cabeceras `Host`, `X-Real-IP`, `X-Forwarded-For` y `X-Forwarded-Proto`.
- TLS con tu esquema habitual (Certbot, certificados gestionados por el proxy, etc.).

Después recarga el proxy (`sudo nginx -t && sudo systemctl reload nginx` o el comando equivalente). Comprueba:

```bash
curl -I http://prtracker.tudominio.com        # 301 hacia https://
curl -fsS https://prtracker.tudominio.com/health
```

No publiques el puerto 8000 del contenedor ni el 5432 de PostgreSQL. La única entrada debe ser el proxy con HTTPS.

### 6. Primer acceso y administrador

1. Entra en `https://prtracker.tudominio.com/accounts/login/` y pulsa **Continuar con Google** con tu cuenta real.
2. Para dar acceso al panel `/admin/` a esa cuenta:

```bash
cd /srv/prtracker
podman compose -f compose.prod.yaml --env-file .env.production exec web \
  python manage.py shell -c "from django.contrib.auth import get_user_model; u=get_user_model().objects.get(email='tu-correo@gmail.com'); u.is_staff=True; u.is_superuser=True; u.save(update_fields=['is_staff','is_superuser']); print('superusuario listo:', u.email)"
```

Si prefieres un superusuario con contraseña solo para `/admin/`: `... exec web python manage.py createsuperuser`.

### 7. Autoarranque tras reinicio

`compose.prod.yaml` usa `restart: unless-stopped`, pero si reinicias la máquina debes asegurarte de que Podman arranque la pila. Integra el compose en tu esquema de systemd/Quadlet habitual. Opción con systemd para una unidad de sistema rootful:

```ini
# /etc/systemd/system/prtracker.service
[Unit]
Description=PR Tracker (Podman Compose)
Requires=network-online.target
After=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/srv/prtracker
ExecStart=/usr/bin/podman compose -f compose.prod.yaml --env-file .env.production up -d
ExecStop=/usr/bin/podman compose -f compose.prod.yaml --env-file .env.production down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now prtracker
```

Si usas Podman rootless o Quadlet, adapta el ejemplo a tu configuración (unidad de usuario, `podman-compose` en el `PATH`, etc.). Verifica el autoarranque con un reinicio o `systemctl status prtracker`.

### 8. Actualizaciones

```bash
cd /srv/prtracker
git pull --ff-only
podman compose -f compose.prod.yaml --env-file .env.production up -d --build
podman compose -f compose.prod.yaml --env-file .env.production ps
```

El entrypoint aplica migraciones y recollecta estáticos en cada arranque del contenedor `web`. Si una actualización trae migraciones incompatibles, haz copia de seguridad antes y prueba el despliegue en local.

### 9. Copias de seguridad de PostgreSQL

```bash
cd /srv/prtracker
mkdir -p backups
podman compose -f compose.prod.yaml --env-file .env.production exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "backups/prtracker-$(date +%F-%H%M).dump"
```

Restauración (detén antes el contenedor `web` o programa una ventana de mantenimiento):

```bash
podman compose -f compose.prod.yaml --env-file .env.production exec -T db \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
  < backups/prtracker-AAAA-MM-DD-HHMM.dump
```

Programa las copias con cron/systemd timer y guárdalas fuera del servidor. El volumen `prt_prod_pgdata` conserva los datos al recrear los contenedores, pero no sustituye una copia de seguridad.

### Checklist de producción

- [ ] `DJANGO_SECRET_KEY` larga y única.
- [ ] `POSTGRES_PASSWORD` aleatoria en hexadecimal y `.env.production` con permisos `600`.
- [ ] `DJANGO_ALLOWED_HOSTS` con el dominio real.
- [ ] `CSRF_TRUSTED_ORIGINS=https://tu-dominio`.
- [ ] `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` configurados.
- [ ] URI de redirección de Google registrada con HTTPS.
- [ ] `config.settings.prod` activo (el login demo no existe).
- [ ] HTTPS activo y renovación automática de certificados.
- [ ] `curl https://tu-dominio/health` responde `{"status": "ok", "database": "ok"}`.
- [ ] Panel `/admin/` con tu usuario promovido.
- [ ] Autoarranque tras reinicio comprobado.
- [ ] Copias de seguridad programadas y restauración probada.

## Decisiones y límites de la V1

- **SQLite solo para desarrollo.** `config/settings/prod.py` rechaza arrancar sin `DATABASE_URL`.
- **Google es el único método de acceso en producción.** No se habilitan contraseñas locales para atletas.
- **Sin subida de archivos**: la foto de perfil es una URL. No se usa `/media/` todavía.
- **Sin Redis, Celery ni microservicios**: Django, PostgreSQL, Gunicorn y Nginx cubren la V1.
- **La API usa sesión/Basic Auth.** Un sistema de tokens para una futura app Android es una evolución natural.
- **Los PR son una proyección**: la fuente de verdad siempre es `performance_entries`.
- **Los récords no se inventan**: si el resultado que respalda un PR se vuelve privado o se elimina, el PR deja de mostrarse públicamente aunque existan marcas públicas inferiores.

---

## Comandos útiles

```bash
# Servidor de desarrollo
python manage.py runserver 127.0.0.1:8000

# Nueva migración tras cambiar modelos
python manage.py makemigrations
python manage.py migrate

# Consola interactiva
python manage.py shell

# Datos demo
python manage.py seed_demo
python manage.py seed_demo --reset
```
