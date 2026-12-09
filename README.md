# BasketLab

Plataforma de análisis de baloncesto para el staff técnico, en fase de prueba de concepto. Cuatro productos sobre los mismos datos:

- **Analytics** (`frontend/`): estadísticas de equipos y jugadores, informes, gráficos de tiro, quintetos, rotaciones, y la **Previa del partido** y la **Simulación de la liga** (probabilidades condicionales calculadas en el navegador). Ligas españolas de la FEB y de la FBCYL, y competiciones de otras fuentes: ACB, FIBA, NCAA y Euroliga.
- **Talent** (misma base de código, `market.html`): scouting de fichajes. Búsqueda, perfil, comparación, equivalencias entre competiciones, índice de formación y encaje con «Mi equipo».
- **Live** (`apps/live-android`): app de Android con el motor de partido en vivo (`src/live_core`, que se ejecuta en la tablet con Pyodide): alertas y propuestas para el staff durante el partido.
- **Datos**: los carga el refresco programado del archivo y los publican los flujos de GitHub Actions. No hay servidor de API: la web lee ficheros publicados.

La documentación técnica está en [docs/](docs/ARCHITECTURE.md) (empieza por el índice de [CLAUDE.md](CLAUDE.md)): arquitectura, formatos de datos, motor en vivo, operaciones, tests y decisiones tomadas.

## Requisitos
Python 3.11, Node 24 y acceso a una base MongoDB (solo para generar datos; para desarrollar la web basta con los ficheros publicados).

## Arrancar
```bash
pip install -r requirements.txt
cd frontend && npm ci
npm run dev                  # Analytics en :5173 (Talent, en /market.html)
```
Conexión a MongoDB: variable `MONGODB_CONNECTION_STRING` o `src/database/db_credentials.txt` (no versionado). Ejemplo de variables en `.env.example`. La web lee los datos de las ramas publicadas del repositorio (`VITE_DATA_BASE`, `VITE_DATA_EXT_BASE` y `VITE_MEDIA_BASE` para apuntar a otro sitio).

La app Live:
```bash
cd apps/live-android && npm ci
npm run dev                  # la app en el navegador
npm run test:run             # tests, con el motor real en Pyodide
```
El bundle de Google Play (la única vía de distribución de la app) se compila en GitHub Actions (`live-android.yml`); en local no hace falta Android Studio.

## Tests
```bash
pytest -q --no-cov tests/test_x.py     # backend: solo lo afectado (la suite entera la corre el CI)
cd frontend && npm run lint && npm run type-check && npm run test:run
cd frontend && npm run e2e             # la web en un navegador real (Playwright)
cd frontend && npm run e2e:talent      # Talent
```
Antes de abrir un PR: `python scripts/pre_pr.py`. Todo cambio de código empieza por un test que falla ([docs/TESTING.md](docs/TESTING.md)).

## Datos y despliegue
- **Frontend**: Vercel, dos proyectos (Analytics y Talent), desde `main`.
- **Datos**, publicados por GitHub Actions en ramas que Vercel no despliega:
  - `web-data`: FEB y FBCYL (filas, informes, calendarios, ratings).
  - `web-data-ext`: ACB, FIBA, NCAA y Euroliga.
  - `talent-data`: Talent.
  - `web-media`: escudos y fotos compartidos por Analytics y Talent, cifrados.
  - `live-packages`: paquetes de partido de la app Live.
- **Archivo** (repositorios privados `basketlab-archive` y `basketlab-archive-ext`): los partidos scrapeados de cada fuente; lo refrescan los flujos programados.
- **Catálogo de competiciones**: `config/competitions.json`, el único sitio donde se activan o pausan competiciones.
- **Live**: una release automática cada viernes por la mañana (`live-android-release.yml`); el `.aab` se sube a mano a Google Play.

Cómo se opera cada pieza (refrescos, publicaciones, claves, comprobaciones tras un cambio): [docs/OPERATIONS.md](docs/OPERATIONS.md).
