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
│   ├── podman-up.ps1          # arranque local en Windows con Podman
│   └── podman-down.ps1        # detención local en Windows con Podman
├── Containerfile              # imagen de la app (Python 3.12 + Gunicorn)
├── compose.yaml               # servicios db (PostgreSQL 16) + web
├── .containerignore           # excluye secretos y datos locales del contexto de build
├── .env.container.example     # variables del entorno local con contenedores
├── deploy/                    # ejemplos de Gunicorn, Nginx y entorno de producción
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

## Producción

La configuración de producción exige PostgreSQL, HTTPS y credenciales de Google; si falta algo, Django no arranca. Los ejemplos de `deploy/` son una base para Ubuntu/Debian.

### 1. Preparar el servidor

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip postgresql nginx certbot python3-certbot-nginx
sudo useradd --system --create-home --home-dir /srv/prtracker --shell /bin/bash prtracker
sudo mkdir -p /srv/prtracker
sudo chown -R prtracker:prtracker /srv/prtracker
```

Copia el proyecto a `/srv/prtracker` y crea el entorno virtual:

```bash
sudo -u prtracker python3 -m venv /srv/prtracker/.venv
sudo -u prtracker /srv/prtracker/.venv/bin/pip install --upgrade pip
sudo -u prtracker /srv/prtracker/.venv/bin/pip install -r /srv/prtracker/requirements.txt
```

### 2. Crear PostgreSQL

```bash
sudo -u postgres psql
```

```sql
CREATE DATABASE prtracker;
CREATE USER prtracker WITH ENCRYPTED PASSWORD 'una-clave-larga';
ALTER ROLE prtracker SET client_encoding TO 'utf8';
ALTER ROLE prtracker SET default_transaction_isolation TO 'read committed';
ALTER ROLE prtracker SET timezone TO 'UTC';
GRANT ALL PRIVILEGES ON DATABASE prtracker TO prtracker;
\q
```

En PostgreSQL 15+ concede también permisos sobre el esquema público:

```sql
\c prtracker
GRANT ALL ON SCHEMA public TO prtracker;
```

### 3. Configurar variables de producción

Copia `deploy/.env.production.example` a `/srv/prtracker/.env`, ajusta dominio, clave, base de datos y credenciales de Google, y protégelo:

```bash
sudo chown prtracker:prtracker /srv/prtracker/.env
sudo chmod 600 /srv/prtracker/.env
```

Genera una clave segura:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

### 4. Migrar, recolectar estáticos y crear administrador

```bash
cd /srv/prtracker
sudo -u prtracker env DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py migrate
sudo -u prtracker env DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py collectstatic --noinput
sudo -u prtracker env DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py createsuperuser
```

La migración `movements.0002_seed_catalog` crea *Deadlift* y *Back Squat*.

### 5. Gunicorn con systemd

```bash
sudo cp deploy/prtracker.service.example /etc/systemd/system/prtracker.service
sudo systemctl daemon-reload
sudo systemctl enable --now prtracker
sudo systemctl status prtracker
```

El servicio escucha en `127.0.0.1:8001` y carga `/srv/prtracker/.env`.

### 6. Nginx y HTTPS

```bash
sudo cp deploy/nginx.conf.example /etc/nginx/sites-available/prtracker
sudo ln -s /etc/nginx/sites-available/prtracker /etc/nginx/sites-enabled/prtracker
sudo nginx -t
sudo systemctl reload nginx
sudo certbot --nginx -d prtracker.example.com
```

Sustituye `prtracker.example.com` por tu dominio y revisa las rutas de certificados del ejemplo. Añade la URI de producción en Google Cloud:

```
https://prtracker.example.com/accounts/google/login/callback/
```

### 7. Checklist de producción

- [ ] `DJANGO_SECRET_KEY` larga y única.
- [ ] `DJANGO_ALLOWED_HOSTS` con el dominio real.
- [ ] `CSRF_TRUSTED_ORIGINS=https://tu-dominio`.
- [ ] `DATABASE_URL` de PostgreSQL (nunca SQLite).
- [ ] `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` configurados.
- [ ] Redirección de Google registrada con HTTPS.
- [ ] `DEBUG=False` y servicio demo ausente.
- [ ] `migrate` y `collectstatic` ejecutados tras cada despliegue.
- [ ] HTTPS activo y renovación automática de Certbot.
- [ ] `curl https://tu-dominio/health` responde `{"status": "ok", "database": "ok"}`.
- [ ] Copias de seguridad de PostgreSQL programadas y probadas.

Ejemplo de copia de seguridad:

```bash
pg_dump -U prtracker -h 127.0.0.1 -Fc prtracker > /var/backups/prtracker-$(date +%F).dump
```

---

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
