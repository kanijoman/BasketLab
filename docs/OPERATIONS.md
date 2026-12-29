# Operaciones: despliegue y clave de administración
Léelo cuando toques Vercel, variables de entorno, o vayas a compilar/publicar/instalar la app Android. Arquitectura general: [ARCHITECTURE.md](ARCHITECTURE.md).

## Mapa del documento
- Sin servidor de API, Variables de entorno -> ¿hay servidor?, ¿qué variables hacen falta?
- Despliegue de la web (Vercel) y CI -> ¿qué se despliega solo y qué hace ci.yml?
- Grabar partidos en directo -> ¿cómo grabo un partido de FEB o FBCYL (feb-record.yml, fbcyl-record.yml)?
- Catálogo de competiciones -> ¿cómo doy de alta, pauso o amplío una competición en config/competitions.json?
- Fuentes externas -> ¿cómo funcionan ACB, FIBA, NCAA y Euroliga (catálogos, run_external_refresh.py, enlaces, workflows)?
- Histórico y formación de FEB -> ¿cómo se cargan las tandas (run_catalogue_activate.py) y qué horizonte de datos hay?
- Rellenar DERIVED, HISTORICAL/ELASTICITIES, Evaluar las reglas de alerta -> ¿cómo relleno DERIVED o evalúo reglas (rule-evaluation.yml)?
- CodeRabbit -> ¿cuándo y cómo se lanza la revisión automática de un PR?
- Refrescar el archivo, Coste del refresco, Purgar -> ¿cómo corre archive-refresh.yml, qué cuesta, cómo se borra una competición (archive-purge.yml)?
- Publicar los datos de la web, Publicar Talent, Archivo privado -> ¿cómo publican web-data.yml, talent-data.yml y talent-rosters.yml, y cómo se pone en marcha el archivo?
- Publicar los paquetes live, Protocolo de despliegue -> ¿cómo se publican y se cifran los paquetes (alcances, clave abierta) y en qué orden se despliega?
- Dependencias y seguridad, Memoria -> ¿Dependabot, npm audit, límites de RAM?
- App Android, Google Play, Clave de firma propia, Futuro -> ¿cómo publico y firmo el AAB (única vía de distribución) y qué hacer si se pierde la clave?

## Sin servidor de API (retirada en #1199)
- **No hay servidor**: la API (`src/api`, `run_api.py`) se eliminó el 27/11/2026 (épica #1199; mediciones en [la evaluación](evaluaciones/2026-11-27_eliminar-la-api.md)). La web publicada lee los ficheros de `web-data` y los jobs de GitHub Actions publican datos y paquetes; no hay variables de servidor, claves de administración ni códigos 401/503/CORS que diagnosticar.
- **Escrituras**: ninguna desde la web (#724): los datos los carga el refresco programado del archivo (`archive-refresh.yml`) y se retiran con la purga (`archive-purge.yml`). `ADMIN_API_KEY` y su guía (activar, rotar, tabla de 401/503) quedaron en [la historia de operaciones](evaluaciones/2026-11-27_historia-operations.md); si algún día vuelve una escritura, el modelo de acceso se decide antes (#591, #153).
- **Atlas pausado** por inactividad: hay que reanudarlo en Atlas; los jobs lo dicen como `unreachable` (clasificación en `src/database/db_health.py`, con pista accionable) y el refresco falla con ese motivo.

## Variables de entorno (resumen)
Jobs y scripts: `MONGODB_CONNECTION_STRING` (o `src/database/db_credentials.txt`), `ENVIRONMENT`. Frontend (Vercel): `VITE_DATA_BASE` (anfitrión de los ficheros publicados). Plantilla: `.env.example`.

## Despliegue de la web (Vercel) y CI (ci.yml)
La web se despliega sola en Vercel (integración nativa de GitHub, con una vista previa por PR).

### Variables de las cuentas de Talent (épica #1360; las acciones externas completas, en #989)
- En el proyecto **`basketlab-talent`** de Vercel (la función `frontend/api/talent.ts` existe también en Analytics y allí responde 404 al no tener estas variables): `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (cliente OAuth de Google con la URI de redirección `https://<host>/api/talent/callback`), `SESSION_SECRET` (≥ 32 caracteres aleatorios; rotarlo cierra todas las sesiones), `DATABASE_URL` (Neon, UE) y `TALENT_ADMIN_EMAILS` (emails separados por comas de los administradores del proyecto; solo valen con un email del que Google es autoritativo: `gmail.com` o el dominio de Workspace). Opcionales: `TALENT_PUBLIC_ORIGIN` (origen público si el de la petición no es el registrado) y `TALENT_MASTER_KEY` (la clave de lectura de cada club, [abajo](#talent_master_key-quién-puede-leer-los-datos-1375); sin ella `/api/talent/key` responde 404 y lo demás funciona igual). Sin alguna de las cuatro primeras la autenticación queda inerte.
- Las vistas previas de PR necesitan su propia URI de redirección y una base separada (no compartir la de producción).
- **Comprobar que el inicio de sesión funciona** (tras cambiar la función o una variable, que cuenta desde el siguiente despliegue: *Deployments* → *Redeploy*): `curl -s -o /dev/null -w '%{http_code} %{content_type}\n' https://basketlab-talent.vercel.app/api/talent/session`

  | Respuesta | Qué significa |
  |---|---|
  | `401 application/json` | Todo en su sitio: pide una sesión. Con `/key` en lugar de `/session`, un 404 dice que falta `TALENT_MASTER_KEY` |
  | `404 text/plain` | Falta alguna de las cuatro primeras variables, o `SESSION_SECRET` tiene menos de 32 caracteres |
  | `500` | La base no responde o la función no arranca; el motivo está en *Logs* del proyecto en Vercel (tabla siguiente) |
  | `200 text/html` | La ruta no llega a la función: `frontend/vercel.json` (#1397) |

  | En *Logs* | Qué corregir en `DATABASE_URL` |
  |---|---|
  | `Invalid URL` | No es una cadena de conexión: sobra algo (comillas, `psql` delante) o falta un trozo |
  | `password authentication failed` | La contraseña no es la de ese rol: vuelve a copiar la cadena entera |
  | `permission denied for schema public`, `must be owner of table` | Es el rol de solo lectura: la función crea y migra las tablas, y necesita el propietario |

  Si Google contesta `redirect_uri_mismatch`, la dirección que muestra es la que hay que registrar en su cliente (o fijar con `TALENT_PUBLIC_ORIGIN`).

#### Crear el cliente OAuth de Google
1. Abre [Google Auth Platform](https://console.cloud.google.com/auth/clients) con el proyecto de BasketLab elegido arriba. En un proyecto nuevo hay que registrar antes la aplicación (*Comenzar*: nombre, público **Externo** y correo de contacto); hasta entonces el menú no enseña *Clientes*.
2. *Clientes* → *Crear cliente*:
   - Tipo: **Aplicación web**, sin orígenes de JavaScript.
   - **URIs de redirección autorizadas**: la ruta es siempre `<origen>/api/talent/callback` (`routes.ts`), una por origen que uses:
     - Producción: `https://basketlab-talent.vercel.app/api/talent/callback`
     - Cada vista previa que se pruebe: `https://<host-de-la-vista-previa>/api/talent/callback`.
   - Guarda el ID de cliente y el secreto, que solo se enseña al crearlo.
3. En el proyecto `basketlab-talent` de Vercel: variables `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`.
- **No hace falta publicar la aplicación ni pasar la verificación de Google**: solo se pide `openid email` (`server/auth/login.ts`), y con eso [cualquier cuenta puede entrar](https://support.google.com/cloud/answer/15549945) aunque esté en modo de prueba, sin aviso y sin apuntarla como usuario de prueba. Pedir algún permiso más lo cambiaría.
- **El proyecto no tiene facturación, a propósito** ([Mis proyectos](https://console.cloud.google.com/billing/projects) → *Acciones* → *Inhabilitar facturación*): el inicio de sesión no la necesita (el 24/12/2026, ya sin ella, Google seguía aceptando el cliente), y con la de la prueba gratuita Google habría detenido el proyecto al acabarse.
- Google [borra el cliente que lleve seis meses sin usarse](https://support.google.com/cloud/answer/15549257); avisa por correo 30 días antes.

#### Neon: base de datos en la UE (plan gratuito)
1. Ve a [Neon Console](https://console.neon.tech).
2. Crea un proyecto en una **región de la UE** (el de producción está en Europa Central, Fráncfort) y comprueba que el plan gratuito cubre el volumen previsto (< 50 MB, < 100 usuarios, #895): es lo que queda por confirmar de la decisión de producto.
3. En *Connect*, elige el rol propietario (`neondb_owner`) con *Connection pooling* y copia la cadena entera (`postgresql://…?sslmode=require&channel_binding=require`).
4. En Vercel, proyecto `basketlab-talent`: variable `DATABASE_URL` con esa cadena, sin comillas (sin ella, la autenticación queda inerte). No es la de `DATABASE_URL_READONLY`, el secreto de GitHub, que solo puede leer.
5. No hay migración manual: cada instancia de la función ejecuta `store.migrate()` al arrancar, con el esquema idempotente de `frontend/src/server/store/schema.ts` (`productionDeps`).
- **La función corre en la misma región** (#1379): `"regions": ["fra1"]` en `frontend/vercel.json`, que manda sobre el panel de Vercel. Sin esa línea correría en Washington. Los datos del staff solo se leen fuera de ahí en la copia en frío diaria, que corre en máquinas de GitHub ([abajo](#datos-del-staff-decisiones-de-enlaces-y-copia-en-frío-1369-1367)). Si la base cambia de región, cambia también esa línea. La cabecera `X-Vercel-Id` de `/api/talent/session` nombra la región en la que se ha ejecutado.
- Copia en frío y decisiones: las hace `talent-staff-data.yml`, ver [la sección de abajo](#datos-del-staff-decisiones-de-enlaces-y-copia-en-frío-1369-1367).

#### SESSION_SECRET y TALENT_ADMIN_EMAILS
- **SESSION_SECRET**: genera ≥ 32 caracteres aleatorios (p. ej., `openssl rand -base64 32`). Cambiar este valor cierra todas las sesiones activas. Guárdalo en Vercel, proyecto `basketlab-talent`.
- **TALENT_ADMIN_EMAILS**: emails separados por comas de los administradores del proyecto (crear clubes e invitar a su primer admin y decidir los enlaces, #1400). Solo valen si Google es autoritativo para ese email: `gmail.com` o el dominio del claim `hd` de Workspace (`idToken.ts`); cualquier otro dominio no hereda administración.

#### TALENT_MASTER_KEY: quién puede leer los datos (#1375)
- **Qué es**: la clave maestra de Talent, solo suya (la de Live y Analytics es `PACKAGE_MASTER_KEY`), de ≥ 32 caracteres al azar (p. ej. `openssl rand -base64 32`). Va en dos sitios y **tiene que ser la misma**: secreto del repositorio (con ella cifra `talent-data.yml`) y variable del proyecto `basketlab-talent` de Vercel (con ella la función calcula la clave de cada club; las variables cuentan desde el siguiente despliegue). Guárdala también en un gestor de contraseñas: GitHub no la vuelve a enseñar y Vercel tampoco si se marca como sensible.
- **Cómo lee un club**: los ficheros están cifrados para un solo alcance, `talent:<id>`; el manifiesto dice cuál es (`scope`) y lleva su clave una vez por lector (`grants`): `proyecto` (el administrador del proyecto) y `club:<id>`. `GET /api/talent/key` da a quien tiene sesión la clave de su club, que vive en la memoria de la página y se va con ella («Salir» la recarga). Mientras el manifiesto publique la clave abierta (`open_key`), la web no pide nada a nadie.
- **Dar de alta un club** (#1395): 1) el administrador del proyecto, en `/clubes` de Talent, escribe el nombre y el correo de su primer administrador —tiene que ser una cuenta de la que Google responda: Gmail o Google Workspace— y le manda el aviso que da «Copiar aviso» (Talent no envía correos; la invitación vale 7 días y se renueva ahí mismo); 2) lanza *Talent staff data* a mano, que escribe `decisions/clubs.json` y lanza *Talent data*. Cuando ese run termina el club puede leer; hasta entonces ve «Tu club estará listo en unas horas». Sin el paso 2 lo hace la ejecución diaria de las 06:30 UTC. Desde ese momento el club gestiona a su gente en `/usuarios`: invitar, cambiar el rol y quitar.
- **Dar de baja un club**: tiene acceso mientras alguien pertenezca a él o tenga una invitación sin usar (`/clubes` marca «Sin acceso» los que ya no). Si nadie llegó a entrar, basta con retirar su invitación en `/clubes`. Con gente dentro no hay pantalla: en la consola SQL de Neon, `DELETE FROM memberships WHERE club_id = '<id>';` y `DELETE FROM invitations WHERE club_id = '<id>' AND used_sec IS NULL;`, y lanzar *Talent staff data*. Sus miembros dejan de recibir la clave al momento y, con la clave común cerrada, lo que se publique después no se abre con la que guardaran. **No borres la fila de `clubs`**: se lleva en cascada las decisiones de enlaces que propuso, también las ya aplicadas.
- **Lo que ve quien no puede leer** (`market/AccessGate`), una vez retirada la clave abierta: sin sesión, «Entra para ver los datos»; con una cuenta de ningún club, «Tu cuenta no tiene acceso»; con un club que la publicación aún no tiene, «Tu club estará listo en unas horas»; si el servidor falla, no tiene la variable o la clave no es la de la publicación, «No se ha podido comprobar tu acceso».
- **Cambiarla** (si se filtra): la nueva en los dos sitios, volver a desplegar en Vercel y lanzar *Talent data*. Se vuelve a cifrar todo con un alcance nuevo y las claves anteriores no abren lo que se publique desde entonces. Entre un paso y otro los clubes ven «No se ha podido comprobar tu acceso».
- **Límites**: el manifiesto es público y deja ver cuántos clubes hay (ids al azar, sin nombres); quien haya guardado la clave de su club la conserva mientras el club tenga acceso; lo ya descargado no se retira.

#### Cerrar la clave común de Talent (#1376)
Mientras el manifiesto publique `open_key`, cualquiera lee Talent. Cerrarla deja fuera a quien no tenga cuenta en un club: la fecha se acuerda antes.
1. **Requisitos**: `TALENT_MASTER_KEY` puesta en Vercel y la web desplegada después, los clubes en `decisions/clubs.json` y el último *Talent data* en verde.
2. **Ensayo, que no cambia nada a nadie**: en una ventana privada abre `https://basketlab-talent.vercel.app/?acceso=cerrado`. Esa pestaña ignora la clave común hasta que la cierres, aunque entres o salgas, y lo dice el aviso «Ensayo del cierre»: tiene que pedir entrar y, al hacerlo con tu cuenta, enseñar los datos. Que lo haga también una persona de cada club. Si sale «No se ha podido comprobar tu acceso», la clave de Vercel no es la del secreto de GitHub, o falta.
3. **Cierre**: un PR que añada `--closed` al comando de `talent-data.yml`. Al integrarlo se publica solo: alcance nuevo, todos los ficheros cifrados otra vez y con otro nombre, y la rama, como siempre, reescrita en un único commit. La clave común anterior no abre nada de lo que se publica desde entonces.
4. **Después**: `index.json` sin `open_key`, y una ventana privada pide entrar sin el parámetro.
- **Volver atrás**: quitar `--closed`; la siguiente publicación la abre todo el mundo y los clubes no notan nada.
- **Límites**: quien guardara el manifiesto y los ficheros de antes los sigue abriendo, y GitHub conserva un tiempo el commit anterior, accesible para quien sepa su SHA. Los estudios que leen lo publicado (`scripts/equivalence_pilot.py`, `scripts/capture_talent_movers.py`) necesitan entonces `TALENT_MASTER_KEY` en el entorno.

#### Datos del staff: decisiones de enlaces y copia en frío (#1369, #1367)
`talent-staff-data.yml` (diaria a las 06:30 UTC, antes de `Talent rosters` y `Talent data`, y a mano) **lee** la base con un rol de solo `SELECT` y escribe en `basketlab-archive-ext` (`ARCHIVE_EXT_DEPLOY_KEY`), siendo el **único escritor** de tres rutas: `decisions/links.json` (las decisiones aplicadas por el administrador del proyecto; ordenado y sin marcas de tiempo, repetir no cambia un byte; `Talent data` lo aplica al regenerar los enlaces), `decisions/clubs.json` (los ids de los clubes con acceso —con alguien dentro o invitado—, sin nombres, #1375) y `backups/talent-AAAA-MM-DD.bin` **en su propia rama `staff-backups`**. Cuando cambia alguno de los dos ficheros de `decisions/`, y siempre que se lanza a mano o se reejecuta, lanza `Talent data`. Sin `DATABASE_URL_READONLY` no hace nada y queda en verde.
- **Copia**: toda la base en JSON (`exportAll`, una instantánea) **cifrada antes de salir del runner** (AES-256-GCM, clave derivada con scrypt de `BACKUP_PASSPHRASE`, ≥ 16 caracteres; la copia lleva emails y `sub`). Tras escribirla, la abre y comprueba que tiene todas las tablas: una copia que no se abre falla ese día, no el día que hace falta. **Retención**: 30 días más la primera de cada uno de los últimos 12 meses; nada que no sea `talent-*.bin` se toca. **Destino** (decisión del 15/12/2026): un repositorio privado de GitHub, que **no acredita región UE**; por eso solo guarda texto cifrado y la clave vive en los secretos y fuera de GitHub. La máquina que la hace tampoco (las tres últimas al medirlo, el 23/12/2026, en EE. UU.), y en su memoria los datos están sin cifrar mientras dura el paso. Si un día se exige región UE, hacen falta las dos cosas: un bucket en la UE y hacer la copia desde una máquina de la UE.
- **La rama se reescribe entera cada día** como un único commit (`scripts/publish_staff_backups.sh`, push forzado a `staff-backups`; `main` no se toca): así una copia caducada no sigue alcanzable en commits antiguos. La rama **no debe protegerse contra force-push**. Queda el residuo de que GitHub conserva objetos huérfanos un tiempo antes de recogerlos, inaccesibles por rama (cifrados con la misma clave).
- **RGPD**: `deletePerson` borra a la persona de la base al instante; en las copias ya hechas sigue, cifrada, hasta que caducan, **12 meses como máximo** (la mensual más vieja). Las copias no se editan. Hay que decirlo en la política de privacidad antes de abrir a clubes reales.
- **Preparar el rol de solo lectura (una vez, en la consola SQL de Neon)**:
  ```sql
  CREATE ROLE basketlab_ro LOGIN PASSWORD '<contraseña larga>';
  GRANT USAGE ON SCHEMA public TO basketlab_ro;
  GRANT SELECT ON ALL TABLES IN SCHEMA public TO basketlab_ro;
  ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO basketlab_ro;
  ```
  Su cadena de conexión (con `sslmode=require`) es el secreto `DATABASE_URL_READONLY` del repositorio; `BACKUP_PASSPHRASE` es otro secreto (guárdala también fuera de GitHub: sin ella las copias no se abren). Un secreto filtrado de lectura no escribe nada.
- **Restaurar** (base nueva y vacía con el esquema: arrancar las funciones una vez la migra): descifrar con `decryptBackup` (`frontend/src/server/ops/backup.ts`) y cargar con `TalentStore.restore(dump)`, que se niega a mezclar con una base que ya tiene datos. El test `backup.test.ts` hace ese recorrido entero sobre PGlite.

#### Vistas previas de PR
- Variables del entorno **Preview** de Vercel con su propia `DATABASE_URL` (base separada de producción) y su URI de redirección en el cliente de Google (una por host de vista previa; no se ha comprobado si Google admite comodines). Sin esas variables, las rutas responden 404 y la web solo lee los datos estáticos.

### Dos proyectos de Vercel: Analytics y basketlab-talent (#877)

**Dos proyectos de Vercel sobre el mismo repositorio (#877)**: la web de Analytics (comando de build por defecto) y **`basketlab-talent`** (`https://basketlab-talent.vercel.app`; directorio raíz `frontend`, comando de build `npm run build:market` o `vite build --mode market`, directorio de salida `dist`; **la web no necesita variables** (las de las cuentas, arriba, son solo de las funciones): `VITE_DATA_BASE` es opcional y por defecto lee la rama `web-data`, y `VITE_API_BASE` solo es del respaldo de la API, que Talent no usa). Ambos se despliegan al integrar; `ci.yml` construye los dos.

### Qué hace ci.yml (tests, sin despliegue)

`ci.yml` solo ejecuta los tests (backend repartido en 4 trabajos, web, e2e); **no despliega nada**: los datos y los paquetes los publica GitHub Actions en las ramas `web-data` y `live-packages`. Si se aloja la API en algún sitio, el despliegue es cosa de quien la aloje (ver *Sin servidor alojado*).

## Grabar partidos en directo: feb-record.yml y fbcyl-record.yml

### feb-record.yml: grabador de FEB (config/feb_watchlist.json, #118)
- Para registrar el feed real de partidos (datos para calibrar el motor live, #118) edita `config/feb_watchlist.json` y haz PR a `main`: `calendars` = calendarios de FEB que se vigilan (los de `calendario.aspx?g=…&t=…&nm=…`; **el de una competición muestra un solo grupo**, así que para un grupo concreto se añade `#t=<temporada>&g=<grupo>` a la URL, p. ej. 2ª FEB A `…nm=segundafeb#t=2026&g=89999`, y `g=all` lee todos los grupos de la temporada: la Copa de España, cuyas fases aparecen ronda a ronda; las eliminatorias se leen de `Series.aspx`, #456);
  - lo normal es **no lanzarlo a mano**: con los equipos de interés en `teams` el grabador se dispara solo;
  - `teams` = ids de equipo (**todos sus partidos**; hoy 1008631 MIPELLETYMAS B.F. LEON, 1008978 Llíria, 1008857 Cultural y Deportiva Leonesa, 1010490 CAJA RURAL RDL);
  - `matches` = códigos sueltos (`Partido.aspx?p=<código>` o la lista de *Preparación live*);
  - `competitions` = calendarios cuyos partidos se graban **todos**.
- Para una sola vez, sin tocar la lista: *Run workflow* con `codes` (grabar ya), `teams` o `competition` (URL del calendario).
- Id de un equipo: enlace `Equipo.aspx?i=<id>` del calendario.
- Desde entonces el workflow lo graba solo: lanza el job entre 3 h antes y 2 h después del inicio (GitHub ejecuta el `schedule` pocas veces al día, por eso la ventana es amplia y el planner también corre tras cada *Atlas refresh*; ver [LIVE.md](LIVE.md)).
- Resultado: GitHub → *Actions* → *FEB live recorder* → la ejecución → **Artifacts** `recording-<código>` (y el informe en *Summary*).
- **Grabar ya** (sin tocar la lista): *Actions → FEB live recorder → Run workflow* con el código.
- Local: `python -m src.live_prep.recorder record --match <código> --start-at <ISO UTC>` y `python -m src.live_prep.recording_report recordings/<código> --replay`.
- Consejo: añadir el partido a la lista con **más de una hora de antelación** (el planner lo ve en la siguiente pasada de 15 min).

### fbcyl-record.yml: grabador de FBCYL (config/fbcyl_watchlist.json, spike #444, #446)

- **Grabador FBCYL (spike #444)**: `config/fbcyl_watchlist.json` (`groups` = ids de grupo del calendario, p. ej. 7298 = 1ª División Femenina A-1; `teams` = ids `idLocalTeam`/`idVisitorTeam` de los equipos vigilados, vacío = todos).
- El workflow *FBCYL live recorder* (`fbcyl-record.yml`, cada 15 min y a mano con grupo + ids de los dos equipos) lanza un job por partido con el saque a ≤ 3 h (o en juego): vigila la fila del calendario hasta que el partido tiene `universallyid`, sondea movimientos y estadísticas cada 10 s y sube como artefacto `fbcyl-recording-<clave>` la grabación y su informe, con el veredicto **GO / NO-GO** (también en el resumen del run).
- Un partido ya jugado al arrancar se deja en paz y dos lanzamientos del mismo partido se encolan.
- **Fiabilidad (#446, 23/11/2026)**: Los servidores de FBCYL (el calendario del ESB, las estadísticas y el streaming) cierran la conexión si `requests` no manda cabeceras: `http_get` envía un `Mozilla/5.0` llano.
- No hay que depender de lanzarlo a mano ([historia](evaluaciones/2026-11-27_historia-operations.md#grabador-fbcyl-fiabilidad-446-23112026)).
- El planificador lee el calendario con **3 intentos** y, si no responde, deja un `::warning::` en el run (antes un fallo daba «sin partidos» sin rastro); los domingos, miércoles y sábados hay entradas de cron extra en otros minutos (`7,22,37,52 10-21`), y basta que una dispare hasta 3 h antes del saque porque el grabador espera hasta 175 min.
- La lista vigila a 39609 (UNILEON) y 39704 (Factufix Venta de Baños: juega el miércoles 25/11 20:30 y casi cada fin de semana).
- Para ver qué vigila hoy un run: el paso *Plan* imprime la matriz y los avisos.

## Catálogo de competiciones (config/competitions.json) y archivo de partidos

### Atlas retirado (#724)
- **Ninguna parte del repositorio lee Atlas ni sus secretos** (decisión del 03/11/2026, hecha en seis pasos el 05/11/2026): el refresco programado (*Archive refresh*) trae los partidos de FEB y FBCYL al archivo privado, y `web-data`, `live-packages` y `rule-evaluation` lo restauran en un Mongo efímero y fallan sin `ARCHIVE_DEPLOY_KEY` en vez de leer Atlas.
- *Atlas compare* (el workflow de comparación) se retiró con sus módulos y tests ([historia](evaluaciones/2026-11-27_historia-operations.md#atlas-retirado-724)); el módulo del refresco se llama ahora `src/services/competition_refresh.py` (entry point `run_refresh.py`, catálogo `config/competitions.json`).
- **Fuera del repositorio, a mano**: el secreto `ATLAS_WRITE_URI` ya está borrado de GitHub; el clúster de Atlas sigue activo para otros proyectos (decisión del 05/11/2026) y BasketLab no lo usa.
### Alta de una competición nueva en la app live: una entrada de config/competitions.json (#724)

- **Una competición nueva en la app live** (resumen; el detalle, en esta sección y en LIVE.md): desde #724 se da de alta **en un solo sitio**, una entrada de `config/competitions.json` (el catálogo único de competiciones).
- Cada entrada lleva:
  - el scrape: `competition`, `competition_url`, `season_label`, `season_value`, `year`, `"groups": "all"` o un grupo concreto con `group_value` y `group_label`, y `recheck_days`;
  - lo que saben de ella los paquetes: `level`, `gender`, `clubs` de interés, `rule_config` y `group_rules` (reglas distintas por fase, p. ej. la formación en la Copa) y `packages_groups`, opcional (si solo algunos grupos de la competición llevan paquetes; hoy ninguna lo usa, así que **todos los grupos de 3ª FEB** llevan paquetes, decidido el 03/11/2026);
  - `record`: los calendarios que sigue el grabador, con `#t=…&g=…` o `g=all`;
  - `active`.
- Los clubes de interés del grabador siguen en `teams` de `config/feb_watchlist.json`.
- Después:
1. primera carga pesada con *Run workflow* y `only` (o `--only` en local);
2. **una demo**: `PYTHONPATH=".;src" python -m src.live_prep.demo_builder --collection <colección> --team <id>` y PR con los dos ficheros de `tests/recordings/`.

### FBCYL en el catálogo: run_fbcyl_catalogue.py (#724, #446, #920, #1025)

- **FBCYL entra en el scrape desde el mismo catálogo** (#724): una entrada con `"league": "fbcyl"`, `competition` (la etiqueta que forma el nombre de la colección: `FBCYL_<etiqueta>_<temporada>_`), `season_label`/`season_value` y un objeto `fbcyl` con `competition_id` (el grupo), `category`, `gender` y `territory`; no lleva URL ni calendario del grabador.
- **Desde #446 sus jornadas también llevan paquetes** (*Live packages* las publica en la misma rama y el índice las marca `league: "FBCYL"`): `competition_catalogue.fbcyl_groups` da el grupo del calendario ESB de cada colección activa, `publisher.fbcyl_round_collections` publica solo las que ya están en el archivo, los partidos salen del calendario ESB (`scraper/fbcyl_calendar`, con `matchDay` como hora de saque) con el código `fbcyl-<idMatch>` y **no se pide plantilla a FEB** (un id de equipo de FBCYL no es un id de equipo de FEB: lo que contestara sería otro equipo).
- **Desde #920, además de la Primera Nacional Femenina (A-1 `7298` y A-2 `7299`, categoría `1129`), el catálogo lleva las competiciones autonómicas de FBCYL (territorio `1`) de minibásket hacia arriba y las sénior, masculino y femenino.**
  - Decidido el 13/11/2026 tras el spike #915 con corte en cadete; informe en `docs/evaluaciones/2026-11-13_formacion-fbcyl-fiba.md`.
  - **Ampliado el 20/11/2026 (#1025) a infantil (solo 1ª División) y minibásket, también los campeonatos de España de FEB de esas categorías y la Minicopa LF Endesa (2021 a 2025)**: alevín, benjamín, premini, provincial y escolar siguen fuera.
  - Entran: 1ª y 2ª División y Liga UEMC Júnior de cadete y júnior, 1ª División masculina y femenina y Sénior FBCYL femenino.
- **Fuera**: infantil, minibásket y menores, y todo lo provincial y escolar; un torneo de selecciones dentro de una categoría («Tº …») tampoco.
- Se añaden con `python run_fbcyl_catalogue.py --season 2026 --paused 2025 --paused 2024` (pregunta al sitio a un segundo por petición, o `--combos FICHERO` con una respuesta guardada): **2026 entra activa y 2025 y 2024 pausadas** (se cargan por tandas: se pasa `active: true` a una temporada cada vez, empezando por 2025), no toca nunca un grupo que ya está y avisa de las categorías que no reconoce (no se adivinan).
- Cada entrada lleva `category` (`formacion` o sénior), `age_group` (`U16` cadete, `U18` júnior), `label` (el nombre de la categoría: «1ª División cadete femenino») y `group_label` (el grupo tal como lo escribe el sitio); su `competition` termina en `G<id del grupo>` porque el texto de un grupo no es único (todas las categorías tienen «3ª FASE - TÍTULO») y la colección se nombra con él.
- **La primera carga de 2026 son unos 40 grupos nuevos: vigilar el tiempo del primer *Archive refresh*.** (se descubren con `FBCYLWebScraper.fetch_competitions_ajax`, como en Admin).
- El refresco baja solo los partidos que faltan (`fbcyl_match_ingest`, el mismo servicio de ingesta), rellena su `DERIVED` y **no compara con ningún calendario** (FBCYL no lo tiene).
- Para añadir otro grupo: una entrada más.

### Pausar una competición: `active: false`

**`"active": false` pausa** una competición (no se scrapea, publica ni graba; sus datos siguen donde están y su nivel y género se conservan para leer temporadas anteriores); quitar la entrada **nunca borra datos** (el borrado es una orden aparte con confirmación: *Archive purge*, abajo). Un test (`test_competition_catalogue.py`) valida el catálogo y falla si el refresco antiguo de Atlas tiene una competición que el catálogo no. `ADMIN_API_KEY` no hace falta para nada de esto (#447, opcional).

### Alcance actual y primera carga pesada (#456, #437)

- **Alcance actual (#456)**: todas las competiciones senior de FEB 2026/27 —LF Endesa, Primera FEB, LF Challenge, 2ª FEB, L.F.-2, Liga U y Copa de España— con `"groups": "all"`, y de 3ª FEB todos sus subgrupos en el archivo.
- **Archivo y base local**: `python run_refresh.py --config config/competitions.json` carga todas, 3ª FEB con todos sus subgrupos; los paquetes y sus rondas salen de todos los grupos.
- **Primera carga pesada** (≈ 0,5 s por partido, el job tiene 30 min): lánzala competición a competición, *Run workflow* con `only` (p. ej. `lf2`) o `--only "tercera feb"` en local; luego el refresco programado es incremental.
- Añadir una competición/temporada: nueva entrada en `config/competitions.json` (mismos campos que el scrape de la página Admin: `competition_url`, `season_value`, `group_value`, `year` y las etiquetas que forman el nombre de la colección).

### Fases y grupos: `"groups": "all"` y valores del scraper

- **El refresh no descubre competiciones: solo scrapea lo que lista ese fichero**, pero sí descubre las **fases/grupos** de una entrada con `"groups": "all"` (sin `group_value`/`group_label`; `group_filter` opcional por subcadenas de la etiqueta): una competición con rondas (Copa de España: fase de grupos y 1/16, 1/8…) es **una** entrada y cada ronda nueva se descarga sola en la siguiente ejecución, cada fase en su colección (hermanas para Multifase); si FEB no lista grupos el informe marca error de esa competición.
- Los paquetes live toman esas fases de `COLLECTION_META` (`ingested_collections`), sin ir a FEB (y solo FEB: FBCYL entra en el scrape del catálogo pero no en los paquetes), y no hace falta la página de Admin ni `ADMIN_API_KEY` para darlas de alta.
- Los valores salen del propio scraper, sin escribir nada: `FEBWebScraper().get_feb_competitions()` da la URL de cada competición, `get_seasons` el `season_value` y `get_groups_for_season(url, season_value)` el `group_value` de cada grupo (las mismas llamadas que los endpoints de descubrimiento de Admin).
- La primera ejecución tras añadir un grupo carga **toda la temporada** de ese grupo (≈ 0,5 s por partido) y las siguientes solo lo nuevo, así que no pesa sobre el límite de 30 min del job; tras integrar el cambio, lanzar el workflow a mano una vez.
- Grupos mantenidos hoy (2026/27, #437): LF Challenge (Liga Regular Único), **2ª FEB** Liga Regular «A» y «B», **3ª FEB** Liga Regular «A-B» (las colecciones se llaman `SEGUNDA_FEB_2026_2027_Liga_Regular_A`, `…_B` y `TERCERA_FEB_2026_2027_Liga_Regular_A-B`).
- Cada grupo nuevo es una colección más en `live-packages` (una jornada por colección).
- Si Atlas estuvo **pausado** por inactividad, hay que reanudarlo en Atlas (el síntoma es `unreachable`).
## Fuentes externas (ACB, FIBA, NCAA, Euroliga): catálogo, refresco y publicación (#884)

### Catálogo: entradas con `league` acb, fiba o ncaa (#884, épica #872)

- **Fuentes externas en el catálogo (#884, épica #872)**: ACB, FIBA y NCAA son entradas de `config/competitions.json` cuyo `league` es su fuente (`acb`, `fiba`, `ncaa`; `competition_catalogue.EXTERNAL_LEAGUES`) y que llevan `division`, `gender` (`M`/`F`, obligatorio) y, en NCAA, `conference` (**una competición por conferencia**, nunca una lista plana; dos entradas con el mismo nombre y temporada en conferencias distintas son competiciones distintas).
- No llevan URL ni grupos de FEB.
- **Nunca entran en el refresco del archivo de FEB ni en los paquetes live ni en el grabador**: `refresh_entries`, `package_entries`, `package_catalog`, `record_calendars` y `fbcyl_groups` las ignoran aunque estén activas y con `packages` o `record`, y solo las lee `external_entries` (los trabajos propios de cada fuente), de modo que un fallo de NCAA, ACB o FIBA no puede parar el refresco de FEB. `test_external_sources_catalogue.py` lo hace cumplir sobre el catálogo real más una externa por fuente.
- **Su colección** se llama `<FUENTE>_<competición>_<temporada>_<conferencia>` (`competition_catalogue.external_collections`: `NCAA_D1_2026_SEC`, `FIBA_U18_EuroBasket_2026_`; una conferencia es su propia colección), de modo que la fuente se lee del nombre (`utils.collection_utils.source_of`, el prefijo exacto: nada de FEB ni de FBCYL lo confunde) y **el exportador la pone en el `league` de su entrada del manifiesto** (`feb`, `fbcyl`, `acb`, `fiba` o `ncaa`; `EXTERNAL_SOURCES` es la única lista y el contrato `RowsEntry.league` la sigue).
### Refresco: run_external_refresh.py (src/external)

- **Refresco de una fuente externa** (`python run_external_refresh.py --source ncaa --out archive-ext`; `src/external`): el trabajo de una fuente es **el único que escribe `<out>/<fuente>/`** (un escritor por carpeta; **pero todos empujan a la misma rama de `basketlab-archive-ext`**, así que el guardado integra lo que hayan escrito los demás —`git pull --rebase` y hasta 5 intentos, #1068— o un push rechazado por otro trabajo, perdería el lote entero; también `talent-rosters`) y no toca ni el archivo de FEB ni otra fuente.
- Restaura su archivo en un Mongo efímero (`MONGODB_CONNECTION_STRING`), pide a la fuente registrada los partidos de cada competición activa desde `last_ok` menos la **ventana de reescrapeo** (3 días; la primera vez, todo) y escribe el archivo con el formato del privado (`.jsonl.gz` por competición con su sha256, completo, sin aligerar) y `status.json`: `state`, `ok`, `finished`, **`last_ok`** (la frescura: se conserva si la ejecución falla), partidos, nuevos, corregidos, **no fiables** (se guardan con `_reliable: false`) y rechazados con su motivo.
- **Código de salida**: 0 si funcionó y también si la fuente no tiene scraper todavía (`pending`: ni un fallo ni cambios), 1 si falló (el trabajo se pone en rojo). `--list-sources` da, en JSON, las fuentes con una competición activa en el catálogo: de ahí sale la matriz del workflow, sin listas a mano.

### Enlaces de identidad con FEB: run_identity_links.py (#885, #978, #979)

- **Primero, los ids de FEB de una misma persona (#1407)**: `python run_identity_links.py --source feb --ext DIR --archive DIR_ARCHIVO` lee todos los partidos y lo que FEB dice de sus jugadores (plantillas y fichas, ≈ 20 s) y escribe `DIR/links/feb.json`, que leen las demás fuentes y `run_talent_data.py`: va antes que todos ellos (en `talent-data.yml`, paso «Join the ids of FEB that are one person»). Sin el fichero, cada id es una persona. Dos ids mal unidos se separan en la ficha de la persona (#1413); unir a mano otros dos no tiene pantalla (la ruta `link-decisions` lo admite, con la fuente `feb`).
- **Enlace con FEB (#885)**: `python run_identity_links.py --ext DIR [--source fiba]` lee `DIR/fiba/`, `DIR/rosters/` y `DIR/players/` (carpetas del archivo externo) y escribe `DIR/links/fiba.json` (enlaces ordenados, sin fecha: repetirlo no cambia un byte); regla y medición en `src/market/identity_link` y [evaluación](evaluaciones/2026-11-18_enlace-fiba-feb.md).
- Sobre el archivo del 24/12/2026: 399 jugadores de FIBA enlazados y 14 a revisión (#1409).
- **Decisiones y auditoría (#1315)**: `run_identity_links.py ... --audit FILE` aplica `DIR/decisions/links.json` sobre los enlaces automáticos y escribe, sin publicarla, la auditoría: cambios de estado frente al `links/<fuente>.json` anterior (alertas: `degraded`, `relinked`, `disappeared`) y qué pasó con cada decisión (aplicadas, huérfanas); imprime una línea de aviso si hay algo. En CI el fichero de enlaces no se escribe de vuelta, así que allí no hay ejecución anterior (solo decisiones); para ver los cambios hay que correrlo contra una copia local del archivo externo.
- NCAA (#1293): `python run_identity_links.py --source ncaa --ext DIR [--archive DIR_ARCHIVO]` lee las plantillas de ESPN de `DIR/ncaa-rosters/` (`run_ncaa_roster_sweep.py`: curso y país de nacimiento) y las plantillas y las fichas de FEB de `DIR/rosters/` y `DIR/players/` (con `--archive`, el sexo de sus competiciones) y escribe `links/ncaa.json`: `linked` con un único candidato con país y edad (#1329), el resto `review` (sin plantillas de la NCAA termina con error y no escribe nada). Criterio en [ARCHITECTURE](ARCHITECTURE.md). `talent-data.yml` lo ejecuta en el paso «Link the NCAA players» (solo si hay plantillas de la NCAA en `archive-ext/ncaa-rosters/`; archivo derivado del run, nunca se escribe de vuelta).
- FBCYL (#978): `python run_identity_links.py --source fbcyl --archive DIR_ARCHIVO --ext DIR` (los partidos de FEB y FBCYL del archivo privado, las plantillas y las fichas de FEB de `DIR/rosters/` y `DIR/players/` y el catálogo, `--catalogue`, para el sexo y la categoría) escribe `links/fbcyl.json`; sobre el archivo del 24/12/2026: 681 personas de FBCYL enlazadas (348 por nombre completo y nacimiento, 242 por club, 50 por clubes que van juntos, #1408, y 41 por nombre único, #1327) y 33 a revisión.
- **Consumo (#979):** `talent-data.yml` regenera `links/fiba.json` en cada ejecución (paso «Link the external players», tras bajar el archivo externo y antes de construir; es un fichero derivado de esa ejecución y **no se escribe de vuelta** a `basketlab-archive-ext`, que sigue con un escritor por carpeta; sin partidos de FIBA aún, el paso no hace nada) y `run_talent_data.py --ext archive-ext` da a las filas de FEB la biografía de FIBA de los jugadores **`linked`** (nacimiento, altura y nacionalidad; por campo gana la temporada más reciente de cualquier fuente, decisión del 01/12/2026; `bio_from` dice de dónde salió);
  - los `review` no se usan hasta que el staff los resuelva en `/revision` de Talent (#980, #1400): el administrador del proyecto decide y deshace, o aplica lo que propone un club. Se guarda al momento y **llega a las fichas con la siguiente publicación**: la acción diaria `talent-staff-data.yml` lo lleva a `decisions/links.json` y publica (#1369); para no esperar, lánzala a mano. **Un enlace automático equivocado** no está en la cola: el administrador lo rechaza en la ficha de la persona, «Enlaces de esta ficha» (#1413); una vez publicado se deshace en `/revision`. Si la regla vio a otras personas posibles, el jugador espera allí con ellas (#1418); si no, se queda sin enlace, entre los ya decididos, y para decir quién es no hay pantalla (la ruta `link-decisions` lo admite).

### Zonas de tiro, enlaces de FBCYL y recuadre de lo no fiable (#994, #996, #887)

- **Zonas de tiro (#994):** `talent-data` publica además un fichero `zones` por competición y temporada (recorre los tiros de cada partido una vez más: es lo que más alarga el run, a medir en el primero real).
- **Índice persona → competiciones (#1141):** `talent-data` publica además `persons` en el manifiesto: **32 ficheros sellados** (`players/persons|<n>|<hash>.json`, el mismo alcance que las filas) con, de cada persona, las claves de las competiciones donde tiene filas; una persona está en el fichero del **CRC-32 de su id módulo 32** (`persons_publish.shard_of`, y lo mismo calcula el navegador). Con los 24.800 jugadores de hoy, ≈ 7 KB comprimidos cada uno. Un cambio de competición de una persona cambia **un** fichero y una corrección de un acta, ninguno; un fichero que dice lo mismo conserva sus bytes. La ficha y el comparador abren este fichero y solo las competiciones de la persona (antes, las 129 de su liga: 15,7 MB), más las de FBCYL que `identities` enlaza; una publicación sin el índice (anterior) se lee como antes.
- Tamaño: estimado en ≈ 2 MB para las ≈ 30.700 filas actuales (20 enteros por jugador y equipo, sellado y comprimido; en los vectores, ≈ 22-34 bytes por fila con pocos tiros), a confirmar con la primera publicación; el buscador no lo descarga.
- **Enlaces de FBCYL (#996):** el paso «Link the FBCYL players» regenera `links/fbcyl.json` (`run_identity_links.py --ext archive-ext --source fbcyl --archive archive`: necesita el archivo restaurado, los rosters y el catálogo, por eso va después de ambas descargas; fichero derivado de la ejecución, no se escribe de vuelta; un fallo pone el run en rojo) y el build lo consume: solo los `linked` dan `linked_to`, la biografía de la persona de FEB y el fichero `identities` (los `review` esperan al staff, #980).
- Altura, posición y nacionalidad salen de la temporada más reciente entre todas las fuentes (decisión del 01/12/2026); el nacimiento es inmutable (`bio_conflict`); se informa de todas las nacionalidades.
- **Campos nuevos de una fuente:** una fuente puede declarar `refetch_filter` (un filtro de Mongo): los partidos guardados que cumplen el filtro no cuentan como conocidos y se piden una vez más (FIBA: los guardados sin `birth` en sus jugadores, antes de guardar la biografía, #887); al volver a guardarse ya tienen el campo (vacío o no) y no se repite. Mientras quede algún partido guardado que cumpla el filtro, esa competición se pide **desde el inicio de la temporada** y no desde la ventana de la última pasada buena (las fuentes recorren el calendario por días, así que sin esto no llegarían a los antiguos; `refresh._has_stale`, #1195): NCAA masculina (`{HEADER.PERIODS no existe, competición «… Men»}`) reconvierte así sus partidos anteriores a #1131, con el presupuesto de cada pasada (si se agota, la siguiente sigue donde quedó).
- **Recuadre de lo no fiable:** cada partido guarda con qué versión de la regla se cuadró (`_reconciled_with`, `RECONCILE_VERSION` en `market/box_reconciliation`; súbela al cambiar la regla).
- Al refrescar, los no fiables de una versión anterior se vuelven a juzgar **desde lo guardado**, sin pedir nada a la fuente ni gastar presupuesto, una vez por versión: un partido malo de verdad no se reevalúa cada día.
### Capturar fichas reales de FIBA para los tests: capture_fiba_fixtures.py (#887)

- **Capturar fichas reales de FIBA para los tests (#887)**: `python scripts/capture_fiba_fixtures.py fiba-u18-eurobasket-2025/125809-FRA-AUT …` (o `--event <evento>` para la página de un evento) descarga de la web pública de FIBA **una petición cada 2 s**, con un agente identificable y sin clave, une los trozos de datos de la página y guarda `tests/fixtures/fiba/<partido>.flight.gz` (gzip sin fecha: el mismo fichero si la página no cambia); reintenta una página genérica hasta 4 veces.
- No lo ejecuta el CI.
- La ficha de FIBA es de Next: un cambio de su formato lo detecta `parse_game` (`FibaPageError`), no una cifra rara.
### Catálogo de ACB: run_acb_catalogue.py (#886, D2c)

- **Las ediciones de ACB en el catálogo (#886, D2c)**: `python run_acb_catalogue.py [--dry-run]` pregunta a la API de ACB por las ediciones de la Liga Endesa desde 2019/20 y añade a `config/competitions.json` una entrada **pausada** (`active: false`, `acb: {competition_id: 1, edition_id}`) por cada una con clubes; no toca lo que ya hay ni activa nada (activar es poner `active: true`, y aun así todavía no hay fuente de ACB registrada).
- La clave de la API se lee del JavaScript público del sitio en cada ejecución y no se guarda.
- Riesgo legal abierto: [informe](evaluaciones/2026-11-20_acb-spike-886.md).

### Fuente ACB en el refresco diario (#886, D2i)

- **La fuente ACB en el refresco diario (#886, D2i)**: `run_external_refresh.py --source acb` (el `--budget` de ACB son **peticiones**, no partidos: 900 por defecto, unos 15 minutos a 1 por segundo; el calendario cuesta 19 por edición en cada ejecución y un partido nuevo, 2 páginas más las de sus jugadores).
- Una edición de `config/competitions.json` está pausada hasta que se pone `active: true`: **empezar por 2025/26 (edición 90, la última completa) con un presupuesto bajo**, revisar el resultado (`status.json`: partidos, no fiables, notas) y abrir las demás de una en una.
- Los partidos cuyo estado en el calendario no es `FINALIZED`, o cuyas páginas dan 404, se vuelven a pedir en la ejecución siguiente; uno ya guardado no se pide de nuevo, así que **si le faltó la página de un jugador se queda sin su biografía y sin mapa de tiros** (límite conocido).
- Riesgo legal abierto: [informe](evaluaciones/2026-11-20_acb-spike-886.md).

### Enlace de ACB: links/acb.json (#886)

**Enlace de ACB (#886)**: `talent-data.yml` regenera `links/acb.json` (`run_identity_links.py --ext archive-ext --source acb`, paso «Link the ACB players», como el de FIBA: archivo derivado del run, nunca se escribe de vuelta; sin partidos de ACB en el archivo no hay nada que enlazar y no es un error) y la construcción da a las filas de FEB la biografía de los jugadores enlazados de FIBA y de ACB, **también la posición** (FEB la deja vacía en ~90 % de las fichas; por campo gana la temporada más reciente).

### Fuente FIBA en el refresco diario: run_fiba_catalogue.py (#887, D3b)

- **La fuente FIBA en el refresco diario (#887, D3b)**: las entradas de FIBA del catálogo llevan `fiba: {"event": "fiba-u18-eurobasket-2025", "max_games": N?}` (y `category`/`age_group`/`label` los de formación).
- **Están activas las 22** (≈ 1.170 partidos, que el presupuesto de 300 por pasada carga en unas cuatro diarias).
- Un evento nuevo del catálogo nace pausado (`active: false`) hasta que se decide.
- **La lista de las activas está fijada en `tests/test_external_fiba_catalogue.py` (`ACTIVE_FIBA_EVENTS`)**: activar otra es un cambio de ese test en el mismo PR, nunca un efecto de una edición en bloque del catálogo.
- Se añaden con `python run_fiba_catalogue.py --year 2025 [--year 2026 …] [--dry-run]`, que **pregunta a la web de FIBA** qué eventos existen (una petición cada 2 s) y añade solo los que listan partidos reales (22 el 18/11/2026: 2024, 2025 y 2026, con 1.225 partidos en total); no toca lo que ya hay.
- **Cortesía con el sitio**: una petición cada 2 s como mucho, **agente genérico que no nombra el proyecto**, sin clave, reintentos con esperas que se duplican y un presupuesto de **300 partidos por ejecución** (≈ 10 min), de modo que cargar 1.225 partidos lleva unos cinco días; para acelerarlo o frenarlo, *Run workflow* de *Archive ext refresh* con `budget`, o `max_games` en la entrada.
- Un partido que no se puede leer se anota en el `status.json` (`notes`, hasta 20) y el siguiente día se vuelve a pedir; si el formato de la web cambia y ninguna ficha se lee, la ejecución falla y abre su issue.
- Los partidos que no cuadran con su caja oficial se guardan marcados y no se publican (criterio de #884).
### Competiciones de clubes de FIBA: EuroLeague Women y EuroCup Women (#1039)

- **Las competiciones de clubes de FIBA (#1039, 23/11/2026)**: la **EuroLeague Women** y la **EuroCup Women** están en `fiba.basketball` y las lee la fuente de FIBA tal cual; solo cambia el catálogo.
- Una temporada se nombra por la forma **corta** de sus dos años (`euroleague-women-25-26`; la larga, `-2025-26`, y cualquier temporada que no exista devuelven la página genérica de 5 «partidos» sin equipos, que el catálogo y la fuente ya descartan). `python run_fiba_catalogue.py --club-season 2024 --club-season 2025 --club-season 2026` añade, **pausadas**, las seis ediciones que existen (2024/25 a 2026/27; antes no hay evento): `competition` «EuroLeague Women» o «EuroCup Women», femenino, `season_value` el año en que empieza (como FEB) y `season_label` `2025/2026`.
- Se activan con `python run_catalogue_activate.py --season 2025 --league fiba` (el script ya admite `fiba`).
- Una petición por partido: la Euroliga ≈ 110 por temporada y la EuroCup ≈ 216; en la muestra medida, 48 de 48 partidos fiables ([informe](evaluaciones/2026-11-23_euroliga-femenina-spike-1039.md)).
- **Activada la EuroLeague Women 2026/27 el 04/12/2026 (#1233)**, la temporada en juego, para su calendario: primera carga ≈ 56 partidos jugados (cabe en el presupuesto de 300 de una pasada, una petición cada 2 s). La EuroCup y las temporadas pasadas siguen en pausa.
- **Calendario (#1233)**: el refresco de FIBA guarda en `archive-ext/fiba/schedule.json` el listado de cada evento que aún tiene partidos por jugar con los dos equipos conocidos (el que ya pide para saber qué partidos leer: ninguna petición más); un torneo terminado no se guarda. La publicación hace con él el calendario de la fase de grupos en curso (`fiba_calendar`); sin fase de grupos pendiente, no hay calendario y Previa y Simulación quedan ocultas.
### Fuente de la Euroliga: run_euroleague_catalogue.py (#1038, D6a)

- **La fuente de la Euroliga en el refresco diario (#1038, D6a)**: `src/external/euroleague_*` lee la API pública (`api-live.euroleague.net/v2` para el calendario y la caja con la biografía de cada jugador; `live.euroleague.net/api` para la jugada a jugada y los tiros), sin clave y con un `Mozilla/5.0` plano.
- **Catálogo**: `python run_euroleague_catalogue.py [--dry-run]` añade, **pausadas**, una entrada por competición y temporada: la **EuroLeague** (`E`) y la **EuroCup** (`U`) desde 2017/18 y el **U18 Next Generation Tournament** (`J`) desde 2019/20, que es el primer año en que su jugada a jugada cuadra con la caja en todos los partidos medidos (spike del 23/11/2026); una entrada de J reúne todos los torneos de la temporada (cada uno es una «temporada» de la API: `JTA25`).
- Se activan con `python run_catalogue_activate.py --season 2025 --league euroleague`.
- **Cliente**: una petición cada 0,5 s como mínimo (la API da 429, Cloudflare 1015, desde unas 8 por segundo y se recupera en ≈ 2 minutos: un 429 se espera 60 s por intento), presupuesto por ejecución (`--budget`, 1.300 por defecto ≈ una temporada de la Euroliga: **un partido son 3 peticiones**, caja, jugada a jugada y tiros).
- El id del partido lleva el código de la temporada (`euroleague:E2025_1`) porque el de cada torneo U18 empieza otra vez en 1; el del equipo es su código de club y el del jugador su código (`009849`, el mismo en cualquier temporada y competición: el enlace entre EuroLeague, EuroCup y U18 es directo).
- **Cuadre**: los cuatro partidos reales (Euroliga, prórroga, EuroCup, U18) cuadran con la caja oficial, también en las estadísticas informativas; las pérdidas del equipo van en el total oficial y en `TEAMACTIONS`, los rebotes de equipo solo en `TEAMACTIONS`.
- **Mapa de tiros**: la API da centímetros desde el aro (`x` a lo ancho, `y` a lo largo) y se pasa a los porcentajes de FEB con `feb_coordinates` de ACB; solo se publica completo (todos los tiros de campo con su tiro, unidos por el número de jugada).
- Límite: la lateralidad de los tiros no se ha podido contrastar con ninguna fuente (las familias de zona no dependen de ella).
- **Sin hacer todavía**: el enlace de identidad con FEB (los jugadores traen nacimiento y altura: el `links/euroleague.json` y su paso en `talent-data.yml`) y activarla (la primera carga de una temporada son ≈ 1.200 peticiones: un lote por día o `budget` manual).

### Fuente NCAA D1: run_ncaa_catalogue.py (#888, D4, #966)

- **La fuente NCAA D1 en el refresco diario (#888, D4; #966)**: `src/external/ncaa_*` lee ESPN (JSON público, masculino y femenino, `groups=50` = División I).
- **Catálogo**: `python run_ncaa_catalogue.py --season 2025 [--dry-run]` añade, **pausada**, una entrada por conferencia, temporada (el año en que empieza) y sexo (62 de 2025/26; la competición se llama «D1 Men» o «D1 Women» porque el nombre de colección no lleva sexo); **la conferencia se identifica por `ncaa.conference_id`, obligatorio y único por sexo y temporada, no por el nombre** (la Summit tiene id 49 en masculino y 47 en femenino; la Pac-12 de 2026/27 es otra organización que la que desapareció).
- **Cliente**: `Mozilla/5.0` normal (ESPN responde 403 a un User-Agent que nombra un bot), una petición por segundo y un presupuesto por ejecución (`--budget`, 1.200 por defecto).
- **Un partido se guarda una vez, en la colección de la conferencia del equipo local** (la del visitante si el local no es D1) **y completo** (los dos equipos, caja y jugada a jugada); cada equipo lleva `conference_id`, `conference` y `division1` **de ese día**, y **lo que se publica solo lleva los equipos D1** (#1061: `export_collection` deja fuera de `team_rows` y `player_rows` al equipo con `division1: false`, por (partido, lado); el partido y su caja siguen completos en el archivo; FIBA y ACB, que no dicen nada de la división, no se filtran).
- **Mapa de tiros (#1062)**: ESPN da cada tiro de campo en pies sobre una media pista ya plegada (`x` a lo ancho de 0 a 50, `y` desde el aro; la canasta está en 25, 0: la distancia del texto de la jugada, «25-foot three point jumper», encaja con 0,36 pies de error en 283 tiros); se pasa a los porcentajes de la pista entera de FEB como en ACB (`ncaa_coordinates`: local en la canasta izquierda, visitante en la derecha, distancias al aro en metros).
- **Los 718 tiros de campo de los seis partidos reales caen en la zona de 2 o de 3 puntos que dice ESPN**.
- Como en FEB y ACB, el mapa solo se publica **completo** (todos los tiros de campo con coordenadas; si falta alguno o no hay jugada a jugada, `SHOTCHART` va vacío) y la sección de tiros de `web-data-ext` deja fuera al equipo que no es D1.
- Límite: la lateralidad (izquierda/derecha) de las alas y esquinas no se ha podido contrastar con ninguna fuente (solo la distancia): si estuviera invertida las familias (esquina, ala, centro del arco) no cambian.
- **Primera carga por lotes**: al agotarse el presupuesto la fuente se detiene sin error, guarda lo leído y el estado dice `partial: true` **sin mover `last_ok`** y deja **una sola nota** `budget:` por ejecución, no una por entrada (#1073) (el siguiente lote sigue desde la misma fecha y salta lo ya guardado); el primer lote relee los marcadores de los días (≈ 330 peticiones por temporada y sexo, una vez por ejecución para todas las conferencias).
- **Fiabilidad**: la reconciliación compartida (`market.box_reconciliation`) sobre 80 partidos reales de 2025/26: 80 válidos y 79 fiables; el no fiable tenía la jugada a jugada vacía con la caja completa (se guarda con `_reliable: false`).
- **Activada la 2025/26 el 23/11/2026 (#1060)** con `python run_catalogue_activate.py --season 2025 --league ncaa` (las 62 entradas). **La 2026/27 (64 entradas: 32 conferencias por sexo, con la Pac-12 nueva) se añadió y activó el 11/12/2026 (#1333)** con `run_ncaa_catalogue.py --season 2026` y `run_catalogue_activate.py --season 2026 --league ncaa`; la 2025/26 se mantiene activa y las dos temporadas se reparten el presupuesto diario.
- **Una competición nueva en un catálogo ya cargado (#1356, #1358)**: `since` es la última ejecución buena de la **fuente**; el estado guarda `loaded` (las competiciones que una ejecución **completa** cargó entera) y las que no están en él se piden desde el principio de la temporada (`since=None`) una vez, aunque ya tengan algún partido; antes la 2026/27 añadida el 11/12 solo recibió lo posterior a la última ejecución (274 partidos masculinos en toda la NCAA). Una ejecución parcial no marca ninguna; lo ya guardado no se vuelve a pedir (`known`), solo se releen los marcadores.
- **Primera carga**: ≈ 11.000 partidos y el cron diario de las 06:30 UTC pide 1.200 peticiones, así que sola tardaría ≈ 10 días.
- Medición del primer lote (≈ 9,8 KB comprimidos por partido, 5,4 % no fiables, `partial: true` sin mover `last_ok`) ([historia](evaluaciones/2026-11-27_historia-operations.md#fuente-ncaa-primer-lote-real-888-23112026)).
- Un presupuesto de 4.000 cabe en ≈ 67 minutos (el job tiene 120); para acelerarla se lanza `archive-ext-refresh.yml` a mano con `budget` (p. ej. 4.000 ≈ 70 min, el job tiene 120; un solo trabajo por fuente a la vez) y se mira tras cada lote el estado (`partial: true` hasta que acabe), el **tiempo**, el **tamaño de `archive-ext`** y de `web-data-ext`, los no fiables y las notas; medición y límites en la [evaluación](evaluaciones/2026-11-23_ncaa-d1-888.md).
- **Calendario (#1101)**: tras los partidos, el refresco de la NCAA pide con el mismo presupuesto el marcador de los días de la temporada regular (25-10 a 15-03) que necesita `schedule.json`: cada día una vez, los 3 anteriores y los 7 siguientes en cada ejecución y los posteriores una vez por semana. La primera vez son ≈ 140 días por sexo (≈ 280 peticiones, ≈ 5 min); después ≈ 22 al día y ≈ 100 más una vez por semana. Un presupuesto agotado deja el calendario como estaba (nota en el estado). Solo se guardan los partidos de liga de conferencia, una línea por elemento (los cambios diarios son pequeños para git).
### NCAA y fuentes externas: respuesta cortada IncompleteRead (#1088)

**Respuesta cortada (#1088, 24/11/2026)**: `IncompleteRead`: `http.client.HTTPException` no es un `OSError`, así que se saltaba los reintentos de los clientes (NCAA, Euroliga y ACB) y tumbaba la ejecución; ahora cuenta como un fallo de red más (se reintenta y, si no llega entera, es un `…FetchError` de ese partido).

### NCAA: una conferencia lista solo sus equipos, members (#1103)

- **Una conferencia lista solo sus equipos (#1103, 26/11/2026)**: (desde #1354 la competición guarda también los partidos de sus equipos como visitante contra otras conferencias, copiados del dueño sin peticiones; el archivo crece ≈ 36 %, y una conferencia ya muestra a todos sus equipos con partidos) la competición de una conferencia guardaba los partidos cuyo local es de ella, así que los equipos de otras conferencias que fueron de visitante estaban en las tablas y selectores con 0 partidos de local y 1-2 de visitante (139 equipos en la SEC, de los que 16 eran suyos).
- `publish_external` calcula los **`members`** de cada competición (`conference_members`: los ids de los equipos cuyo `conference_id` es el de la conferencia; los que no son D1 no tienen) y los pone en la entrada de `rows` del manifiesto (contrato `RowsEntry.members`, solo NCAA).
  - la web (`loadWebMembers`) **lista solo esos** en la tabla de equipos y su rival, los nombres de los selectores y de los informes, la tabla de jugadores y la de posesiones.
- **Las filas no se tocan**: lo que un miembro hizo contra ellos sigue contando en sus cifras.
- Un manifiesto sin `members` (FEB, FBCYL, FIBA) o que no se puede leer lista a todos.
- **Solo se calculan los miembros (#1136)**: los informes, las imágenes, los quintetos, las rotaciones, las asistencias y el IN/OUT de una competición con `members` se calculan solo para sus miembros, y un informe de rival se envuelve solo para los clubes miembros. Antes, el índice de informes de la ACC pesaba 3,6 MB (169 equipos para 18 miembros) y los quintetos del Big Ten 2,7 MB.
  - `publish_web_data(members=…)` los pasa a `section_payload` y al runner paralelo, y entran en la huella de la competición. Una lista vacía equivale a no filtrar, como en la entrada de filas.
  - El modelo de envoltorios (solo el ámbito de la competición) sigue pendiente de #591.
- Sin cambiar: el ajuste por rival, la consistencia y la multifase siguen con los equipos que traen (las páginas parten de la lista filtrada).

### NCAA: histórico ligero, light_history (#967)

- **NCAA solo guarda jugadas y tiros de las dos últimas temporadas (decisión del 24/11/2026, #967)**: `NcaaSource.light_history` hace que `refresh_source` vuelque el archivo con las temporadas anteriores a las dos más recientes **del catálogo de la fuente** (activas o pausadas) en versión ligera: se quitan `PLAYBYPLAY` y `SHOTCHART` y queda la caja (`archive.json` lo marca con `light: true`).
- Un partido ligero conserva su `_reliable` (se publican sus filas; no hay lineups, in/out ni tiros de esa temporada) y **no se vuelve a juzgar** (`_rejudge` solo mira partidos con jugada a jugada).
- Una temporada se aligera sola cuando el catálogo suma otra más reciente.
- Con esto NCAA no crece hacia ~1,1 GB y los assets de release de #967 no son necesarios por NCAA.
- Las demás fuentes externas guardan todo (se activa con `light_history = True` en la fuente).

### Una ejecución que falla a medias conserva lo leído (#1090)

**Una ejecución que falla a medias conserva lo leído (#1090)**: ante una excepción no prevista `refresh_source` guarda los partidos ya fusionados (el archivo, con `allow_shrink=False`), deja `state: failed`, **no mueve `last_ok`** y añade `saved` (partidos nuevos conservados) y los recuentos reales; si falla antes de restaurar el archivo no escribe ninguno. El paso «Save the archive» del workflow ya corre tras un fallo, así que un lote de ≈ 20 minutos no se pierde entero.

### Un partido ilegible no tumba la ejecución: finish() (#1086, #1091)

- **Un partido ilegible no tumba la ejecución (#1086, 24/11/2026)**: `NcaaSource.finish()` (lo llama `refresh_source` al final) falla **solo si en toda la ejecución no se pudo leer ningún partido** y el error nombra uno; un partido ilegible suelto queda en las notas (`<id>: format: …`) y se vuelve a pedir en la siguiente.
- El partido concreto de ESPN (401829462) listaba a un suplente que no jugó solo con `shortName`, sin id ni estadísticas (#1091): `parse_summary` deja fuera a quien no tiene id y no jugó (con estadísticas y sin id sigue siendo error).
- **La Euroliga usa el mismo patrón** (`EuroleagueSource.finish()`).

### Coste de la publicación de NCAA: inout y lineups (#888)

- **Coste de la publicación de NCAA y qué se hizo (23/11/2026, #888)**: **`inout`**: `export_inout` pide **todos los jugadores en un solo recorrido** (`get_players_in_out_stats`: un partido se lee una vez y su analizador lo comparten sus jugadores; el resultado de cada jugador es idéntico al de la consulta por jugador, que sigue existiendo como oráculo): 10 partidos, 7 s; 30, 16 s, y ya lineal. (2) **`lineups`** recalculaba, por cada quinteto, quién estaba en pista en cada instante del partido: `LineupExtractor` lo recordaba por (equipo, instante) (3× en quintetos); desde #1215/#1216 una sola reproducción por partido sirve a todos los tamaños y a las Rotaciones.
- Las dos aceleran también el `web-data` de FEB, que usa el mismo código.
### Workflows de las fuentes externas: archive-ext-refresh.yml y web-data-ext.yml (#884)

- **Workflows de las fuentes externas (#884)**: `archive-ext-refresh.yml` (**cada día a las 06:30 UTC**, y a mano) genera su matriz del catálogo (`run_external_refresh.py --list-sources`: una fuente nueva tiene su trabajo sin editar nada; sin ninguna fuente activa no hace nada en lugar de fallar), con **`fail-fast: false` y un carril de concurrencia por fuente** (`archive-ext-<fuente>`): un fallo de NCAA, ACB o FIBA no para a las otras ni al refresco de FEB, y **ninguno de los dos se espera ni se lanza el uno al otro** (no usa `ARCHIVE_DEPLOY_KEY` ni `restore-archive`).
- Cada trabajo es el único escritor de la carpeta de su fuente en el repositorio privado `basketlab-archive-ext` (secreto `ARCHIVE_EXT_DEPLOY_KEY`): hace commit **solo de esa carpeta**, también tras un fallo (el estado con `last_ok` conservado es lo que dice la frescura), y **un fallo abre —o comenta— por sí solo un issue** «Fuente externa X: el refresco diario falla».
- `web-data-ext.yml` publica a la rama **`web-data-ext`** (raw de GitHub, grupo de concurrencia propio: dos escritores en la de `web-data` competirían):
  - tras cada refresco de las externas (también uno rojo: se publican las filas de la última ejecución buena y la frescura lo dice; uno cancelado, no);
  - y cuando cambia el código que da forma a los ficheros;
  - con la misma `PACKAGE_MASTER_KEY` que `web-data`, así que **una sola clave abierta abre las dos publicaciones**.
- Hoy no hay ninguna fuente registrada (bloques D2 a D4): ningún trabajo de refresco corre y `web-data-ext` publica un manifiesto vacío y válido. `tests/test_external_workflows.py` hace cumplir la cadencia diaria, el aislamiento y la ausencia de referencias cruzadas con los workflows de FEB.
### La web lee las dos publicaciones: web-data y web-data-ext (#884, PR C)

- **La web lee las dos publicaciones (#884, PR C)**: `webdata/client.ts` tiene un segundo cliente sellado para `web-data-ext` (`VITE_DATA_EXT_BASE`; por defecto la rama `web-data-ext` de GitHub) y **elige la publicación por el nombre de la colección** (`webdata/sources.sourceOf`: el prefijo exacto `ACB_`, `FIBA_` o `NCAA_`, la misma regla que `source_of` de Python), así que no se pregunta nada para saber dónde está una competición y una de FEB nunca pide nada a la externa.
- La lista de competiciones (`loadWebCollectionInfos`) trae las de FEB y FBCYL y después las externas, con su `league`, su categoría y sus etiquetas; **si la publicación externa no se puede leer (caída, aún sin crear, otro esquema) simplemente no están**: FEB nunca depende de ella. `loadSourceFreshness` da la frescura de cada fuente (`sources` del manifiesto; vacía si no se puede leer).
- El estado de una ejecución fallida **conserva los conteos de la última buena** (`games`, `unreliable`): un fallo no cambia lo que guarda el archivo.
- La publicación de prueba que usan los tests de la web es `tests/local_vectors/web_data_ext` (`generate_web_data_ext.py`: FIBA al día y NCAA con su última ejecución fallida).

## Histórico y formación de FEB: entradas, tandas y horizonte de datos (#875, #876, #991)

### Entradas de formación e histórico sénior (#875, #876, #914, #1052)

- **Campeonatos de formación de Talent (#875, épica #872)**: 36 entradas del catálogo (júnior y cadete de clubes y SSAA cadete, masculino y femenino, 2020/21–2025/26; 2019/20 no hubo) con `packages: false` **y `category: "formacion"`, `age_group` (`U16` cadete, `U18` júnior) y `label` (#914: el nombre que lee la gente, «Campeonato de España de clubes · Júnior femenino»; los códigos de FEB no lo tienen)**: el refresco las scrapea y `web-data` las publica (el género sale de `package_catalog`), pero no tienen paquetes live ni calendarios que grabar.
- **Se cargan por tandas** para no agotar los 90 min del refresco de FEB (unos 90 partidos por campeonato y temporada, ≈ 0,5 s cada uno): las activas, en tandas (ver **Tandas del histórico**); el `recheck_days` evita repasarlas después.
- Una temporada sin campeonato (o sin boxscore, como antes de 2020/21) no da partidos.
- **Histórico sénior (#876)**: 38 entradas más (LF Endesa, Primera, Segunda, L.F.-2 y Tercera FEB 2020–2025, LF Challenge 2021–2025, Copa 2024–2025 y Liga U 2025: solo las ediciones que existen, porque la página cae a otra temporada cuando no hay edición) con `packages: false`; con las tandas que se vayan activando (Tercera FEB, ≈ 1.770 partidos por temporada, va aparte); el resto, inactivas. `package_catalog` prefiere la entrada con paquetes: una temporada pasada listada después no quita los clubes ni las reglas de la actual.
- **Minibásket de clubes (`C ESP CLUBES MINI FEM|MASC`)**: la FEB solo los lista desde 2022/23; las ediciones 2021/22 y 2020/21 están **en pausa** (`active: false`, #1052) porque «FEB no lista grupos» hacía fallar en rojo cada refresco.
- Una edición que la FEB no tenga, a pausa y con la nota; el test `test_competition_refresh_closed_seasons.py` lo vigila.

### Tandas del histórico: run_catalogue_activate.py (#876)
- El histórico sénior y la formación de FEB (`packages: false`) están en el catálogo pausados y se **activan por tandas**: un refresco carga unas dos temporadas (≈ 2.100 partidos cada una, ≈ 0,5 s por partido) dentro de sus 90 min.
- Se activan con `python run_catalogue_activate.py --season 2023 --season 2022 --exclude "TERCERA FEB"` (`--only "TERCERA FEB"` para Tercera, `--league fbcyl` para una temporada pausada de FBCYL): solo cambia `active` de las entradas pausadas de esas temporadas, nunca la temporada en curso ni lo ya activo, y una segunda ejecución no mueve ni un byte.
- **Cada tanda es un PR pequeño de solo configuración** (más el cambio de `LOADED_SEASONS` en `tests/test_competition_catalogue.py`); se integra, se espera al *Archive refresh* que la carga y se mira antes de activar la siguiente: **tiempo del run** (que no roce los 90 min), **tamaño de `web-data`** y que `talent-data` publique sus filas.

### Qué publica web-data: solo temporada actual y anterior (#991)

- **Decisión del 19/11/2026 (#991)**: **`web-data` publica solo la temporada actual y la anterior** (las dos más recientes de cada liga presentes en el archivo; FEB `2026_2027`, FBCYL `2026`; una colección sin temporada en el nombre se publica, no se da por antigua; un `--collection` explícito se publica tal cual).
- **Talent mantiene el histórico (decisión del 19/11/2026): no hay purga automática del archivo ni de `talent-data`; la única que borra es *Archive purge*, a mano**.
- Lo antiguo sigue en el archivo privado y en `talent-data` (todas las temporadas) y deja de salir en los selectores de Analytics; las tandas siguen cargando el archivo (cuestan tiempo de refresco, no tamaño de `web-data`).
- Al cambiar de temporada, la más antigua sale de la publicación en el siguiente run.

### Regla del histórico: 10 temporadas y tres niveles (23/11/2026)

- **Regla del histórico (23/11/2026, para todas las fuentes)**: el horizonte de carga es de **10 temporadas** y tiene **tres niveles**. (1) **Archivo privado**: lo cargable **y fiable** de las últimas 10 temporadas, con el partido completo;
  - la profundidad real la fija además la calidad de cada fuente (la Euroliga solo cuadra desde 2017/18, [spike](evaluaciones/2026-11-23_euroliga-spike-1038.md)) y no se purga nada de lo ya cargado (decisión del 19/11). (2) **Filas por jugador y temporada** (Talent y Analytics): las mismas 10 temporadas, porque Talent evalúa hasta los 25–26 años y seguir a un jugador desde los 16 (U16) pide 10 temporadas;
  - con 5 se perdería justo la formación que usan el índice E3 y el grafo E1. (3) **Secciones pesadas** (partidos, tiros, quintetos, jugada a jugada): solo temporada actual y anterior (#991).
- Más allá de 10, solo como carga puntual para un estudio concreto.
- Hoy el tope casi no limita (FEB y formación desde 2020/21, 6 temporadas); sí lo hará en NCAA y Euroliga, donde antes de fijar la profundidad se mide el cuadre **por temporada** (NCAA aún no: la línea de tres cambió en 2019/20 el masculino y en 2021/22 el femenino, y las zonas anteriores no son comparables).

### Estado de las tandas

| Tanda | Qué | Estado |
|---|---|---|
| 0 | 2024 y 2025 (sénior, formación y Copa/Liga U) | cargada (#875, #900) |
| 1 | **2023 y 2022**, sénior y formación, sin Tercera | cargada (#876) |
| 2 | 2021 y 2020, sénior y formación, sin Tercera | **activada (18/11/2026, #876)**: el primer refresco la carga (cuenta con ≈ 80 min como la tanda 1: mira el tiempo, `web-data` y `talent-data` antes de la tanda 3) |
| 3 | **Tercera FEB 2025 y 2024** (una entrada por temporada, con todos los grupos) | **activada (19/11/2026, #876)**: el primer refresco la carga; mira el tiempo del run (tope 90 min; si lo roza, se parte) y que `talent-data` publique sus filas (`web-data` ya no la lleva, #991) |
| 4 | **Tercera FEB 2023 y 2022** | **activada (23/11/2026, #876)**: el primer refresco la carga (la 3 tardó ≈ 70 min; tope 90: si lo roza, se parte); mira el tiempo del run y que `talent-data` publique sus filas |
| 5 | Tercera FEB 2021 y 2020 | **activada (09/12/2026, #876)**, la última: el primer refresco la carga; mira el tiempo del run (tope 90 min) y que `talent-data` publique sus filas |

### Requisito de las tandas: colecciones cerradas (#924)

- **Requisito (#924)**: sin el estado de colecciones cerradas cada temporada antigua activa añadiría ≈ 150 colecciones y ≈ 9 min a *cada* refresco para siempre (la tanda 1 lo llevaría de 25 a ≈ 43 min).
- Con #924 una colección cerrada no se comprueba cada refresco y cada una cuesta 11 peticiones en vez de 27; **antes de integrar una tanda se lanza un refresco a mano y se mira que tarde pocos minutos**.
- Lo que queda de coste es restaurar y guardar el archivo, que crece con su tamaño; las temporadas anteriores a la actual y la previa se archivan «ligeras», sin jugada a jugada ([historia](evaluaciones/2026-11-27_historia-operations.md#colecciones-cerradas-medición-tras-924-13112026)).
- Después de integrar una tanda se mira el siguiente (las colecciones nuevas se cargan una vez y pasan a cerradas a los 14 días de su último partido).

### Cuándo integrar una tanda: no de viernes tarde a domingo

**No integrar una tanda de viernes tarde a domingo**: los fines de semana el refresco corre cada hora (sábado desde las 18:00) y una carga larga retrasaría las estadísticas de la jornada (el grupo de concurrencia serializa los runs). Empezar a primera hora del lunes.

## Rellenar `DERIVED` en partidos ya guardados: run_backfill_derived.py (#372)
- Los partidos que entran por el scrape (también el refresco del archivo) llevan `DERIVED` (posesiones exactas y rebotes/pérdidas validados) desde que se insertan.
- Los de FBCYL (`insert_fbcyl_match`, #373) también.
- **Fuentes externas (#1101)**: su refresco (`src/external/refresh.py`) guarda `DERIVED` en cada partido nuevo o cambiado y, en cada ejecución, en los archivados con jugada a jugada que no lo tienen o lo tienen de una versión anterior (`_derive_missing`, cuentan como `updated`); no hace falta `run_backfill_derived.py`. Un partido ligero (sin jugada a jugada) conserva el que tuviera; uno cuya jugada a jugada no se puede leer se reintenta en cada ejecución. La primera ejecución tras integrarlo rellena toda la temporada de golpe (más tiempo y un archivo algo mayor: `DERIVED` va en él, como en el de FEB).
- **Cada refresco (el de Atlas y el local, `run_refresh.py`) rellena también `DERIVED` de las colecciones que toca** (#630; un fallo ahí nunca convierte el refresco en error) y **el workflow *Atlas refresh* lo vuelve a pasar a toda la base** (último paso, tras cada scrape, aunque el refresco salga en rojo; #382): idempotente, solo toca los partidos sin la versión actual; recorre todas las colecciones de partidos, así que su coste crece con el tamaño de la base (hoy despreciable; si llegara a pesar, indexar `DERIVED.v`).
- A mano, para los guardados antes o si sube `DERIVED_VERSION`: `python run_backfill_derived.py [--collection NOMBRE]` (idempotente; solo añade el campo; deshacer: `updateMany({}, {$unset: {DERIVED: ""}})`).
- Versiones de `DERIVED_VERSION`:
  - v2 en #352: puntos por origen;
  - v3 en #353: periodos;
  - v4 en #354 y #355: situaciones y tiempos muertos;
  - v5 en #390: fiabilidad por impacto;
  - v6 en #398: contraataque estimado (**sin la v5 los cuatro endpoints salen vacíos y sin la v6 `points-by-origin`**).
- **Hasta rellenarlos `/possessions/{collection}/points-by-origin`, `/by-period`, `/situations` y `/timeouts` salen vacíos** (Atlas se rellena solo en el siguiente *Atlas refresh*).
- Contra Atlas: define `MONGODB_CONNECTION_STRING` en la sesión (PowerShell: `$env:MONGODB_CONNECTION_STRING = '…'`, comillas simples; usuario y contraseña con caracteres especiales codificados con `urllib.parse.quote_plus`; sin la variable usa `db_credentials.txt`, o sea la BD local).
- Sin `DERIVED` los pipelines usan el respaldo del boxscore.
- Alternativa si se vacía una colección: el workflow *Atlas refresh* (*Run workflow*) la recrea desde FEB con `DERIVED`.

## Colecciones `HISTORICAL` y `ELASTICITIES` (retiradas, #853)
Eran las del predictivo antiguo (filas por equipo y partido ingeridas con `POST /historical/ingest`, y los modelos entrenados). El código que las leía y las escribía se borró y la ingesta ya no existe (#724); **no hace falta ningún paso**. Si una base antigua aún las tiene, se pueden borrar a mano y no estorban: `CollectionService` las ignora al listar colecciones de partidos (`_SKIP_NAMES`). Las posesiones de cada partido viven en `DERIVED` (ver *Backfill de DERIVED*).

## Evaluar las reglas de alerta (rule-evaluation.yml)
- *Actions → Rule evaluation → Run workflow* con la colección de la competición (`team` y `min_prior_games` son opcionales).
- Lee **del archivo** (#724, paso 4: la acción compartida `.github/actions/restore-archive` restaura solo esa colección y sus metadatos en un Mongo efímero, solo lectura), reproduce todos los partidos como en directo desde los dos equipos y usa las grabaciones de `tests/recordings/` en lugar del feed simulado de su partido.
- El informe sale en el *Summary* y en el artefacto `rule-evaluation` (30 días): `report.md`, `evaluation.json`, `alerts.jsonl`.
- Detalle: [LIVE.md](LIVE.md) y [LIVE_RULES_CANDIDATES.md](LIVE_RULES_CANDIDATES.md).

## Refrescar el archivo sin Atlas (archive-refresh.yml, #724)
El workflow *Archive refresh* trae los partidos al día **sin Atlas** y es **el único que escribe el archivo privado**.
- **Cuándo corre**: 3 veces al día (05:30, 13:30 y 21:30 UTC), **cada hora el fin de semana** y a mano.
  - Ventana del fin de semana (feedback de la 0.5.2): del sábado a las 18:00 al domingo a las 23:30 en Madrid, para tener antes las estadísticas de la jornada.
  - El cron de GitHub va en UTC: la ventana cubre el horario de invierno y el de verano (en verano empieza y acaba una hora antes de lo necesario) y deja fuera las horas de la línea diaria para no lanzar dos a la vez; lo comprueba `tests/test_archive_refresh_workflow.py`.
  - A mano (*Run workflow*, con `only` para una primera carga pesada: `tercera feb`, `lf2`…).
- **Qué hace**, en orden:
1. descarga el archivo de `<propietario>/basketlab-archive`;
2. lo restaura en un `mongod` efímero (contenedor de servicio `mongo:7`);
3. scrapea de FEB y de FBCYL lo que se jugó desde entonces (`run_refresh.py --config config/competitions.json`: las competiciones **activas** del catálogo, 3ª FEB con todos sus subgrupos; lo guardado se salta y los últimos días se revisan de nuevo, `recheck_days`);
4. rellena `DERIVED`;
5. guarda el archivo (`dump --no-shrink` y `push`: solo si cambió, un único commit y las últimas 10 versiones como etiquetas `archive-<fecha>-<sha>`).

### Partido «en juego» que FEB nunca cierra: STALE_AFTER (#724)

- **Un partido «en juego» que FEB nunca cierra** (#724): el scrape salta los partidos con estado distinto de terminado (guardar uno a medias bloquearía el definitivo), pero un partido **no puede estar en juego 8 horas después de empezar**: pasadas 8 horas desde su inicio (`STALE_AFTER`) y con **los cuatro cuartos rellenos** en su marcador (`HEADER.QUARTERS.QUARTER`: `scoreA` y `scoreB` numéricos en al menos cuatro cuartos; una prórroga añade, nunca quita) se da por terminado y se guarda tal como FEB lo muestra, y un refresco de los últimos días lo sustituye si FEB lo corrige.
- Un scrape que informa de un problema (una competición falló o aún faltan partidos jugados) **no impide guardar** —los partidos nuevos valen la pena— pero deja el run **en rojo**, con el resumen.
- Necesita el secreto `ARCHIVE_DEPLOY_KEY` (clave de despliegue con escritura en el archivo).
- Dura unos minutos; el límite del job es de 90 min por una primera carga pesada (≈ 0,5 s por partido).
- Dos ejecuciones nunca corren a la vez ni se cancelan.
- **Por qué separado de la publicación**: `web-data` tarda de 45 a 60 min y el archivo se guarda con un commit forzado que sustituye al último, así que no puede tener un segundo escritor; y un refresco que espera detrás de una publicación larga es un refresco que se retrasa.
- Para traer partidos nuevos a mano: lanzar *Archive refresh* (publica después `web-data` solo).

### Partidos sin datos en FEB: forgive_no_data (#902, #950)

- **Partidos sin datos en FEB (#902)**: el run sale en rojo si una competición falla o si faltan partidos jugados del calendario;
  - un partido que FEB lista pero cuyo boxscore responde 404 (típico de los campeonatos de formación: no jugado o sin acta) **deja de contar como falta** cuando el scrape lo pidió y recibió «No data for match» **y** o bien el calendario lo lista con **resultado de incomparecencia (0-2 o 2-0**: no se puede acabar así un partido de baloncesto, y esos no tienen fecha) o bien lo data hace **más de 7 días** (el calendario enseña un partido jugado con su marcador y sin fecha, así que la fecha es la de su jornada: el último partido de esa jornada que tenemos, #950);
  - un partido reciente, sin fecha y con un resultado normal, o que falta por otro motivo, sigue en rojo y pasa a una línea informativa «Sin datos en FEB» del resumen.
- Se sigue pidiendo en cada refresco, así que si FEB lo publica más tarde entra solo (`competition_refresh.forgive_no_data`).
### Límite de tiempo del scrape: run_refresh.py --max-minutes 70 (#1067)

- **Límite de tiempo del scrape (#1067, 23/11/2026)**: el job se corta a los 90 minutos y un job cancelado **no guarda** (`!cancelled()`): por eso `run_refresh.py --max-minutes 70` (el workflow lo pasa) mira el reloj **antes de empezar cada competición**, nunca a mitad de una, y al llegar al límite deja el resto como **aplazado**: no es un error (el run no sale en rojo por eso), el resumen lista «Aplazadas por tiempo» y el siguiente refresco las retoma sin repetir lo guardado (las ya completas cuestan segundos).
- **FEB limita el ritmo (429, #1280)**: el cliente web (`web_client`) espera y reintenta un 429 (hasta 4 intentos; la espera es el `Retry-After` de la FEB en segundos con tope de 60 s o, sin él, 5, 10 y 20 s) y la espera es **del host**: mientras la FEB pide frenar, ninguna petición del proceso va a ella (el refresco pide desde varios hilos). Un 429 que no se va tras los intentos es una respuesta de la FEB y no un cambio de la página: aplaza la competición como un 5xx (`answered_by_the_server`, `FebServerError`), con el mismo contador de refrescos. Antes no se esperaba ni se reintentaba: el refresco programado del 02, 03 y 04/12/2026 salió rojo con 205 de ellos en una ejecución (97 competiciones con «FEB no lista grupos»). **Ritmo adaptativo (#1291)**: tras un 429 el servidor tiene una distancia mínima entre peticiones (1 s, se duplica con cada 429 hasta 10 s y se acorta con cada respuesta buena hasta desaparecer; sin 429 no hay ninguna) y el hueco se reserva, así que los hilos que piden a la vez también se espacian; al despertar de su espera cada hilo vuelve a mirar si otro recibió entretanto un 429 que alarga la espera y, si es así, toma un hueco nuevo en vez de salir en mitad de ella. **Toda petición a la FEB pasa por ese mismo ritmo (`web_client.paced`)**: también la página de cada partido que da el token (`TokenManager`, que usaba su propia sesión y registró «Failed to fetch token … 429» sin esperar ni reintentar en el refresco rojo del 06/12/2026, 40 min) y los calendarios que lee `Web data` con 8 hilos (`schedule_client.http_calendar`, un `requests.get` sin más); quedan fuera, y sin tocar, las peticiones que no son del refresco ni de `Web data` (el grabador, la trayectoria de un jugador y la ficha de jugador). Cada espera queda en el registro (`[WebClient] … asks to slow down (429)`) y el **resumen del refresco** lleva la sección «El servidor pidió frenar (429)» con cuántas veces y cuántos segundos de espera en total (`web_client.rate_limit_markdown`). Medido el 04/12/2026 con una ejecución a mano tras el primer arreglo: verde pero **74 minutos** (lo normal son 5) y 11 peticiones aún en 429 tras los 4 intentos; las ejecuciones rojas del 03 y 04/12 **no coincidieron con ningún otro flujo que hable con la FEB** (las verdes sí), así que el límite es de la FEB y no de nuestra concurrencia. GitHub conserva como mucho **una ejecución pendiente por grupo** de concurrencia (cancela las pendientes más antiguas): un refresco lento los fines de semana pierde frecuencia, no acumula cola.
- **FEB caída (5xx, #1146)**: el cliente web reintenta un 5xx igual que un timeout (3 intentos, 1-4 s) y, si sigue, falla con su propio error (antes un 500 no se reintentaba y, en la 3.ª parte, la excepción de `tenacity` escapaba). Si el 5xx impide **descubrir** una competición (`FebServerError`: «Failed to select group/season», página del año), esa competición queda **aplazada** (`reason: feb_unavailable`): no es un error, el resumen la lista en «Aplazadas porque la FEB no responde» con el número de refrescos seguidos y el siguiente refresco la vuelve a pedir. Los refrescos seguidos se cuentan en el estado de refresco de sus colecciones guardadas (`feb_down: {runs, first, last}`, solo días) y a los `MAX_OUTAGE_RUNS` = 6 (≈ 3 días) pasa a **error** («La FEB no responde desde hace N refrescos»): una FEB caída de verdad se ve. Un refresco que sí pregunta limpia el contador; un fallo que no es del servidor (la página cambió) sigue siendo error. Sin colección guardada no hay dónde contar y es error como siempre.
- El paso lleva además un tope propio de 80 minutos por si una competición se cuelga, y quedan ≈ 17 minutos del job para guardar (medido en la carga de Tercera 2023 y 2022: 98 s en restaurar y 267 s en guardar; **cuando el archivo crezca hay que revisar ese margen**).
- Por eso una tanda mayor que el límite ya no se parte a mano: se completa en varios refrescos.
- Pendiente de comprobar en una ejecución real que el tope de 80 minutos del paso deja correr el guardado.

## Coste del refresco y qué recuerda entre ejecuciones (#924)
Coste del refresco ([historia](evaluaciones/2026-11-27_historia-operations.md#coste-del-refresco-medición-del-13112026-924)): **el coste es lineal en las colecciones activas, no en los partidos**. Cada temporada antigua activa añade ≈ 150 colecciones (2024: 142, 2025: 155), así que sin lo que sigue las tandas del histórico (#876) habrían hecho inviable el refresco horario del fin de semana.

### Colecciones cerradas (`refresh` en `COLLECTION_META`, `--force-check`)

- **Colecciones cerradas**: una colección **cuyo último partido tiene más de 14 días y que estaba al día en su última comprobación se comprueba cada 7 días, no en cada refresco** (no se descubren sus grupos, no se pide su calendario, ninguna petición).
  - **Sin ningún partido guardado (#1392)**: se cierra igual si es de una **temporada pasada** (van de septiembre a agosto), el calendario se ha podido leer y no queda nada que pedir: FEB no lista partidos o **todos** están «no disponibles». Son fases que nadie jugó y campeonatos de formación sin acta (62 de las 82 colecciones de FEB que comprobaba cada refresco; en el del 29/12/2026 se habrían cerrado 59). Las de la temporada en curso se comprueban siempre. Sin medir: el tiempo que ahorra.
  - La temporada en curso y lo que tiene partidos recientes o pendientes se comprueba siempre; un fallo de red, un calendario ilegible o un partido que falta nunca cierran una colección.
  - Si **todas** las fases de una competición están cerradas, ni siquiera se descubren los grupos en FEB (una fase nueva aparece al acabar la semana). `refresh` en `COLLECTION_META` guarda `{checked, last_game, empty, failed, rechecked}` **en días y franjas de medio día (#1145), nunca en horas** (una hora cambiaría el archivo en cada refresco) y en orden fijo; viaja en el archivo. `--force-check` (o el *input* `force` del workflow) comprueba las cerradas también.
### Partidos que fallan: «no disponibles» tras 6 fallos en 3 días

- **Partidos que fallan**: se piden en cada refresco hasta que han fallado **6 veces a lo largo de al menos 3 días** (#1021); entonces pasan a **«no disponibles»**, dejan de pedirse y dejan de contar como un hueco o como error (se listan aparte en el resumen) y se vuelven a pedir **una vez al mes**; si llegan, se guardan y se olvida su historial. Vale para FEB («No data») y para FBCYL (el servidor de `msstats` contesta 500 para algunos partidos). El perdón por incomparecencia o por más de una semana (#902) sigue como estaba.
  - Si la revisión mensual vuelve a fallar, el partido sigue «no disponible» (ni hueco, ni error, ni run en rojo) y se pide otra vez un mes después (#1390).
  - Solo cuenta lo que no ha llegado: un partido **guardado** cuya revisión de los últimos días falla es un error del resumen y nada más.
  - «Nuevos guardados» en el resumen son los partidos que ese refresco guardó: ni los apartados ni los corregidos.
### Menos peticiones por colección: URL canónica de FEB (`HTTPS_HOSTS`)

- **Menos peticiones por colección**: FEB redirige `calendario.aspx?g=&t=&nm=`, `resultados.aspx?…` y `Series.aspx?f=` a su dirección canónica **pasando por `http://`** (tres peticiones para una página); `WebClient` pide directamente `https://baloncestoenvivo.feb.es/calendario/<nm>/<g>/<t>` (y `resultados`, `series/<id>`), y sube a `https` los hosts conocidos (`HTTPS_HOSTS`).
  - Medido con una colección real: **de 27 a 11 peticiones y de 2,5 a 1,3 MB, sin redirecciones**.
  - Sin medir en el runner: el tiempo real (≈ proporcional a las peticiones).
  - Pendiente: las páginas de una competición se piden 10 veces entre sus grupos y la comprobación de frescura vuelve a pedir el calendario (6 peticiones, 0,8 MB); compartirlas dentro de un refresco tiene riesgo (el *viewstate* de ASP.NET) y se medirá antes.
### Menos peticiones y menos escritura: marcas por partido, pool y volcado selectivo (#1144, #1145)

- **Un partido reciente se vuelve a mirar como mucho cada 12 h (#1145, decisión del 03/12/2026)**: con `recheck_days`, todo partido guardado de los últimos días se descargaba de nuevo en cada refresco (uno del fin de semana ≈ 20 veces). Ahora `refresh` en `COLLECTION_META` guarda por partido la **franja de medio día** (`2026-10-29p`: el día y `a`/`p`, antes o después de las 12:00; `refresh_state.slot_of`) en que se revisó, y no se vuelve a pedir en esa franja. Una descarga que falla no marca el partido. Las marcas de más de 7 días se borran. El archivo cambia como mucho dos veces al día por esto (el estado sigue siendo en días y franjas, nunca en horas).
- **Los partidos por descargar se piden en un pool de 3 (#1145)**: cada partido son cuatro peticiones seguidas (token, box score, tiros y jugada a jugada); se descargan a la vez de tres en tres (`feb_match_ingest.FETCH_WORKERS`, `TokenManager` con candado) y se guardan **en orden** y en el hilo principal: un fallo es el error de ese partido y nada más.
- **El guardado vuelca solo lo tocado (#1144)**: `run_refresh.py --touched touched.json` y `run_backfill_derived.py --touched touched.json` escriben las colecciones en las que guardaron o corrigieron partidos (o rellenaron `DERIVED`), y `run_archive.py dump --touched touched.json` solo serializa y comprime esas, más las que el archivo aún no tiene y las que cambian de ligera a completa o al revés. Las comprobaciones (`--no-shrink`), los metadatos y la limpieza de lo que ya no existe son las de un volcado entero y el resultado es el mismo. **Sin el fichero** (un run cortado que no llegó a escribirlo) **se vuelca todo**.
- **Se queda como está**: `web-data` sigue restaurando todo el archivo. Restaurar solo las 2 temporadas que publica cambiaría datos: las semillas de los ratings (`season_seeds`: arrastre del año anterior y medias por tipo de cambio de categoría de **todo** el histórico) leen las temporadas anteriores.
- **La doble lectura del calendario no se comparte (#1248, medido el 03/12/2026)**: tras descubrir los partidos de una competición, la comprobación de frescura vuelve a leer su calendario (`DataFreshnessService.check`). **Medido contra la FEB** (LF Endesa, Primera, Segunda y los grupos de Tercera): esa segunda lectura son **1 petición y ≈ 0,4 s** por competición con un solo grupo y **2 peticiones (un GET y un POST) y ≈ 0,6 s** en las de varios grupos, frente a las 2-5 peticiones y 0,5-0,9 s del descubrimiento. En el refresco del 01/12 (83 competiciones comparadas con el calendario, scrape de 338 s) serían ≈ 40 s y ≈ 100 peticiones por refresco, sobre todo en las de varios grupos, donde el POST de grupo no se puede compartir sin el riesgo del *viewstate* de ASP.NET. No se comparte: el ahorro es pequeño frente a los 113 s de restaurar y a lo que ya quitaron las marcas por partido y el volcado selectivo (#1144, #1145) y el riesgo es de datos de un grupo en otro. Si el scrape vuelve a pasar de unos 3 minutos sin partidos nuevos, se reconsidera con una caché de GET por URL canónica dentro del refresco (sin tocar los POST).

### Refrescos parciales: `--season` y `--league`

- **Refrescos parciales**: además de `only` (competiciones), el workflow y `run_refresh.py` aceptan `--season` (el año en que empieza, varios separados por comas) y `--league` (`feb` o `fbcyl`; FBCYL no se podía elegir porque se llama por el texto de cada grupo). Cada temporada pedida debe tener alguna entrada con los demás filtros; si no, error con su nombre. Un refresco parcial paga igualmente restaurar y guardar el archivo (≈ 2 min) y lanza los workflows encadenados.

## Purgar una competición del archivo (archive-purge.yml, #724)
- Pausar una competición (`"active": false`) o quitar su entrada **no borra datos**, y el refresco se niega a reducir el archivo (`--no-shrink`); **la purga es la única orden que borra**, y es deliberada.
- *Actions → Archive purge → Run workflow*, **en dos pasos**:
1. **Ensayo**: `competition` (la etiqueta del catálogo, p. ej. `PRIMERA FEB`; un grupo de FBCYL, la suya, `1ª FASE-GRUPO A-1` con `league` = `fbcyl`), `season` (`2024/2025`; FBCYL, `2026`) y **`confirm` vacío**.
   - El resumen lista las colecciones, los partidos y el tamaño que borraría y no guarda nada.
2. **Borrado**: repetirlo con `confirm` = la competición y la temporada **escritas exactamente** (`PRIMERA FEB 2024/2025`): cualquier otra cosa falla sin tocar nada.
- Reglas: una competición **activa** en el catálogo se rechaza (pausarla primero y dejar correr un refresco; si no, el siguiente la traería de vuelta); se borran todas las fases y grupos de esa competición y temporada (por el nombre de la colección: `COMPETICION_TEMPORADA_`, sin confundir `LF` con `LF CHALLENGE`), sus ficheros del archivo y sus metadatos (`COLLECTION_META`); no toca ninguna base de datos ni Atlas.
- El guardado deja las **últimas 10 versiones del archivo como etiquetas** (`archive-<fecha>-<sha>`): así se deshace un error (restaurar esa etiqueta).
- Comparte grupo de concurrencia con *Archive refresh* (una purga espera a un refresco y al revés) y *web-data* corre después y **retira lo purgado de la publicación** (es incremental: sin cambios es rápido).
- En local: `python run_archive.py purge --dir DIR --competition … --season … [--league fbcyl] [--confirm "…"]` sobre un archivo descargado con `pull`.

## Publicar los datos de la web (web-data.yml)
- **Archivo externo (#1101)**: el paso «Download the external archive» clona `basketlab-archive-ext` con la acción `.github/actions/clone-archive-ext` (secreto `ARCHIVE_EXT_DEPLOY_KEY`, `required: "false"`) y `run_web_data.py --ext archive-ext` da al scouting individual la altura más alta de todas las fuentes. Si no se puede clonar solo avisa: la publicación sale con lo que dicen las páginas de FEB.
Tras cada refresco del archivo (*Archive refresh*, arriba), `web-data.yml` ejecuta `run_web_data.py` y publica en la rama `web-data` el manifiesto, las filas del contrato y los informes de equipo, sellados por alcance (ver [ARCHITECTURE.md](ARCHITECTURE.md), `src/local_data/web_data`; decisión de alojamiento en [la evaluación de #640](evaluaciones/2026-10-29_alojamiento-artefactos-640.md)). Parte de la rama anterior (para que lo que no cambió conserve sus bytes) y la reescribe con un único commit, **solo si algo cambió**.

### Imágenes del DOCX (#717)

**Imágenes del DOCX (#717)**: la publicación tiene el escudo y las fotos de los equipos de las competiciones de la temporada más reciente y solo baja las nuevas (un jugador o una URL nuevos) o las que cambiaron de tamaño; `--no-images` en `run_web_data.py` las omite.

- **Almacén de imágenes `web-media` (#1273)**: `web-data` y `web-data-ext` construyen con `--media web-media` (la rama clonada por `clone-web-media`; la primera vez, vacía) y empujan lo nuevo con `push-web-media` antes que sus datos: un commit normal, nunca forzado, con hasta 5 reintentos sobre lo que empujó otro flujo (los ficheros no cambian y cada flujo tiene su índice, así que no hay nada que fusionar). Un fallo al empujar las imágenes para la publicación de los datos (sus referencias apuntarían a imágenes que no están). Medido el 04/12/2026 antes del almacén: `web-data` 670 ficheros de imágenes, 38,5 MB sellados, 4.907 imágenes de las que 3.810 distintas (22,3 MB en bruto); `web-data-ext` 4,0 MB y 436 imágenes (334 distintas, casi todas fotos de FEB ya en `web-data`); ≈ 5,9 KB por foto reducida. La rama solo crece entre limpiezas (#1275, siguiente punto). Como las demás ramas de datos, lleva `frontend/vercel.json` con los despliegues apagados (`MediaStore.save_index`, #1277): sin él, Vercel intentaba desplegarla en cada envío.
- **Limpieza de `web-media` (#1275)**: `web-media-gc.yml` corre **los domingos a las 04:00 UTC** (y a mano) y borra de `m/` las imágenes que ningún índice nombra y llevan **7 días** sin nombrarse (`run_media_gc.py`, `src/local_data/media_gc.py`): un flujo sube sus imágenes antes que sus datos y una página ya abierta puede seguir leyendo datos antiguos que citan una imagen que el índice nuevo ya no usa. El día en que se vio cada candidata por primera vez va en `index/gc.json`, dentro de la rama. **No corre mientras haya una publicación** (`web-data`, `web-data-ext` o `talent-data` en curso o en cola, `scripts/publications_busy.sh`: espera hasta 25 minutos y, si sigue, se deja para la semana siguiente) y **vuelve a preguntarlo en el mismo paso del push, segundos antes**: una publicación que arrancara después tarda minutos en clonar la rama y la encuentra ya limpia. No comparte grupo de concurrencia con ellas (GitHub descarta las ejecuciones pendientes de un grupo y se perdería una publicación) y tiene el suyo. Si borró algo, **reemplaza la rama por un solo commit** con `--force-with-lease` sobre el `HEAD` que clonó (sin ello las imágenes borradas seguirían en el historial de git y la rama no encogería): si una publicación empujó mientras tanto, no pisa nada, el run sale rojo y se reintenta el domingo siguiente. Guardas: sin ningún índice o con uno ilegible no borra nada (código de salida 2, el paso se detiene gracias a `pipefail`). Si no borró nada, empuja solo el recuento con `push-web-media`. El resumen del run dice cuántas borró y los MB antes y después; a mano: *Actions → Web media cleaning → Run workflow*.
- **Medido tras la primera publicación con el almacén (04/12/2026)**: `web-media` 15.603 imágenes, **109,6 MB** (3.819 de `web-data`, que pasaron desde la copia de la publicación anterior, y 11.919 de `web-data-ext`: 10.515 de ESPN, 1.095 de FIBA y 309 de FEB; las fotos de ESPN, ≈ 7,3 KB de media, pesan más de lo estimado); los ficheros de imágenes de `web-data` pasaron de 38,5 a **1,6 MB** (solo referencias) y la rama de 199 a 161,7 MB; Web data tardó 10,5 min y Web data ext ≈ 7 min.
- **Cobertura de la biografía (#1314)**: `run_talent_data.py ... --coverage cobertura.json` escribe, sin publicarlo, el porcentaje de filas (y de minutos) que dicen posición, altura, nacimiento y nacionalidad por competición y temporada, y las 100 personas con más minutos a las que aún les falta algún campo (la lista de trabajo para `decisions/bio.json`, #1027). Se calcula sobre las filas que se publican y corre **con la publicación** (necesita su Mongo y sus claves; no relee nada más); ordenado y sin marcas de tiempo. **Fotos (solo las externas, decisión del 11/12/2026 de #1314)**: con `--media` el informe lleva `photos`: cuántas personas deberían tener una foto externa (la fuente más reciente no es FEB), cuántas están publicadas y de quién no se pudo bajar ninguna URL candidata (ordenado por minutos); sin `--media` no hay sección. La foto de FEB no se mide: se sirve por id y no se sabe si existe sin una petición.
  - **Revisar posición (#1316, decisión del 11/12/2026)**: el informe lleva `position_review`, una **lista interna** para el staff (nunca se enseña a un club): las personas cuya posición declarada está a **2 o más pasos** de la escala Base–Escolta–Alero–Ala-pívot–Pívot de donde las pone su rol (rebotes, tapones y tiros de dos frente a asistencias y triples; ajuste lineal sobre toda la publicación, sin lista por debajo de 200 filas). Con los datos publicados el 11/12/2026: 8.648 filas juzgables, 43 personas (19 con su última temporada en 2026); a 2 pasos, el 40 % sigue marcado la temporada siguiente frente al 2,5 % de cualquiera. Un paso es la variedad de perfiles y no dispara. Se corrige, si procede, con `decisions/bio.json` (la posición decidida por el staff sale de la lista).
- `talent-data` también escribe en el almacén (#1274): `run_talent_data.py --media web-media` y los mismos pasos `clone-web-media` / `push-web-media` antes de sus datos; publica solo las fotos de las personas cuya fuente más reciente no es FEB (pocas: quien ya no tiene plantilla de FEB y juega en FIBA o ACB).
- **Fotos de las fuentes externas (#1232)**: en `web-data-ext`, solo en las competiciones de la temporada más reciente de cada fuente (decisión del 04/12/2026: ≈ 12.000 fotos de NCAA y FIBA, ≈ 70 MB en el almacén); una foto que no está (404) se recuerda y no se vuelve a pedir hasta el día semanal de su equipo.
- **Cuándo pregunta (#1135)**: el tamaño de cada imagen (un HEAD) se pregunta **el día semanal de su equipo** (`reread_today`, el mismo de las páginas de jugadores) **o cuando cambia su plantilla**, no en cada run: ≈ 85 % menos de peticiones a la FEB.
- Las peticiones de todos los equipos de una competición van a **un único pool** de ocho hilos.
- Un servidor que da **10 errores seguidos** (5xx o sin respuesta) no se vuelve a preguntar en ese run (`images_source.BREAK_AFTER`). Un 404 de una imagen que no existe es una respuesta: no cuenta para el corte.
- Si la FEB no dice el tamaño, se **conserva** la imagen publicada; antes se perdía hasta que la FEB volvía.

### Alta y baja de jugadores FEB (#1082, #1085)

- **Alta y baja (#1082)**: la ficha del jugador de FEB se lee **la primera vez que se ve al jugador y después una vez por semana por equipo** (#1085; la identidad se raspa una vez, pero una baja llega después): ≈ 300 peticiones por competición, ocho a la vez, repartidas en siete días (el día de cada equipo sale de su id, sin estado, y solo cambian ese día los ficheros de ese equipo); un fichaje se lee en cuanto aparece, aunque no sea el día de su equipo, y una baja nueva tarda como mucho una semana en ocultarse (decisión del 25/11/2026: no se gestionan tantas altas y bajas).
- El payload de cada jugador lleva `alta` y `baja` (`aaaa-mm-dd`) de su línea de ese equipo, y una ficha que no se puede leer conserva lo publicado antes (nunca inventa una baja).

### Calendario publicado: calendar/ (#842)

**Calendario (#842)**: cada publicación lee el calendario de las competiciones de la temporada más reciente (FEB: la página del grupo; FBCYL: la API del ESB; desde #1137, ocho a la vez: unos 10 s en vez de un minuto) y publica `calendar/`, **sin caché** porque cambia sin que haya un partido nuevo; si la federación no responde o cambió su página, el log dice «calendar unavailable», **la publicación continúa** y conserva el calendario anterior (o ninguno), así que un fallo no para el refresco; `--no-calendar` lo omite. Antes de integrar un cambio del exportador, probarlo contra el archivo real con `--collection`.

### Caché de construcción: build-cache.json (#700, #783, #944, #945)

- **Una competición que no ha cambiado no se recalcula (#700)**: `build-cache.json` (hashes, junto al manifiesto) guarda por competición la huella de sus filas y cifras derivadas y **la versión del código de cada sección** (#783: el hash de los módulos que importa su exportador, leído del código fuente, más **las partes de `src/database` que ejecuta de verdad** a través del `handler` que recibe, #1138); con la misma huella y la misma versión de esa sección, esa sección reutiliza su fichero sellado.
- Un partido nuevo o corregido recalcula solo su competición; **un cambio de código recalcula solo las secciones que dependen de él**: añadir una sección nueva o tocar un exportador calcula solo esa, y tocar un pipeline o un mixin del repositorio recalcula solo las secciones que lo ejecutan (#1138: antes, cualquier fichero de `src/database` recalculaba las 4.290 tareas). Un servicio compartido sigue recalculando las que lo usan.
- **Partes del repositorio (#1138)**: `src.database`, su repositorio y `src.database.aggregation` son fachadas (`build_cache.FACADES`): su texto cuenta, pero lo que importan no. Cada sección declara en `SECTION_MODULES` (con `build_cache.HANDLER`, `REPOSITORY` y `GAMES`) lo que ejecuta detrás del `handler`, y `test_build_cache_trace.py` ejecuta cada sección sobre partidos reales FEB y FBCYL y falla nombrando el fichero que no declara. El scouting no se puede trazar (mongomock no tiene `$dateFromString`) y depende de todo `src/database`.
- Cada sección nueva se declara en `SECTION_MODULES` (`web_data.py`; un test falla si falta).
- **Lo que una versión no ve**: las reglas de `_section_payload` (cuándo una sección no tiene nada que publicar) y el sellado (`team_reports.seal_file`): si se cambian, subir `build_cache.EPOCH` fuerza el recálculo de todo.
- **Tampoco ve una corrección que cambie solo los tiros (#1247)**: la huella de una competición es el hash de sus filas y de sus cifras derivadas, y los dibujos de los tiros (`SHOTCHART`) no entran en ninguna de las dos, así que la sección `shots` y las zonas de los informes reutilizarían lo publicado. **Medido el 03/12/2026 sobre el archivo real** (10 versiones del 27/11 al 01/12, 18 colecciones de la temporada en curso con cambios, 2.246 comparaciones de un partido ya guardado): el `SHOTCHART` cambió en **1** partido y ese partido también cambió de boxscore (la corrección que sí ve la huella); en **0** cambió solo el dibujo. Con la ventana de revisión de 3 días la FEB corrige el partido entero o nada. No se añade un hash de tiros; si se detecta uno, subir `build_cache.EPOCH` recalcula todo.
- **Informes y scouting también (#1134)**: eran el 93 % del run (1.971 s), recalculados en las 429 competiciones. Los informes de equipo se rehacen solo si cambian los partidos de su competición o su código. El scouting, además, si cambia una copa o una liga de su temporada, o el catálogo (`config/competitions.json`, `config/package_publish.json`). Cerrar la beta lo vuelve a sellar todo. Los índices de informes se escriben después de todas las competiciones.
- El log dice cuánto cuesta cada sección, las filas, los informes, las imágenes y el scouting de cada competición, y cuáles se reutilizan («reused»); la primera pasada tras el cambio de formato de la memoria calcula todo una vez (`timeout-minutes: 240`: **#944**).
- **Desde #945**, dos cosas:
1. ajustar un umbral de las reglas live ya no recalcula nada (aquel cambio fue `close_remaining_s` en `live_core/config.py`, que entraba en todas las secciones a través de `four_factors`: el modelo del partido vive ahora en `four_factors_model` y un test impide que una sección vuelva a depender de `config.py` o de las reglas);
2. **todas las secciones que hay que calcular van a 4 procesos** (`run_web_data.py --workers 4` y, desde #1137, `run_web_data_ext.py --workers 4`; `local_data/parallel_sections`: cada uno con su conexión al Mongo efímero, y se sellan según llegan). Desde #1137 se leen antes las huellas de todas las competiciones (filas y cifras derivadas, baratas), así que también van en paralelo las secciones de las competiciones con partidos nuevos, no solo las de código cambiado. El log dice lo que costó cada una.
- Sin `--workers` (o con 1) todo va en serie, como antes. Borrar `build-cache.json` también fuerza el recálculo completo.

### Lo que cuesta cada publicación: build-stats.json (#1139)

- Las cuatro publicaciones (`web-data`, `web-data-ext`, `talent-data` y `live-packages`) miden igual (`src/local_data/build_stats`): segundos por sección y competición, secciones calculadas y reutilizadas, las 20 parejas más lentas y el tamaño publicado (ficheros y bytes, en total y por carpeta).
- Lo escriben en **`build-stats.json`**, junto al manifiesto de su rama, y como tabla en el **resumen del run** (`GITHUB_STEP_SUMMARY`): para saber qué ha costado un run, basta con abrirlo en Actions.
- El fichero cambia en cada run (los segundos): la comprobación «nada cambió» de `web-data.yml`, `web-data-ext.yml` y `talent-data.yml` lo excluye (`':(exclude)build-stats.json'`), así que un run en el que solo cambian las estadísticas no sube ningún commit y la rama conserva las del último run que publicó algo.

### El manifiesto en piezas: raíz y un manifiesto por competición (#1140)

- **Qué se publica**: `index.json` es una **raíz** pequeña (esquema 2: lo que las listas leen de cada competición y el fichero de su manifiesto) y cada competición tiene el suyo en `competitions/` (en claro, con el hash en el nombre; su entrada de filas, sus secciones y el índice de sus informes). Antes, `index.json` pesaba 3,1 MB (1,6 MB de claves envueltas en base64 que no comprimen) y toda sesión lo bajaba primero.
- **Compatibilidad**: la web entiende el esquema 2 y el 1, así que da igual el orden en que se despliegan la web y los datos. La primera publicación tras integrar parte de la anterior en esquema 1 sin volver a sellar nada (`split_manifest.read_logical`); solo cambian `index.json` y los manifiestos nuevos.
- **Si algo falla**: un manifiesto de competición que ya no existe (la publicación avanzó con la página abierta) hace releer la raíz una vez; después, «los datos han cambiado: recarga la página».
- Los scripts que leen una publicación (`scripts/web_data_dump.py`) usan `split_manifest.logical_from`.
- **Qué recalcula un cambio (#1256)**: lo que solo **escribe** la publicación (`contract`, `split_manifest`, `web_data`, `report_index`, `archive_freshness`, `parallel_sections`) no está en el cierre de imports de ninguna sección ni de los informes, así que tocarlo no recalcula IN/OUT (1.055 s de 1.250 en las 429 competiciones) ni los informes; lo vigila `test_build_cache_trace.py`. `publication.py` (tres ayudantes, sin cambios desde #1165) y `build_stats.py` (lo importa el punto de entrada de los paquetes live) sí están, y son estables.

### Frescura del archivo de FEB y FBCYL en el manifiesto (#1147)

- **Qué dice**: `sources` del manifiesto de `web-data` lleva una entrada `feb` y otra `fbcyl` (`{source, state, ok, last_ok?, finished}`), con la misma forma que las de las fuentes externas (`web-data-ext`) pero sin cuentas de partidos: el último intento (`finished`) y cuándo funcionó por última vez (`last_ok`). La web reutiliza su aviso («Datos de FEB del 02/12: la última actualización falló.», o la fecha si el último dato bueno tiene más de 36 h).
- **De dónde sale**: del archivo no, para no hacer un commit en cada refresco. Se leen las ejecuciones de `archive-refresh.yml` con la API de GitHub (`src/local_data/archive_freshness`, `run_web_data.py --archive-freshness`, `GITHUB_TOKEN` y `actions: read` en `web-data.yml`): el último run que acabó (éxito o fallo) es el intento y el último que **guardó el archivo** es el dato bueno; uno cancelado, en curso o de un pull request no cuenta. Un run que sale en rojo solo por el último paso («Fail the run if the scrape reported a problem»: una competición con un hueco) **sí guardó** los partidos nuevos, así que cuenta como dato fresco (#1253): de un run rojo se mira, con la API de jobs, si su paso «Save the archive» salió bien (uno que sale bien no se mira; si los pasos no se pueden leer, cuenta como fallado). FEB y FBCYL comparten el run, así que comparten estado.
- **Si no se puede leer** (sin token, API caída), no se publica ninguna entrada y la web no dice nada: nunca para una publicación.
- **Un hueco en una competición ya no avisa en todas las páginas de FEB (#1253)**: se ve en el resumen del run, no como «la última actualización falló». Sí avisa un run que falla antes de guardar (la restauración, el volcado) o que no llega a ejecutarse en más de 36 h.
- **Talent también (#1251)**: el manifiesto de `talent-data` lleva el mismo `sources` (FEB y FBCYL, de las ejecuciones de `archive-refresh.yml`, con `run_talent_data.py --archive-freshness`, `GITHUB_TOKEN` y `actions: read` en `talent-data.yml`) y la app de Talent lo dice bajo la cabecera, una vez para las fuentes en el mismo estado («Datos de FEB y FBCYL del 01/12: la última actualización falló.»). Si la publicación de Talent deja de ejecutarse, el manifiesto conserva las fechas viejas y el aviso sale pasadas 36 h. Cada refresco del archivo cambia `finished`, así que el manifiesto cambia aunque no cambien los datos (la rama es un único commit sin historia).

### Secretos, clave abierta y lectura desde la web (#639)

- Secretos: `ARCHIVE_DEPLOY_KEY` y `PACKAGE_MASTER_KEY` (o `PACKAGE_PASSWORD`, ≥ 8 caracteres; los mismos de los paquetes live).
- Sin el secreto el run falla (código 2).
- **Mientras dure la beta** se envuelve también para el alcance `abierto` y el manifiesto publica su clave; cerrarla es `--closed` (y se corta rotando el alcance, como en los paquetes).
- **Lo lee la web (#639)**: el *Informe de equipo* se abre en el navegador desde `raw.githubusercontent.com` (CORS abierto), sin servidor; `VITE_DATA_BASE` (Vercel) cambia el anfitrión.
- Mientras la beta esté abierta usa la clave abierta del manifiesto, sin pedir nada.
- Con `--closed` la página pide una **invitación**: el enlace `https://<web>/#invite=bl1.<clave>` (la misma `bl1.…` que genera `src.live_prep.invite`) la guarda en ese navegador y la quita de la dirección.
- Una clave de club abre el análisis de su equipo y el scouting de todos; la de la competición, todo lo de ella.
- No hay revocación: el corte es rotar el alcance y republicar.

## Publicar Talent: talent-data.yml y talent-rosters.yml (#878, #905)

### talent-data.yml: rama talent-data (#878)

- **Publicación de Talent (`talent-data.yml`, #878)**: rama propia `talent-data` (raw de GitHub) con un fichero sellado por competición y temporada (una fila por jugador, temporada, competición y equipo) y su `index.json`; sellado con `TALENT_MASTER_KEY` (secreto; sin ella, o con menos de 32 caracteres, el run falla con código 2) para el alcance de la publicación, que abren los clubes con acceso ([quién puede leer](#talent_master_key-quién-puede-leer-los-datos-1375)), y, durante la beta, también para `abierto` (la clave abierta va en el manifiesto; `--closed` la quita, como en `web-data`). El almacén de imágenes que comparte con Analytics sigue con `PACKAGE_MASTER_KEY`. **Filas externas (#1330):** con `--ext`, el run restaura también `fiba/` y `ncaa/` del archivo externo (sin los partidos no fiables) y publica sus competiciones; el run crece con las colecciones NCAA (dos temporadas en curso): vigilar su duración y el tamaño de `talent-data`.
- Corre tras cada *Archive refresh* o *Archive purge* (aunque sea rojo; si se cancela, no), al integrar un cambio de `src/`, `run_talent_data.py`, `config/competitions.json` o el propio workflow (ahí está `--closed`), cuando cambian los clubes con acceso (lo lanza `talent-staff-data.yml`) y a mano; **grupo de concurrencia propio**, así que no espera a `web-data` ni la retrasa.
- Restaura el archivo con `ARCHIVE_DEPLOY_KEY` (solo lectura) y **lee las plantillas y las fichas** de las carpetas `rosters/` y `players/` del repositorio privado `basketlab-archive-ext` con **`ARCHIVE_EXT_DEPLOY_KEY`** (clave de despliegue de lectura y escritura; aquí solo se lee: el único escritor de las dos es el barrido, #905, #1412).
- Mientras ese repositorio esté vacío se publica sin biografía (sin fecha de nacimiento, altura ni posición) y el run sale en verde.
- Un fichero de plantillas o de fichas ilegible o de otro formato **rompe el run** (publicar a todos sin fecha de nacimiento sin que nadie lo note es peor), y solo se publica si el build salió bien.
- Timeout de 120 min; lo caro es exportar cada colección y la salida es determinista (un run sin partidos nuevos no reescribe nada); una caché por competición, como la de `web-data`, es el siguiente paso si se alarga.
- **La rama lleva `frontend/vercel.json` con `deploymentEnabled: false`** (la misma guarda que `web-data`): Vercel construye todas las ramas del repositorio y `talent-data` no es un proyecto, así que sin esa carpeta los dos proyectos fallaban con «The specified Root Directory "frontend" does not exist» (visto tras integrar #906).

### talent-rosters.yml: barrido diario de plantillas (#905)

- **Barrido diario de plantillas (`talent-rosters.yml`, #905)**: cada día a las 07:00 UTC (y a mano, con `seasons`, `budget` y `players`) pide a FEB la plantilla de los equipos de los partidos del archivo (nombre completo, nacimiento, altura, posición, nacionalidad, formación) y la deja en `rosters/<temporada>.json` de **`basketlab-archive-ext`**, donde es el **único escritor**; commits normales (el historial dice quién estaba en qué plantilla y cuándo) y solo si algo cambió.
- **La temporada en curso** (la última de los partidos) **se barre entera cada día**; **las cerradas una sola vez**, de la más nueva a la más antigua y con un presupuesto de **1.500 equipos por run** (más de una hora a 1,5 s por equipo): la carga inicial de varias temporadas son miles de peticiones y se completa en varios días sin pedir nada dos veces; el presupuesto no cuenta la temporada en curso (si la contara, el atraso nunca avanzaría).
- Un equipo que FEB no responde no se marca como barrido y se vuelve a pedir; el run sale **rojo solo si no responde ninguno** (FEB caído o la página cambió), y lo que sí respondió se guarda igualmente.
- **Fichas de quien no está en ninguna plantilla (#1412)**: detrás de las plantillas, `run_player_sweep.py` pide a FEB la ficha de cada jugador de las actas que no está en ninguna y la deja en `players/<temporada>.json`, en el mismo commit. Cada jugador se pide **una sola vez**, hasta `players` por run (1.500 por defecto, unos 40 minutos a 1,6 s por página). Sale en rojo si FEB deja de responder y lo leído se guarda. El registro es público: da recuentos, nunca ids.
  - **Primera carga** (unas 4.000 fichas, algo menos de dos horas; el trabajo tiene 240 minutos): `gh workflow run talent-rosters.yml -f players=5000`. Sin lanzarla a mano se completa sola en tres días; después solo quedan los ids nuevos.
- Lee el archivo principal solo para leer los ids de equipo (`ARCHIVE_DEPLOY_KEY`) y escribe con `ARCHIVE_EXT_DEPLOY_KEY`; su token no escribe en el repositorio. `Talent data` corre detrás, así que la biografía llega a las filas sin esperar al siguiente refresco.
- Comprobación tras el primer run: `rosters/2026.json` (o la temporada en curso) en el repositorio privado y filas con `birth` en `talent-data`.

Comprobación tras el primer run: `https://raw.githubusercontent.com/kanijoman/BasketLab/talent-data/index.json` y una competición con filas.

## Archivo privado, Mongo efímero y scouting publicado (#646, #638)

### Archivo privado y Mongo efímero (#646)

- **Archivo privado y Mongo efímero (#646).** (Desde #724 el archivo lleva también `COLLECTION_META`: el efímero ya no empieza sin metadatos y los paquetes y las fases de `groups: all` no dependen de que el scrape de FEB responda.) Con el secreto `ARCHIVE_DEPLOY_KEY` el job deja de leer Atlas: descarga el archivo del repositorio privado `<propietario>/basketlab-archive`, lo restaura en un `mongod` efímero (contenedor de servicio `mongo:7`) y construye la web desde ahí.
- **Ya no scrapea ni guarda el archivo** (#724): eso lo hace *Archive refresh*, que corre antes y es el único que lo escribe.
- Sin el secreto lee Atlas como antes (3ª FEB solo A-B).

### Scouting del rival publicado (#638)

- **Scouting del rival publicado (#638)**: además de los informes, el job publica el scouting completo (`run_web_data.py`, `src/local_data/scouting_export`) de los equipos de las competiciones donde juega un club de interés (el del publicador y los `clubs` de `config/package_publish.json`; hoy 58 equipos: LF Challenge, 2ª FEB A y B y 3ª FEB A-B).
- **Medido con datos reales: 322 s para las cuatro competiciones, 114 ficheros (58 de liga, 28 de copa, 28 agrupados), 0,86 MB sellados y 7,3 KB cada uno**; 28 de los 58 equipos tienen partidos de Copa.
- Cada equipo tiene `liga`, y `copa` y `todo` si jugó la Copa; la página deja elegir qué ver (Liga por defecto, como Multifase).
- Ampliarlo a toda la temporada senior (~300 equipos, 50-70 min de cómputo) pide repartirlo en un job por competición en paralelo.
- **Competiciones sin scouting (#1364)**: donde no juega un club de interés (toda la NCAA) no hay ficheros; la página lo dice al elegir el equipo («Esta competición no tiene scouting publicado») y no ofrece generar, en vez de prometer que llegará.
- **Límites**: sin comparativa con nuestro equipo (con «Nuestro equipo» elegido la página genera el informe en el servidor, como siempre) y sin PDF publicado (medido: 0,18 s y 38 KB por PDF de scouting, 0,10 s y 7 KB por PDF de informe; queda para un seguimiento corto porque exige sellado binario y su descarga).

### Correcciones tardías de FEB: recheck_days

- **Correcciones tardías de FEB**: el scrape incremental se salta los partidos que ya tiene, así que un partido que FEB corrige después se quedaba mal para siempre; `config/competitions.json` pide `"recheck_days": 3` en cada competición y el refresco **vuelve a descargar los partidos guardados de los últimos 3 días y sustituye por código de partido los que cambiaron** (`HEADER`, `BOXSCORE`, `PLAYBYPLAY` o `SHOTCHART`; mismo `_id`, `DERIVED` recalculado; nunca se borra: una descarga que falla, viene vacía o sin terminar deja lo guardado).
- El informe del refresco dice cuántos se revisaron y cuántos se corrigieron.
- Comprobado contra FEB real: la descarga de un partido ya guardado es idéntica en las cuatro partes, así que no hay falsos cambios.
- Garantías: el archivo se guarda solo tras una restauración completa y **nunca con menos partidos** (`--no-shrink`: un restore a medias o una colección perdida detienen el job en rojo sin tocar nada); un archivo que cambió en el remoto desde la descarga no se sobrescribe.

### Puesta en marcha del archivo privado: ARCHIVE_DEPLOY_KEY (una vez)

**Puesta en marcha (una vez)**:
1. repositorio **privado** vacío `basketlab-archive` (sin colaboradores: lleva los datos de FEB en bruto, #637);
2. sembrarlo desde la base local: `python run_archive.py dump --out ../basketlab-archive-seed`, `git init`, commit y `git push` (≈ 32 MB);
3. clave de despliegue: `ssh-keygen -t ed25519 -N "" -f <ruta fuera de cualquier repositorio>`, la pública en *Settings → Deploy keys* del repositorio privado **con escritura**, la privada como secreto `ARCHIVE_DEPLOY_KEY` de este repositorio (y borrar el fichero);
   - desde PowerShell la clave llega con saltos CRLF o BOM y OpenSSH da `error in libcrypto`;
   - el workflow la reconstruye a partir de su cuerpo base64 con `src/local_data/ssh_key` (acepta CRLF, BOM, NUL de UTF-16, espacios o `\n` literales en vez de saltos, comillas y sin salto final) y la valida con `ssh-keygen -y`;
   - si no es una clave, el error describe el texto (longitud, líneas, cabecera) sin repetirlo;
   - lo más limpio es `gh secret set ARCHIVE_DEPLOY_KEY < fichero` desde Git Bash o pegarla en la web;
4. *Run workflow* de *Web data*.

### Recuperar una versión anterior del archivo

**Recuperar una versión anterior**: `git clone` del repositorio privado y `git checkout archive-<fecha>-<sha>` (o `python run_archive.py pull` y restaurar). **Límite**: las temporadas anteriores a la previa se guardan sin `PLAYBYPLAY`; recalcular `DERIVED` en ellas necesitaría el PBP (se rehace desde Atlas o desde la base local con `run_backfill_derived.py` y se vuelve a sembrar).

## Publicar los paquetes live (live-packages.yml)
### restore-archive: la descarga del archivo escrita una vez (#732)

**La descarga del archivo está escrita una sola vez (#732)**: la acción `.github/actions/restore-archive` (clave reconstruida y comprobada, `pull`, `load` e índice de equipo) la usan *Archive refresh*, *Web data*, *Live packages* y *Rule evaluation*; *Archive purge* la usa con `restore: false` (solo descarga) y la deja lista para el `push` (`GIT_SSH_COMMAND` en `GITHUB_ENV`).

### Qué publica live-packages.yml y cuándo

- Tras cada refresco del archivo (#724, paso 4: ya no tras el de Atlas), `live-packages.yml` construye los paquetes cifrados de los próximos partidos del club (`config/package_publish.json`) y los publica en la rama `live-packages` (un solo commit forzado, ver [LIVE.md](LIVE.md)).
- Los partidos salen **del archivo privado**: el job lo descarga y lo restaura en un Mongo efímero con la acción compartida `.github/actions/restore-archive` (solo lectura: nunca escribe el archivo; crea además el índice `HEADER.TEAM.id`, que un archivo no lleva y sin el cual cada partido de ~1 MB se recorre entero) y espera a *Archive refresh*, que lo guardó minutos antes.
- Puesta en marcha (una vez): secreto `PACKAGE_PASSWORD` (≥ 8 caracteres, el mismo que se escribe una vez en la app; el repo es público, usa una contraseña larga) y `ARCHIVE_DEPLOY_KEY`.
- **Una descarga o un restore que falla deja el run en rojo y los paquetes anteriores en la rama** (no se publica nada a medias).

### Guarda de fases: competitions_without_phases (#724)

- **Guarda de fases (#724)**: las fases de cada competición `groups: all` salen de `COLLECTION_META`; si una competición activa del catálogo se queda sin ninguna (`competitions_without_phases`), el publicador **para antes de escribir nada** (código 3, el run en rojo, sin índice que publicar) y la rama conserva los paquetes anteriores.
- **Por eso el primer *Archive refresh* tras sembrar los metadatos tiene que ser completo (sin `only`)**; las ejecuciones con `only` sirven para una carga pesada, no para sembrar.
- Si el workflow no se dispara tras el refresco, lanzarlo a mano (*Run workflow*).
- Además de los rivales del club publica la **jornada completa de cada competición** activa de `config/competitions.json` (`rounds/*.bpkgz`, ~70 KB por jornada y competición; `"rounds": false` en `config/package_publish.json` lo desactiva).
- El tiempo límite del job es de 60 minutos: cada competición cuesta una pasada por sus partidos (LF Challenge, ~14 s).

### Acceso a los partidos: abierto en la beta y clave después (#410)
`config/package_publish.json` → `access` decide cómo se cifra lo que se publica:
- `mode: "legacy"` (el valor por defecto del código si falta; **ya no es el de `config/package_publish.json`**, que está en `scoped` desde #774): contraseña `PACKAGE_PASSWORD`, índice v1; la app actual ya no lo abre.
- `mode: "scoped"`: cada paquete lleva su propia clave aleatoria, envuelta una vez por **alcance** (`abierto`, `club:<id>`, `competicion:<colección>`, más los de `access.scopes` —p. ej. `temporada:2026-27`— y `mensual:<AAAA-MM>` con `monthly: true`). Las claves de los alcances salen de un secreto maestro (`PACKAGE_MASTER_KEY`; si no existe se usa `PACKAGE_PASSWORD`, sin secreto nuevo). El índice es v2: con `open: true` publica la clave del alcance `abierto` y **la app abre los partidos sin contraseña ni enlace**; las claves de pago no se publican.

**La app ya no tiene campo de contraseña ni importación de ficheros**: solo abre paquetes por alcance. **El modo ya es `scoped` con `open: true`** (decidido el 06/11/2026, cuando solo había una persona con la app instalada): la app antigua, con contraseña, no lee el índice v2 («Actualiza la app»); instala la release nueva con el botón de la app. El orden que se siguió (y que habría que seguir con más dispositivos) es
1. release del viernes con la app nueva y los beta actualizados con el botón de la app,
2. PR de una línea que pone `"mode": "scoped"` (con `"open": true`),
3. *Run workflow* de *Live packages*. Los paquetes con contraseña antiguos se siguen leyendo.

- **Activar la clave** (cerrar la beta): poner `"open": false` y volver a publicar.
- Los paquetes nuevos ya no se envuelven con `abierto` ni se publica su clave; **no se recifra nada** (las claves envueltas viven en el índice, no en el fichero).
- A quien deba conservar el acceso se le da una invitación: `PACKAGE_MASTER_KEY=… python -m src.live_prep.invite --scope club:1008631 [--scope temporada:2026-27] [--expires 2027-06-30]` imprime el **enlace** `basketlab-live://invite#<clave>` (al tocarlo, la app se abre y guarda el acceso) y la **clave** suelta (*Partidos → Invitación → Usar invitación*).
- Quien tenga la clave de un alcance abre sus paquetes: se envía solo a quien deba tenerla.
**Caducidad**: un dispositivo sin servidor no puede imponerla; `--expires` solo hace que la app deje de usar la clave ese día. El corte real es rotar el alcance (`mensual:2026-12`, `temporada:2027-28`): los paquetes nuevos se envuelven con la clave nueva y la antigua deja de abrirlos. **Límites asumidos**: no se revoca lo ya descargado, y el historial de la rama pública `live-packages` conserva los índices antiguos con la clave abierta (si importara, reescribir la rama al activar la clave).

## Protocolo de despliegue (épica #784)
Dos cosas se despliegan por separado: **la web** (Vercel, al integrar el PR) y **los datos** (`web-data`, que desde #783 recalcula solo las secciones cuyo código cambió: un exportador nuevo o retocado, minutos; el código compartido, como `src/database`, sigue recalculando casi todo) y los **paquetes live** (`live-packages`, y la app con su release del viernes). Una página no puede estar en producción sin sus datos: por eso lo que depende de una sección se oculta hasta que existe.

### Tabla: qué se despliega según el tipo de cambio

| Tipo de cambio | Qué se despliega y cuándo | Quién lo dispara | Cómo se comprueba | Si sale mal |
|---|---|---|---|---|
| **Solo frontend** (páginas con datos ya publicados) | Vercel, al integrar | automático | vista previa del PR; tras integrar, la página abre | revertir el PR |
| **Servicio o exportador** que da forma a un fichero de `web-data` (`src/`, `run_web_data.py`, `config/competitions.json`) | `Web data` al integrar (#781) y tras cada *Archive refresh*; calcula solo las secciones cuyo código cambió (#783) | automático (también a mano: *Run workflow*) | el run en verde y la sección en `index.json` de la rama `web-data`; el run dice qué secciones reutiliza | el run rojo **no publica nada a medias** (la rama conserva lo anterior): arreglo en un PR aparte, urgente, y relanzar |
| **Página nueva que lee una sección nueva** | Vercel al integrar, los datos después | automático | la entrada del menú, la tarjeta del resumen y la ruta **aparecen solas** cuando la competición tiene la sección en el manifiesto (`NavItem.requires`, `RequirePublished`, #780); antes están ocultas, sin «próximamente» | nada que revertir: mientras no haya datos, no se ve |
| **Formato de los paquetes live** o de lo que lee la app | `Live packages` y la release de la app (viernes, `live-android-release.yml`) | a mano la primera vez | la lista de partidos de la app abre sin error | el modo vuelve a `legacy` mientras la app antigua siga en uso |
| **Catálogo de competiciones** (`config/competitions.json`) | *Archive refresh* (primera carga con `only`), después `Web data` y `Live packages` | a mano la primera vez | la competición en el manifiesto y en la lista de la app | `"active": false` (no borra datos) |

### Reglas del protocolo
1. **Orden cuando hay dos extremos que deben coincidir** (la web y los datos, la app y los paquetes): primero el que **lee** el formato nuevo, después el que lo **escribe**. Con los paquetes: app que lee alcances → release → modo `scoped` → *Live packages* (#774, #775). Con la web: la página se oculta sola hasta que llegan los datos (#780).
2. **Un exportador nuevo se prueba contra el archivo real antes de integrarlo**, no solo con los tests. El job del PR solo valida las importaciones. Un exportador **nunca debe lanzar por una jugada rara**: la salta, la registra en el log y sigue (`assist_connection_service`).
3. **Nada se publica a medias**: `Web data` y `Live packages` escriben su rama con un único commit forzado. `Web data` publica **solo si la construcción terminó** (`steps.build.conclusion == 'success'`, #789: el manifiesto se escribe el último, así que los lectores no los veían); un run rojo deja lo anterior en pie. `Live packages` publica **a propósito** lo que salió bien aunque falle algún partido (el run queda rojo y el error sale en el resumen). Tras un fallo: PR de arreglo aparte (un bug que bloquea no espera al bloque), y relanzar a mano.
4. **Una release de la app y el modo de los paquetes se cambian juntos** mientras haya dispositivos con la app antigua; con un solo dispositivo (como el 06/11/2026) basta avisar.
5. Tras integrar un PR que toca datos: mirar el run de `Web data` (se lanza solo) y confirmar la sección; es parte de la limpieza posterior a integrar.

## CodeRabbit: revisión de PRs bajo demanda (`.coderabbit.yaml`)
- GitHub App instalada solo en este repositorio (plan de código abierto, sin coste). Cupo: de 1 a 10 revisiones por desarrollador y hora según las estrellas; **con menos de 10 estrellas la revisión es siempre manual**. Cada push o comentario de revisión gasta una.
- `reviews.auto_review.enabled: false`: nunca revisa solo (tampoco al pasar de 10 estrellas). Se pide con un comentario `@coderabbitai review` en el PR; `@coderabbitai rate limit` dice cuánto cupo queda.
- **Solo PRs de código**: `gh pr diff <N> --name-only`; si todos los ficheros están en `docs/` o son `*.md` (incluido `CLAUDE.md`), no se pide. Si hay código, **un único** comentario al abrir el PR (con el PR ya completo: un push posterior no relanza, hay que volver a pedirlo y gasta otra).
- `path_filters` excluye documentación, vectores generados, fixtures, grabaciones y `.gz`; `path_instructions` recoge las reglas de CLAUDE.md por carpeta (FEB y FBCYL, Mongo, Pyodide, UI en español).
- **Cuándo se pide (04/12/2026)**: solo en PRs de complejidad media o alta (lógica nueva, cambios en varias capas, contratos, cifrado o flujos de publicación); en los de complejidad baja (solo tests, un arreglo pequeño y localizado con su test, configuración o catálogo, docs) no se pide: el plan gratuito da una revisión por hora y se agota en los que no la necesitan. Al abrir el PR se dice al usuario si se pidió y por qué.
- **Ciclo de revisión (una sola ronda por PR)**: tras la primera subida del PR, un único `@coderabbitai review` y **se vigila sin que el usuario lo pida** (`Monitor`/`run_in_background` con un `until` sobre `gh pr view <N> --json reviews` hasta que aparezca la revisión de `coderabbitai`, latido cada 5 min; llega en 1-5 min); se leen sus comentarios (`gh pr view <N> --comments` y `gh api repos/{owner}/{repo}/pulls/<N>/comments`), se aplica en el mismo PR lo que proceda (bug real, regla de CLAUDE.md incumplida, riesgo) con su test si es código, se responde al hilo de lo que no se aplica con la razón en una línea y se **sigue**. **En caso de duda sobre aplicar un comentario, se pregunta al usuario** (no se decide solo ni se responde en el hilo hasta tener su respuesta). Los pushes posteriores (por esos arreglos o por el CI) no piden otra revisión ni abren otro ciclo; los hallazgos que no caben en el PR van a un issue.
- Un PR de más de 100 ficheros (los borrados cuentan) lo salta («skip»): pasó con la retirada de la API (#1205, 205 ficheros, casi todo borrado). Ese tipo de PR se integra sin su revisión, con `pre_pr.py`, la revisión a fondo y el CI completo.
- Sin cupo, CodeRabbit comenta y deja un check «Review rate limited» que **pasa**: no bloquea el merge. Sus hallazgos se tratan como los de `/code-review`: los reales se arreglan en el mismo PR.
- El esquema del yaml es el oficial (`https://coderabbit.ai/integrations/schema.v2.json`); cualquier clave nueva se valida contra él.

## Dependencias y seguridad (#525)
### Dependabot y avisos de seguridad

- **Dependabot** (`.github/dependabot.yml`): cada lunes abre, agrupados por ecosistema (menores y parches; los cambios mayores se hacen a propósito), los PR de `frontend/`, `apps/live-android/` y GitHub Actions (menores y parches, con `rebase-strategy: disabled`: una rama no se rebasa cada vez que avanza `main`, que repetiría todo el CI; cuando vayas a integrarla, ponla al día con `gh pr update-branch N`: `@dependabot rebase` se quedó sin respuesta el 28/12/2026).
  - **pip no abre PR de versiones** (`requirements.txt` usa rangos `>=` y el CI ya instala lo último: solo subiría una cota mínima); sus avisos de seguridad se comprueban con `pip-audit -r requirements.txt` (23/10/2026: sin vulnerabilidades).
  - **Los avisos de seguridad no llegan solos** (28/12/2026, #1423): están desactivados en el repositorio y los PR de los lunes solo suben las dependencias directas, así que un aviso en una indirecta (`dompurify`, `ws`) no lo trae nadie. Se activan en GitHub, «Settings → Advanced Security»: «Dependabot alerts» y «Dependabot security updates». Mientras no lo estén, pasa `npm audit` al revisar los PR de los lunes.
  - `pyodide` está **fijado** en la app (el motor de la tablet y los vectores se miden con esa versión): cambiarlo es una decisión, con `npm run test:run` y `e2e` de la app. Un PR de Dependabot se integra como los demás (CI en verde).
### Comprobar a mano: npm audit

- **Comprobar a mano**: `cd frontend && npm audit --omit=dev` (la app live: `cd apps/live-android && npm audit --omit=dev`). (#526). Con una vulnerabilidad `high` o `critical` en producción se actualiza ya, sin esperar a Dependabot: `npm audit fix`, sin `--force`, solo toca los ficheros de bloqueo (28/12/2026: 0 en producción en las dos; en desarrollo quedan las de Vite 5, #1421, y en la app la de `minimatch`, que trae la CLI de Capacitor y no se arregla sin que cambie ella).
- **Compilación (#1421)**: las dos webs y la app usan Vite 8 (Node 20.19 o 22.12 en adelante), el mismo con el que corren los tests (`test_npm_dependencies.py` vigila que no haya dos). Los navegadores admitidos de las webs están fijados en `build.target` de `frontend/vite.config.ts` (Safari 14, Chrome 87): el valor por defecto de Vite sube con cada versión mayor y dejaría fuera tabletas antiguas.
- **Una dependencia que nadie importa** no entra: `tests/test_npm_dependencies.py` falla si se declara una (#1422). La que se usa sin importarse (un script, un plugin de configuración) se apunta en su lista, con quién la usa. En la app, después de quitar un plugin de Capacitor, `npx cap update android`.

## Memoria (runner y equipos pequeños, 512 MB)
Un documento de partido pesa ≈ 1 MB en memoria de Python: la publicación y el refresco corren en el runner de Actions y en máquinas pequeñas (desde #1199 no hay servidor). Medidas vigentes (issue #163):
- Listado de partidos con **proyección** (no cargar documentos completos) y zonas de liga **en streaming**.
- Regla de código: nunca `find({})` sin proyección sobre colecciones de partidos; iterar cursores/generadores en vez de materializar listas de documentos o tiros.
Si aun así se supera el límite: más memoria.

## App Android (BasketLab Live): AAB, firma y publicación
### Gradle sin caché (#749, 05/11/2026)

**Gradle sin caché (#749, 05/11/2026)**: `live-android.yml` usa `gradle/actions/setup-gradle@v6` con `cache-disabled: true`. La versión 6 pasó el caché a un componente propietario (`gradle-actions-caching`) con sus propios términos de uso, que se aceptan al subir de versión; como la release es semanal el caché no compensa y el componente no se carga. Si algún día se quiere el caché, es una decisión sobre esos términos.

### Compilación en GitHub Actions: live-android.yml

La app (`apps/live-android`) se compila **en GitHub Actions** (`.github/workflows/live-android.yml`); no hace falta Android Studio ni Java en local. Un PR que toque la app corre el job `web` (tipos, tests con Pyodide real, build y e2e); el **bundle de Play solo se construye en una release (etiqueta o ejecución manual) o cuando el PR toca la parte nativa** (el proyecto `android/`, `capacitor.config.*`, `package.json`/`package-lock.json` de la app, la acción `android-build` o el propio workflow: `scripts/ci_scope.py`, job `scope`, #1151). Los escudos de los equipos se cachean por semana (`LOGOS_CACHED`: `fetch-logos` no pide nada a la FEB con la caché restaurada). El bundle de un PR (si lo hay) queda como artefacto del workflow. **La app se distribuye solo por Google Play** (decisión del 04/12/2026, #1283: ya no hay APK, ni enlace fijo, ni vía de emergencia): una Release con etiqueta lleva el `.aab` que se sube a mano a Play Console.

### Publicar una versión
```bash
git tag live-android-v0.1.0
git push origin live-android-v0.1.0
```
El workflow compila, firma y publica **una** release, la de la versión: `https://github.com/kanijoman/BasketLab/releases/tag/live-android-v0.1.0`, con `basketlab-live-0.1.0.aab` (la crea el job `attach-aab`). Se publica como *prerelease*: así nunca es la "latest" del repo (`make_latest:false` no basta: GitHub elegiría la más reciente).
No uses `releases/latest` para la app: apunta a la última release **de todo el repo**. Convención: etiquetas `live-android-vX.Y.Z` (y `web-v*` si algún día hay releases de la web); listado: `https://github.com/kanijoman/BasketLab/releases?q=live-android`. El `versionCode` sube solo (número de ejecución del workflow), así que cada `.aab` es una actualización válida de la anterior.

### Ciclo de publicación: cada viernes por la mañana
Decisión del 13/10: **cada viernes por la mañana** se publica una versión con todo lo integrado hasta ese momento (puede haber partidos el viernes por la tarde o noche, así que no más tarde) y quien administra Play sube el `.aab` a *Pruebas internas*; el staff se actualiza desde Google Play (el aviso de la app y *Buscar actualización* en *Acerca de* hablan con Play, ver [LIVE.md](LIVE.md)). La versión sube el número menor (0.2.0 → 0.3.0 → 0.4.0…).
### Publicación automática: live-android-release.yml (#279)

**Publicación automática (#279)**: el workflow `live-android-release.yml` se ejecuta **los viernes a las 07:00 UTC** (las 09:00 en Madrid con horario de verano, las 08:00 en invierno) y decide con `scripts/live_android_release.py` (con tests):
- **¿Hay algo que publicar?** Compara con la última etiqueta `live-android-v*` (la de mayor versión, no la más reciente) y solo cuentan los cambios que acaban en la app: `apps/live-android`, `src/live_core`, `design`, `tests/live_vectors`, `tests/recordings` y `src/JSON_samples/feb_game.json`, **sin** documentos ni tests. Sin cambios no publica nada y lo dice en el resumen del run.
- **Versión**: la última + 1 en el número menor. A mano (*Actions → Live Android release → Run workflow*): `version` (X.Y.Z, posterior a la última) fuerza otra, `force` publica aunque no haya cambios y **`dry_run`** enseña la versión y las notas que se publicarían **sin publicar nada** (para ensayar).
- **Notas**: las líneas nuevas del CHANGELOG de la app desde la anterior (ver «Subida manual a Play y notas de la release»); el cuerpo de la release lo escribe `changelog` con la lista de PR de `generate-notes` plegada debajo, y las de Play Console salen en el resumen del run (`play-summary`).
- **Cómo publica**: una etiqueta creada con el `GITHUB_TOKEN` **no dispara otros workflows**, así que no etiqueta: lanza `live-android.yml` con la versión y el cuerpo de la release (`workflow_dispatch`). Ese workflow pasa sus tests, compila **desde `main`** (solo `main`: desde otra rama falla), firma con la clave de la release y crea la etiqueta y la release con el `.aab`. El `versionCode` sigue siendo el número de ejecución de `live-android.yml`, que solo crece (uno menor haría que Android rechazara la actualización).
- Empujar una etiqueta `live-android-vX.Y.Z` a mano sigue funcionando como antes. Si algo falla (tests rojos, firma), el run de `live-android.yml` lo dice y no se publica nada; se corrige y se vuelve a lanzar a mano.

### Instalar en el móvil / tablet
Solo desde Google Play (pruebas internas: el enlace de testers o la ficha de la tienda). **No hay APK que descargar** y un APK antiguo no se actualiza a la versión de Play (firmas distintas: hay que desinstalarlo antes, y se pierden los datos locales).

## Google Play: el .aab (épica #454, #830-#833)
### Alcance acordado (10/11/2026)

**Alcance acordado (10/11/2026)**: uso **inicialmente cerrado** (pruebas internas de Play para el staff); la vía pública (prueba cerrada de 12 testers durante 14 días) es la fase posterior, #837, diferida. La cuenta de Play ya existe.

### Qué genera el workflow: job aab y attach-aab

- **Qué genera el workflow** (`live-android.yml`, job `aab`; lo que se comparte con cualquier otro build vive en la acción `.github/actions/android-build`): `bundleRelease` con `VITE_DISTRIBUTION=play` (la actualización es la de Play, ver LIVE.md), firmado con **la clave de subida**, validado con `bundletool validate` (versión fijada y hash comprobado) y con la huella del certificado impresa y, si existe la variable de repositorio `ANDROID_KEY_SHA256`, **comparada** con la esperada.
- Sale `basketlab-live-<versión>.aab` como artefacto del run (también en los PR que tocan la parte nativa de la app: ahí solo compila y valida) y, en cada release publicada (etiqueta o ejecución manual, o sea la del viernes), el job `attach-aab` **crea la release de la versión con el `.aab`** (antes la creaba el job del APK).
- **La subida a Play Console es manual**: descargar el `.aab` de la release y subirlo a *Pruebas internas*.
- **Se mantiene manual** (decisión del 11/11/2026, #870 cerrado sin hacer): automatizarla exige una cuenta de servicio de Google Cloud, que pide una cuenta de facturación (prueba gratuita de tiempo limitado, después de pago), y una credencial con permiso de publicar no compensa para una subida semanal.

### Subida manual a Play y notas de la release: play-summary

- **La subida a Play es manual (decidido el 20/11/2026: Google Cloud no es viable, así que no hay cuenta de servicio)**: el resumen del run de `live-android.yml` (job `attach-aab`) trae lo que hace falta: el enlace al `.aab` de la release de la versión, su `versionCode` con el aviso de si Play lo aceptará (debe ser mayor que el último subido; se compara con el de la release anterior, que cada release guarda en su cuerpo como `versionCode N`, y la primera vez no consta) y **las notas ya recortadas a 500 caracteres** para pegar en *Notas de la versión*.
- **Las notas las escribe cada PR, no se derivan de los títulos (#1381)**: `apps/live-android/CHANGELOG.md` tiene una línea por cambio que el staff nota (`- [Novedad|Mejora|Corrección] texto`, español llano, sin números de issue ni prefijos, ≤ 90 caracteres y sin acabar en «…», que las notas de Play toman por un título recortado) al final de «Sin publicar». Un cambio interno (tests, docs, CI, refactor, dependencias) no lleva línea; `scripts/pre_pr.py` avisa si un PR toca la app sin ella.
- **Qué líneas entran**: las de «Sin publicar» o de una sección de versión posterior a la etiqueta anterior que **no estaban** en esa etiqueta, así que renombrar «Sin publicar» a la versión tras publicar es opcional.
  - **Release** (`changelog`): agrupadas en Novedades, Mejoras y Correcciones dentro de 500 caracteres (viñetas enteras en ese orden y «… y N cambios más»), y plegadas debajo todas las líneas (si se recortaron) y la lista técnica de PR.
  - **Play** (`app-notes` → `play-summary`): las mismas líneas por ese orden, en 500 caracteres sin cortar una viñeta.
  - **Sin ninguna línea** (una release solo de dependencias): las notas son los PR que tocaron la app (un PR cuenta si cambió `apps/live-android/` o, si solo cambió código compartido como el motor o los vectores, si su título dice «live»; nunca fontanería) y el cuerpo, la lista de GitHub.
- **Un historial que no se puede leer es un error**: el paso del resumen lee hasta el commit compilado (`$GITHUB_SHA`: la etiqueta de la versión la crea el paso anterior, después del checkout) y corre con `pipefail`, así que si falla `git` el paso sale en rojo con el motivo, nunca con una nota genérica.
- La lógica está en `scripts/live_android_release.py` (`changelog`, `app-notes`, `play-summary`) y `scripts/live_changelog.py`, con sus tests.

### Sin clave real no se publica

**Sin clave real no se publica**: un run que va a publicar (etiqueta o manual) y no tiene `ANDROID_KEYSTORE_BASE64` **falla antes de compilar el bundle** (Play no admite la clave de depuración efímera). En un PR (sin etiqueta ni ejecución manual) no se exige: uno de un fork no recibe los secretos y compila con la efímera, solo para validar.

### versionCode: github.run_number

**`versionCode`** = `github.run_number`, el de cada run, siempre creciente; Play lo acepta mientras sea mayor que el último subido. Si algún día se sube a Play un número y luego el contador se reiniciara (otro repositorio, otro workflow), **no se podría subir**: no cambiar el workflow ni su nombre sin pensarlo.

### Alta en Play (manual, #835)

**Alta en Play (manual, #835)**
1. *Play App Signing* (**resultado real, 11/11/2026**): la consola **no ofrece elegir la clave** (las apps nuevas usan Play App Signing de forma obligatoria y la pantalla de «Crear versión» solo pide el bundle, el nombre y las notas).
   - Al subir el primer `.aab`, Google generó y custodia la **clave de firma** que llega a los usuarios, y el keystore de GitHub (`ANDROID_KEYSTORE_*`) quedó como **clave de subida**.
   - No se puede cambiar después: la única forma de tener otra firma sería otra app con otro nombre de paquete (`es.basketlab.live` es el actual).
   - **Consecuencia**: un APK antiguo de GitHub y la app de Play tienen **firmas distintas**: un dispositivo no puede pasar de uno a otro sin desinstalar (y perder los datos locales). Como el APK ya no se publica (#1283), el único canal es Play.
   - **Guardar bien el keystore**: copia permanente en dos sitios, con su contraseña y el alias `basketlab`.
   - La variable de repositorio `ANDROID_KEY_SHA256` ya está registrada con su huella, así que el CI comprueba la clave de subida de cada bundle firmado con la clave de release (los PRs de Dependabot no reciben secretos: su bundle lleva la clave de depuración y no se compara, #1344).
2. Ficha: nombre, descripción corta y larga, icono 512×512, gráfico de funciones 1024×500, capturas de teléfono y tablet, categoría y correo de contacto.
3. **Política de privacidad con URL pública** (#834, hecha: la página `/privacidad` de la web de Vercel, p. ej. `https://<dominio de la web>/privacidad`; **la dirección forma parte de la ficha, no cambiarla**).
   - Formulario de **Seguridad de los datos**: la app **no recoge ni envía datos del usuario** (la valoración de las alertas, los equipos de interés, los ajustes, los paquetes y las invitaciones quedan en el dispositivo); solo lee datos públicos de GitHub, de la FEB y de los servicios de la FBCYL (la lista exacta la guarda `PrivacyPage.test.tsx`).
   - **Permisos reales** (los de los plugins se suman al `INTERNET` del manifiesto): internet y estado de la red, notificaciones locales, alarmas exactas y arranque (recordatorios de partido) y mantener la pantalla encendida; no pide ubicación, cámara, micrófono, contactos ni almacenamiento.
   - Clasificación de contenido, público objetivo y declaración de anuncios (ninguno).
   - **Quién firma la política y qué correo de contacto va en la ficha lo decide el titular de la cuenta de Play**: la página remite a los avisos de GitHub.
   - Revisarla cuando haya cuentas (#591, #153).
4. **Aviso de las cuentas personales nuevas**: antes de producción exigen una **prueba cerrada con al menos 12 testers durante 14 días** (#837); una cuenta de organización lo evita pero pide verificación de empresa (D-U-N-S).
5. Primera subida manual del `.aab` a *Pruebas internas* (testers por correo) y comprobación en una tablet (#836): instalar desde Play, ver que *Acerca de* dice «Se actualiza desde Google Play» y que no sale aviso de versión, y que un APK antiguo no se instala encima (firmas distintas: hay que desinstalar antes).

### Comprobar el aviso de versión nueva en Play (#1043)

- Solo se puede con Play.
- Instalar desde Pruebas internas la release N (*Acerca de* dice «Tienes la última versión»), subir la N+1 a Pruebas internas y, en la tablet, abrir la app o volver a ella: sale el aviso «Hay una versión nueva en Google Play» con «Descargar» (confirmar en el diálogo del sistema), después «Reiniciar e instalar».
- Si Play tarda en ofrecerla, el aviso aparece cuando Play la ofrezca (la app no lo compara con ningún otro canal desde #1283).
- Si no la ve (#1382): *Copiar diagnóstico* dice la build instalada y la línea `Google Play: …` («sin respuesta» = Play no contestó en 15 s; «no ofrece ninguna build más nueva» = Play contestó). Play solo ofrece una versión si el dispositivo es de un tester de la pista donde está (*Pruebas internas*), la build instalada vino de esa pista y su `versionCode` es menor que el de la subida.
- El plugin añade la biblioteca de actualizaciones de Play al proyecto nativo en **todos** los builds (`capacitor.build.gradle` lo lista), pero solo el build de Play lo usa.

### Si se pierde la clave de subida o el keystore

**Si se pierde la clave de subida** (la de Play App Signing sigue en Google): en la sección de firma de la app de Play Console (su ubicación cambia entre versiones de la consola; el buscador la encuentra), *Solicitar restablecimiento de la clave de subida*, generar una nueva y poner sus secretos. Si se pierde el **keystore** (la clave de subida), la clave de firma de Play sigue en Google y se pide un restablecimiento de la clave de subida (ver «Clave de firma propia»).

## Clave de firma propia (la clave de subida de Play)
Sin los secretos de abajo el workflow firma con una clave de depuración **efímera**: sirve para validar un PR, pero un run que publica **falla** sin la clave real (Play no la admite). Con la clave propia, todas las versiones son actualizaciones válidas.
1. Generar el almacén (necesita un JDK; `keytool` viene con él, p. ej. `winget install Microsoft.OpenJDK.21`):
   ```bash
   keytool -genkeypair -v -keystore basketlab-release.keystore -alias basketlab -keyalg RSA -keysize 2048 -validity 10000
   ```
   Anota las contraseñas. **Guarda una copia del `.keystore` y las contraseñas en un sitio seguro: si se pierden hay que pedir a Play un restablecimiento de la clave de subida.** No lo commitees (`*.keystore` está en `.gitignore`).
2. Codificarlo en base64 (PowerShell): `[Convert]::ToBase64String([IO.File]::ReadAllBytes("basketlab-release.keystore")) | Set-Clipboard`
3. GitHub → *Settings → Secrets and variables → Actions → New repository secret*, cuatro secretos:
   `ANDROID_KEYSTORE_BASE64` (el base64), `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` (`basketlab`), `ANDROID_KEY_PASSWORD`.
4. Publicar una versión nueva (etiqueta).
Rotar la clave de subida se hace con el restablecimiento de Play Console, sin reinstalar nada en los dispositivos.

## Futuro: usuarios y roles (épica #153)
La gestión real de usuarios y roles (sustituir la clave única) está planificada y aplazada en la épica #153.
