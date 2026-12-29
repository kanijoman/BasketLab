# Formatos de datos (para Claude)
Solo hechos **verificados** contra `src/JSON_samples/feb_game.json` y `fbcyl_game.json` (y el scraper). Fuente de verdad del mapeo de FBCYL al documento FEB que lee el motor: `src/live_core/fbcyl_adapter.py`. Detalle del motor live: [LIVE.md](LIVE.md).

## Mapa del documento
- `## FEB` (`###` Identidad/HEADER, BOXSCORE, DERIVED, PLAYBYPLAY, histórico, asistencias, SHOTCHART) -> campos y claves del documento FEB de un partido
- `## PDF oficial de FEB` -> qué valida el PDF y qué cuadra (banquillo, pintura, contraataque)
- `## Calendario público de FEB` -> HTML del calendario y API en directo
- `## Imágenes del scouting y almacén de imágenes (`mode: images`, `web-media`)
- **Fichero `mode: images` de un equipo** (#717): `{format, collection, team_id, team, logo, players: {id: {name, no, photo, birth_date, height, alta, baja}}, sources}`. `logo` y `photo` son una **referencia al almacén** (#1273: `{media: "m/<nombre>.bin", key: <base64>, type: "jpeg"|"png", sha}`) o, en lo publicado sin almacén, la imagen dentro (`data:image/…;base64,…`); `null` si no se pudo tener. `sources.players[id]` dice la URL de origen y su tamaño y, si una fuente preferida no tenía foto, `missing` (las URL que no respondieron, #1232).
- **Fichero del almacén** (`web-media`, `m/<nombre>.bin`): los 12 bytes del IV y la imagen reducida cifrada con AES-GCM (sin envoltorios: la clave va en la referencia). `index/<flujo>.json`: `{format, writer, images: {URL de origen: {media, size, sha, type}}}`.
- **Fotos de Talent** (`talent-data`, sección `photos`, #1274): `{shards: 32, files}` como `persons`; cada fragmento `{format, shard, photos: {person_id: {media, key, type, sha, source, season, url, size}}, missing: {person_id: [urls]}}`. Solo las personas cuya fuente más reciente no es FEB.
- **Foto en los partidos canónicos externos** (#1232): ACB (`headshotImageUrl` de la página del partido) y Euroliga (`images.headshot` de la caja) guardan la URL en el `logo` del jugador, como FEB; NCAA y FIBA no la guardan: sale del id del jugador (`external.player_photos`).

## Calendario publicado y metadatos de competición` -> `calendar/`, `gender`, `category`/`age_group` del manifiesto
- `## Plantilla de un equipo en FEB` -> `Formación`, `idPlayer`, club (#271, #862)
- `## FBCYL` -> `stats`, `moves`, minutos, tiros, adaptador a FEB (#445); web: `team_id`, zonas de tiro, trayectoria FEB
- `## FIBA` -> fuente externa `fiba`, campos, convenciones, documento canónico
- `## Convenciones de cálculo` -> rebotes/pérdidas, dorsal, posesiones y fiabilidad, filas del contrato, fecha FBCYL, zonas

## FEB (colecciones sin prefijo `FBCYL_`; `_id` = código de partido)
Claves raíz: `HEADER, SCOREBOARD, TEAMSTATS, TICKER, OVERVIEW, PLAYBYPLAY, BANNER, BOXSCORE, SHOTCHART, RANKING` (+ `_league`, `_comp_id`, `_competition`, `_group`, `_season` que añade el scraper).

### Identidad del jugador y HEADER
- **Identidad del jugador FEB (#652)**: es el `id` del jugador dentro del `id` de su equipo
  - los nombres **no** son parte de ella (un equipo escrito con otra grafía en algunos partidos, o un nombre corregido, partía a la misma persona en dos filas: 35 de 4.403 pares en 2025-26 y 2026-27)
  - y el nombre y el nombre de equipo que se muestran son los de su **último partido** (también en Talent desde #1163: `season_rows.played_key` ordena como `parsePlayed`)
  - un traspaso son dos filas, una por equipo.
  - En FBCYL la identidad es el UUID completado (#644); sin uuid, la clave es una sola (`utils/player_key.fbcyl_player_key`, #1163: la inicial y las dos últimas palabras, como el `$split` del pipeline; «ANA PEREZ» → «A ANA PEREZ»), también en IN/OUT, que tenía otra y no encontraba los nombres de dos palabras.
- **`HEADER`**: `TEAM[2]` (`id`, `name` —puede traer espacios finales: `strip()`—, `pts` str, `teamCode`, `clubCode`, `logo`)
  - `starttime` `"dd-mm-YYYY - HH:MM"` (**rangos de fechas, #643**: `from_date` es el inicio de su día y `to_date` el **final** del suyo, `end_of_day` de `utils/time_utils`, en FEB y en FBCYL —que solo guarda el día—)
  - `status` (`'3'` = finalizado) y `statusText` (`FINISHED`), `quarter`, `time` (`"FINAL"` al acabar), `CompID`, `round`.
  - **No existe `localTeam`/`visitorTeam`** (índice de nombre: `HEADER.TEAM.name`).
  - **Fechas de los filtros**: FEB guarda la hora y `to_date` (`YYYY-MM-DD` = 00:00) deja fuera los partidos de ese día (#643); FBCYL (`stats.time`, `Oct 4, 2025 7:00:00 PM`) se compara por día y los incluye.
  - En FBCYL un partido puede acabar **empatado** (ni ganado ni perdido) y `opponent_stats` repite hoy `team_stats` (#642).

### BOXSCORE
- **`BOXSCORE.TEAM[2]`**: `id`, `name`, `TOTAL` (strings: `p1m/p1a/p2m/p2a/p3m/p3a/fgm/fga/ro/rd/assist/st/to/bs/pf/pts`; `to` **excluye** pérdidas de equipo y `ro/rd/rt` **excluyen los rebotes de equipo**; los campos `fastb`, `ptsto`, `secpts`, `bench`, `paint` existen pero vienen siempre a `None`, ver «PDF oficial»)
  - El equipo de una fila de jugadora (`team_id`, `team_name`) y el descubrimiento de equipos leen el `TOTAL` de FEB y, si no lo trae, la caja del equipo (`BOXSCORE.TEAM[i].id/name`): las fuentes externas no escriben `id` ni `name` en el `TOTAL` y NCAA no tiene `teamCode` (el código es su id). Las listas de una conferencia NCAA (equipos, jugadoras, comparativas, tablas PBP, ajuste por rival, posesiones) solo muestran a sus `members`, por `team_id`.
  - `PLAYER[]` (`id`, `no` dorsal, `name`, `min` **en segundos**, `pts`, `pf`, `inn`, mismos contadores, `games_played` añadido).

### DERIVED (calculado por BasketLab)
- **`DERIVED`** (lo añade BasketLab al insertar el partido, `insert_boxscore`; no viene de FEB; #372): `{v, TEAM[2]}` con el mismo orden que `BOXSCORE.TEAM`
  - por equipo `id`, `possessions` (+`possessions_source` `pbp`/`estimate`, `quality_level` `ok`/`doubtful`/`unreliable`, `unknown_pts_pct` y `reliable`: desde la v5, #390)
  - y los rebotes y pérdidas **validados** `orb`, `drb`, `tov` (+`*_source` `pbp`/`boxscore`)
  - y, desde la v2 (#352), los **puntos por origen**: `pts` y `pts_by_origin` (partición de los puntos del equipo por cómo empezó la posesión: `period_start`, `made_basket`, `turnover`, `steal`, `def_rebound`, `team_def_rebound`, `trip`, `unknown`; los tiros libres de técnicas van aparte como `technical`, así que suman los puntos)
  - `pts_off_tov` / `poss_off_tov` (tras pérdida, robos incluidos)
  - `pts_off_steal` / `poss_off_steal`
  - `pts_second_chance` / `poss_second_chance`
  - `pts_bench` (jugadoras no titulares, con sus tiros libres de técnicas: `BOXSCORE.TEAM.PLAYER.inn` = 1 son titulares)
  - y `pts_paint` (canastas de `SHOTCHART` en las zonas aro + zona; `null` sin `SHOTCHART`)
  - y, desde la v3 (#353), `periods[]`: una entrada por periodo (`p` = 1..4 y 5, 6… para las prórrogas; `minutes` = 10 o 5) con los contadores del equipo (`pts`, `poss` —posesiones contadas en el periodo donde empezaron—, `fga`, `fgm`, `fg3m`, `fta`, `ftm`, `tov`, `orb`, `drb`, `fouls`) y los mismos del rival con prefijo `opp_`.
- Desde la v4 (#354, #355): `ato_own` / `ato_rival` (`{n, pts}`: posesiones que siguen a un tiempo muerto del propio equipo / del rival, **todos** los tiempos muertos, también los del último minuto)
  - `first_poss` (`{n, pts}`: periodos cuya primera posesión fue del equipo)
  - `edges.start|end` (puntos, posesiones y pérdidas de los dos equipos —`opp_`— en los primeros y últimos `EDGE_WINDOW_S` = 120 s de cada periodo; el resto del periodo es el total de `periods` menos estas dos ventanas)
  - y `timeouts[]` (un elemento por tiempo muerto analizable, `caller` = `own` si lo pidió el equipo o `rival`, y las ventanas `pre` / `post`: puntos, posesiones y pérdidas de ambos en las `TM_WINDOW_POSSESSIONS` = 5 posesiones de cada equipo antes y desde el tiempo muerto dentro del mismo periodo; quedan fuera los del último minuto del periodo, `TM_LAST_MINUTE_S` = 60, y los sin ventana completa).
- Umbrales **provisionales**.
- Solo FEB con pbp; los partidos sin él (o FBCYL) no lo llevan y los pipelines usan el respaldo del boxscore.
- `v` = `DERIVED_VERSION` (`src/pbp/game_derived.py`); rellenar lo ya guardado: `python run_backfill_derived.py` (ver OPERATIONS).

### PLAYBYPLAY.LINES
- **`PLAYBYPLAY.LINES[]`** (en el documento guardado, **orden descendente por `num`**): `num`, `quarter` (str), `time` = **tiempo RESTANTE** `mm:ss`, `team` `'1'`/`'2'` (= `HEADER.TEAM[0]`/`[1]`), `idTeam`, `idPlayer`, `action` ∈ `subst, shoot, fthrow, rebound, foul, assist, lose, recovery, blockshot, period, timeout`, `text` (español), `scoreA/B` (solo en canastas; A = `TEAM[0]`), `deleted`.
  - Textos: `Sustitución (Entra a pista|Sale de pista)`, `TIRO DE 2|3 ANOTADO (Puntos: n)|FALLADO` (los mates llegan como `MATE ANOTADO|FALLADO`, tiro de 2: #365), `FALTA <tipo> (Faltas: n. Faltas de equipo: m). Tiros libres: k`
    - tipos de falta (259.165 líneas del archivo, 29/12/2026): Personal, Ofensiva, Técnica, Antideportiva, Descalificante, Enfrentamiento y Doble; desde octubre de 2026 (reglamento FIBA nuevo) la antideportiva deja paso a **Disruptiva** y **Flagrante**, y la técnica dice su categoría («Técnica Categoría 1|2»). Las lee `live_core/fouls.py` (#1451)
    - `Faltas de equipo: m` es la cuenta de **todo el partido**, no la del cuarto
    - `Tiros libres: k` son los que trae la falta (`Event.free_throws`; lo dice en 205.724 de 205.782 líneas y `-1` es «no lo dice»). En las personales, los que se tiran son los anunciados en el 97 % (29/12/2026, #1446)
    - en 2025-26, en 816 de 1.666 antideportivas hay una `PÉRDIDA` de quien hace la falta entre ella y sus tiros libres; es la misma jugada, no otra posesión (en 2026-27 ya no sale)
    - las del entrenador y el banquillo van sin `idPlayer` ni cuenta: «(EQUIPO) Entrenador: FALTA Técnica. Tiros libres: 1»; una técnica del banquillo se escribe «Banquillo: FALTA Descalificante»
    - `REBOTE (Rebotes: n)` (**sin distinguir ofensivo/defensivo**: se infiere por el último fallo
    - los **rebotes de equipo** llegan como `(EQUIPO) REBOTE (Rebotes: n)` **sin `idPlayer`**
    - el pbp con ellos suma exactamente el total del PDF
    - el reparto ofensivo/defensivo es «mismo equipo que el último fallo» (histórico 2024-25 y 2025-26: 349/350 equipos-partido contra el PDF, 6 competiciones-temporadas)
    - **el PDF oficial de 2026-27 clasifica al revés un rebote de equipo tras un tiro libre fallado** (32/32 en 16 partidos con esa inversión, 22/32 sin ella; el resto de columnas del PDF cuadra con el pbp).
    - Decisión: se asume el error en el PDF y se usa siempre la regla normal, así que el ORB/DRB de equipo puede diferir ±1–2 del PDF de esa temporada)
    - `PÉRDIDA`, `ROBO`, `ASISTENCIA`, `TAPÓN`, `Equipo: PÉRDIDA` (sin `idPlayer`), `Comienzo|Fin del Cuarto n`.
    - La muestra guardada tiene tildes rotas (mojibake): no exigir acentos.

### Histórico y campos añadidos por FEB
- **Histórico (`data/historical_games`, 1.960 partidos FEB, LF2 2024-25, LF Challenge 2023-25, LF Endesa 2024-25; evaluación del 16/10/2026)**: en LF Challenge 2023 (251 partidos) las líneas del pbp **no traen `action`** (solo `text`): `parse_line` no las entiende y el motor da 0
  - en el resto el marcador cuadra (1 partido de 1.458 falla) y los rebotes de jugador del pbp igualan a `ro+rd` del boxscore en el 100 % de los equipos-partido
  - hay textos de tiro anómalos (19 líneas: `TIRO DE 2` sin `ANOTADO/FALLADO`, `MATE DE 3 ANOTADO`)
  - en la temporada 2024 las asistencias del pbp y del boxscore difieren ±1–2 con signo opuesto entre los dos equipos (~45 % de equipos-partido), sin fallo del parser.
- **Campos añadidos por FEB tras capturar la muestra** (detectados por el canario, 2026-10-09; no usados aún): `slug` en equipos (HEADER/BOXSCORE/SHOTCHART) y `LogTime` / `LogTimeUtc` en cada línea del PBP (marca temporal real de registro del evento: podría servir para medir el retardo del feed en directo, #118).

### Asistencias y canastas (#773)
- **Asistencias y canastas (#773)**: la asistencia es una línea propia que **sigue** a la canasta que la origina, con el mismo reloj (FEB: mismo cuarto, tiempo y equipo; FBCYL: mismo periodo, minuto, segundo y `idTeam`, a veces con un movimiento en medio, así que se mira hasta 2 atrás).
  - Solo cuentan las canastas de campo (`shoot` anotado; `Canasta de 2|3` y `Mate`): una asistencia tras un tiro libre no se puede atribuir (≈ 6 % de las asistencias en FEB, medido en LF Challenge 2026-27: 987 de 1.049 enlazadas; FBCYL: 395 de 401 con la canasta justo antes y 5 con un movimiento en medio) y se cuenta como **no enlazada**.
  - Una canasta lleva la zona de su tiro: en FBCYL el tiro y el movimiento comparten `eventUuid` (359 de 401 canastas asistidas con coordenadas); en FEB se empareja por cuarto, tiempo, equipo, jugador y acierto.
  - No hay porcentaje de acierto del pase: un fallo no dice quién pasó.

### SHOTCHART y periodos
- **`SHOTCHART`**: dict `{quarters, duration, TEAM[], SHOTS[]}`; cada tiro `{m '0'|'1', t = tiempo RESTANTE, x, y (0-100, % de la pista completa), team 0|1 (= TEAM[0]/[1]), player (dorsal), quarter}`. Los tiros son **exactamente** los tiros de campo del PBP (mismo multiconjunto cuarto/tiempo/acierto/equipo).
- Periodos: 4×10 min; prórrogas 5 min. La muestra viene en Mongo extended JSON (`{"$numberInt": …}`): `src/live_core/vectors.unwrap_extended_json` o el fixture `feb_game_doc`.

## PDF oficial de FEB (ground truth, verificado el 16/10/2026; informe en [evaluaciones/2026-10-16_pdf-ground-truth.md](evaluaciones/2026-10-16_pdf-ground-truth.md))
- `https://baloncestoenvivo.feb.es/BoxScore.aspx?p=<partido>&c=4&qd=4&t=FINAL` devuelve un PDF con **capa de texto** (`pdftotext -raw`, codificación cp1252).
- Siempre es el partido completo (`c` y `qd` no cambian nada: **no valida por cuarto**, salvo los parciales).
- Trae por equipo: filas **Equipo/Entrenador** (rebotes de equipo ODT) y **Totales** (REB con los de equipo; PER con las pérdidas de equipo; minutos `225:00` con una prórroga) y el bloque de extras en este orden (local y luego visitante): puntos de **2ª oportunidad, contraataque, pintura, tras pérdida y banquillo**.
- Fixture: `tests/fixtures/feb_pdf_ground_truth.json`.

### Por cuarto (#353)
- **Por cuarto** (#353): los puntos de cada periodo del pbp igualan los parciales del PDF (`quarters_home_away`, prórrogas incluidas) en los 16 partidos (el PDF no da más por cuarto: `c` no cambia su contenido).

### Qué se deriva y cuánto cuadra con el PDF
- **Qué se deriva y cuánto cuadra con el PDF** (16 partidos de 2026-27, 32 equipos-partido, #352):
  - banquillo **32/32 exactos** (los tiros libres de técnicas cuentan para quien los tira aunque no sean posesión: sin ellos fallaban 3)
  - pintura (de `SHOTCHART`, no del pbp) nunca por encima del PDF, 21/32 exactos y 1 punto de media por debajo (#384, **limitación aceptada**: el SHOTCHART trae todas las canastas salvo 1 de 32 y ninguna geometría de la pintura lo mejora, la mejor da 20/32 exactos; lo que falta son canastas sueltas en el borde o criterio del estadístico)
  - **tras pérdida y segunda oportunidad**: nuestra definición por posesión es más generosa que la de la FEB (nunca por debajo, +3-4 de media, hasta +14; sin tiros libres ni los rebotes tras tiro libre fallado se acerca, 15/32 exactos en segunda oportunidad) y no se ajusta al PDF

### Contraataque: hipótesis probadas
- **contraataque**: la regla de la FEB **no se confirma**.
  - Hipótesis probadas (media del PDF 6,75; canasta de campo de la posesión que empieza en la jugada indicada y termina en canasta dentro de la ventana):
    - solo tras robo y ≤ 6 s, error medio 3,1 y 2,4 puntos por debajo (la mejor ventana tras robo es de 8 s: 2,7 y −1,6)
    - robo o rebote defensivo y ≤ 6 s: error medio 2,56, 10/32 exactos, −1,3 de media
    - **con todas las pérdidas rivales** (también violaciones o balón fuera, sin robo) y rebote defensivo, ≤ 6 s: 2,62, 8/32 exactos, −0,6 de media (la elegida, por criterio: una pérdida rival es transición con o sin robo)
    - con tiros libres o por ventanas por evento no mejora; ninguna reproduce el valor (≈ 35 % de error, probablemente lo marca el estadístico).

### Decisión: estimación propia y uso del PDF
- Se usa **nuestra estimación** (`pts_fastbreak` / `poss_transition` de `DERIVED`, v6, #398): canastas de campo en ≤ `FASTBREAK_MAX_S` = 6 s (provisional) en posesiones que empiezan en pérdida rival (con o sin robo) o rebote defensivo; se muestra como «estimado».
- Estabilidad de equipo a equipo (fiabilidad por mitades) 0,69 propia y 0,66 concedida: aceptable para la web, no se clasifica en el informe automático.
- El PDF solo se usa para validar, sin respaldo (decisión de 16/10/2026).
- Acceso automatizado aún sin autorizar/aclarar con la FEB.

## Calendario público de FEB (para la lista de partidos)
- `calendario.aspx?g=<competición>&t=<temporada>&nm=<slug>` (equivale a `/calendario/<slug>/<g>/<t>`): un `<table>` por jornada dentro de `div.tableLayout de dos columnas`; fila = `td.equipo.local` (`Equipo.aspx?i=<id>`) | `td.resultado` (enlace `Partido.aspx?p=<código>`, texto `71-64`) **o** `td.fecha` (`SÁBADO<br>17/04/2027<br>19:00`, hora de Madrid) | `td.equipo.visitante`.
- La lista de competiciones (`FEBWebScraper.get_feb_competitions`) da `g` y `nm`.
- API en directo: `GET intrafeb.feb.es/LiveStats.API/api/v1/BoxScore/<código>` con JWT de la página del partido → 404 si el partido no ha empezado.

## Calendario publicado y metadatos de competición (`web-data`, `talent-data`)
- **Semillas de los ratings (#1168, `seeds/` de `web-data`)**: por liga regular de la escalera de FEB, `{format: 1, collection, league: "feb", teams: {id del equipo: [rating, varianza]}}`; el rating en puntos por partido por encima de la media de su grupo, con varianza 50 (sigue en su competición) o 60 (ascendido, descendido o nuevo: la media de su tipo). Solo equipos con `teamCode` en los partidos; el resto empieza en 0. Criterio y medida en `docs/evaluaciones/2026-12-02_siembra-de-ratings.md`.
- **Calendario publicado (#842, `calendar/` de `web-data`)**: por competición de la temporada más reciente, `{format, collection, league, games, ties_allowed, matches:[{code, match_id, round, kind, start, home:{id,name}, away:{id,name}, score:[local,visitante]|null, group?}]}`, ordenado por `(round, start, code)`.
  - `match_id` es el `_id` del partido en la base (FEB: el código de `Partido.aspx?p=`; FBCYL: el `universallyid` de la fila del ESB, **no** `idMatch`, que va en `code` como `fbcyl-<idMatch>`) y los ids de equipo son cadenas (FEB: los de `Equipo.aspx?i=`, los mismos de los partidos; FBCYL: `idLocalTeam`/`idVisitorTeam` = `teamIdExtern`).
  - `kind`: `result` (con marcador), `scheduled` o `live` (un resultado FEB que aún no está en el archivo y la API en vivo dice que se está jugando; no cuenta como jugado).
  - En FBCYL un partido jugado conserva su `start` (`matchDay`) y `ties_allowed` sale de `tiedAllowed`.
  - Los resultados terminados que el archivo aún no tiene cuentan para los ratings y la clasificación; las estadísticas salen solo de las filas.
  - **FIBA (#1233, `league: fiba`)**: el calendario es el de la fase de grupos en curso y cada partido lleva `group` (la letra de su grupo); cada grupo es una liga con sus partidos y los arrastrados de la fase de grupos anterior (dos equipos del mismo grupo de origen que no se vuelven a cruzar), y la clasificación cuenta solo los partidos del calendario (como en `ncaa`). Un partido sin hora fijada (`hasTimeGameDateTime: false`, la página lo da a las 00:00 de su jornada) lleva en `start` solo el día, `YYYY-MM-DD`; la web lo muestra «mié 16/12, sin hora» y lo cuenta como pendiente todo ese día. La jornada (`round`) es el orden de la semana con partidos desde la primera del calendario.
  - **Incomparecencias (#1174)**: FEB las escribe como un resultado de 2-0 o 0-2 sin documento de partido (`gameLog.ts`, `forfeit`). Cuentan en la clasificación, también los 2 puntos de su diferencia (es el resultado oficial), y no en los ratings, el ritmo ni la confianza de la previa (`playedGamesOf`). Python no las ve: solo reproduce partidos con documento.
  - **FEB verificado el 11/11/2026** con la base local y las federaciones reales (LF Endesa, Primera, 2ª FEB A y B, 3ª FEB A-B y Liga U A, temporada 2026-27): todo partido de las filas es un resultado del calendario con el mismo código (100 %), los equipos de las filas y del calendario son los mismos y el equipo `is_local` es siempre el local del calendario.
  - **Verificado el 11/11/2026 (#844)** con la base local de FBCYL (grupo 7298, 17 partidos) y el calendario real de ese grupo: el `_id` de cada partido es el `universallyid` de su fila del calendario (17/17)
    - `stats.teams[0]` es siempre el equipo local —`teamIdIntern == stats.localId` en 17/17, que es lo que supone `is_local` de las filas por `teamIndex == 0`—
    - y `teamIdExtern` de los dos equipos y el marcador coinciden con `idLocalTeam`/`idVisitorTeam` y `localScore`/`visitorScore` (17/17).
    - El test `test_the_fbcyl_ids_of_a_real_game_are_the_ones_of_its_rows…` lo fija con `fbcyl_game_ok`; si un día `teams[0]` no fuera el local, `is_local` de las filas sería el bug a corregir (con un partido real como test de regresión).

- **Género de la competición (#843)**: la entrada de `rows` del manifiesto lleva `gender` (`F` o `M`) cuando se sabe (si no, falta y la web usa los valores neutros de `RuleConfig`: σ 12, campo 4).
  - Sale del catálogo `config/competitions.json` (FEB: por la competición de `COLLECTION_META.competition_label` o del nombre de la colección; FBCYL: `_gender` de sus partidos o `fbcyl.gender` de su grupo).
- **Categoría de la competición (#914)**: la entrada de `rows` del manifiesto de `web-data` y la de `talent-data` llevan `category` (`senior` o `formacion`)
  - `age_group` (solo en formación: `U12` minibásket, `U14` infantil, `U16` cadete, `U18` júnior; **U15 es cadete y U17 júnior** y se normalizan a `U16` y `U18`)
  - `competition_label` (el nombre que lee la gente)
  - y, en FBCYL (#920), `group_label` (el grupo tal como lo escribe el sitio: el nombre de su colección no es legible).
  - Salen del catálogo (`category`, `age_group` y `label` de cada entrada; sin `category` es sénior), por la competición del nombre de la colección (`services/competition_category.competition_categories`)
  - una competición que el catálogo no conoce no lleva ninguno (el navegador la muestra como sénior con el nombre que tiene, nunca adivinado).
  - **`normalize_age_group`** acepta `U16`, `sub-16`, `Cadete`, `CAD`…, y lo que no está en la tabla (`juvenil`, `U13`, `U23`) es `None`: el catálogo lo rechaza al cargar.
  - **U19 a U22 son categoría sénior** (jugadores mayores de 18 años, aunque aún se consideran formación sin categoría definida): no llevan `age_group`, así que un campeonato U20 de FIBA entra como sénior (`category_of_age` lo dice: formación de U14 a U18, sénior de U19 a U22, nada en otro caso, #918)
  - una entrada de formación con `age_group: U20` se rechaza.
  - Una entrada de formación exige `age_group` y `label`.

## Plantilla de un equipo en FEB (quién es jugadora de formación, #271)
- `https://baloncestoenvivo.feb.es/equipo/<id de equipo>` (el mismo id que en los partidos y que `Equipo.aspx?i=`; HTML público en UTF-8, sin token).
- Un `<table>` con cabecera (`th` con clase `nombre jugador`, `puesto`, `dorsal`, `fecha nacimiento`, `nacionalidad`, **`formacion`**, `altura`, `peso`; la primera, vacía, es la foto)
  - y una fila por jugadora con una `td` de la misma clase: nombre (con enlace `Jugador.aspx?i=<equipo>&c=<jugadora>`), puesto (`A-Pívot`, `Base`…), dorsal, nacimiento (`24/09/1990`, a veces seguido de la ciudad: `25/06/2003 Santiago de Compostela (A Coruña)`), nacionalidad, **Formación `SI` / `NO`**, altura en cm y peso; los valores desconocidos son `-`.
- **El código `c=` es el `idPlayer` del play-by-play** (comprobado con las alertas del Zamora–León: 2892632, 2347927, 2288000, 2068901 están en la plantilla de León), así que la plantilla se enlaza con el motor sin más.
- Comprobado el 13/10 con la LF Challenge (León: 10 jugadoras, 8 de formación) y con Primera FEB (Córdoba CB: 12, 8 de formación).
- **La ficha individual (`Jugador.aspx`) no trae Formación**: solo Licencia («Jugador/a»), fecha de nacimiento y nacionalidad; el feed en directo (BoxScore, KeyFacts, ShotChart) tampoco trae nada de esto, y FBCYL no tiene equivalente conocido.
- Lector: `src/live_prep/roster_fetcher.py` (ver [LIVE.md](LIVE.md)).
- **Ficha de un jugador (#1412)**: `https://baloncestoenvivo.feb.es/jugador/<id de equipo>/<idPlayer>` responde también de quien ya no está en ninguna plantilla. El nombre va en `.jugador .nombre` (`APELLIDOS, NOMBRE`) y cada dato en un `.nodo` con su `.label` (`Temporada`, `Competicion`, `Puesto`, `Altura`, `Peso`, `Fecha Nacimiento`, `Nacionalidad`) y su `.string`; puesto y altura vienen casi siempre vacíos (`-`, `- cm`).
  - Es la ficha **en ese equipo**: si el equipo dio de baja al jugador, trae el equipo, la temporada y la competición, y nada de él (12 de 182). Con otro equipo suyo puede salir (8 de esos 12).
  - Un **404** es un id que FEB retiró al fusionarlo con otro, con cualquiera de sus equipos.
  - Lector: `src/market/player_page.py`.
- **Club (#862)**: `div.box-club > div.nombre` trae el nombre del club (`CLUB BALONCESTO FEMENINO LEON`), estable entre temporadas aunque cambien el patrocinador (título `span.titulo`) y el id de equipo; es lo que enlaza un equipo que aún no ha jugado con el de la temporada anterior (`club_fetcher.py`).
  - El primer `div.nombre` de la página es una persona: usar siempre el de `box-club`.

## FBCYL (colecciones `FBCYL_*`; `_id`/`uuid`)
Claves: `uuid, moves[], stats` (+ `_league, _gender, _territory, _category, _competition, _season`).

### Minutos y filas de Talent
- **Unidad de los minutos (medida el 12/11/2026 en el archivo, #878)**: en FEB `PLAYER.min` va en **segundos** en todas las temporadas medidas (2023 a 2026: un equipo suma 12.000 por partido, 5 × 40 min × 60) y en FBCYL `timePlayed` va en **minutos enteros** (un equipo suma 200)
  - así que las filas exportadas de FBCYL llevan `minutes` en minutos y las de FEB en segundos.
  - Talent normaliza a segundos (`×60` en `market.season_rows`) y en ningún otro sitio.
  - La fila de Talent es **jugador, temporada, competición y equipo**; el `person_id` es `feb:<idPlayer>` o `fbcyl:<uuid>`.
  - **Biografía (#910, primera muestra del barrido del 13/11/2026: nacimiento 589/589, altura 80/589, posición 61/589)**:
    - FEB deja la altura y el puesto en `-` en muchas fichas, y el lector ya los lee como `None`; la fila se completa campo a campo con la misma persona en otro equipo o temporada (`bio_from`).
    - La altura va **siempre en cm enteros** (`normalize_height`: NCAA la escribe en pies y pulgadas, `6-7` = 201 cm) y la posición en un vocabulario canónico (`position`, y `position_group` G/F/C para lo que solo dice «G» o «F»)
    - el valor ilegible o imposible es `None`, nunca un valor adivinado, y el buscador lo trata como «sin dato».

### stats.teams[] y moves[]
- **`stats.teams[]`**: `teamIdIntern` (propio del partido), `teamIdExtern` (estable, el que usa la app), `name`, `players[]` (`uuid`, `actorId`, `dorsal`, `timePlayed`, `inOutsList` con precisión de **1 minuto** (`minuteAbsolut` = techo del tiempo transcurrido; `pointDiff` = diferencia de marcador **en el momento exacto del cambio**, el `score` de su movimiento, así que el +/- de caja `Σ pointDiff(OUT) − pointDiff(IN)` es exacto; #378), `data{…}` con contadores como `shotsOfTwoSuccessful`).
- **`moves[]`** (cronológico): `idTeam` (**intern**), `actorId`, `actorName`, `move` (texto), `period`, `min`/`sec` = tiempo **RESTANTE** en el periodo (cuenta atrás desde la duración del periodo hasta 0:00, como FEB; `live_core.events_fbcyl` lo convierte a segundos de juego, como el reloj de FEB, #370). La duración es la de `stats.periodDurationList` (`pbp.period_scheme.scheme_of`: cuatro periodos iguales, 10 minutos salvo minibasket, que juega de 6; una lista incompleta o desigual es 4 de 10, y una prórroga dura 5, #1185); un movimiento **sin reloj** (`min` y `sec` ausentes) queda donde estaba el anterior, o al inicio del partido si es el primero (0:00 es un reloj: el final del periodo).
  - El +/- en pista calculado desde `moves` aún no cuadra con el de caja (#378).
  - **Dos actas (#1439, contado sobre 1.116 partidos el 29/12/2026)**. Primera Nacional Femenina (143) lleva estadística completa. El resto (973: 1ª División masculina, sénior, UEMC, júnior, cadete, infantil y minibasket) lleva un **acta básica**: tiros, faltas, cambios y tiempos muertos; ni rebotes, ni asistencias, ni robos, ni tapones, ni «Falta recibida», y como pérdida solo la de la falta en ataque. En ellas la estimación de posesiones es `FGA + 0,44·FTA` más esas pérdidas. El motor live la reconoce sola (`live_core/scoresheet.py`, #1440).
  - **Qué es cada movimiento lo dice `idMove`, no el texto** (`live_core/fbcyl_moves.py`, la única tabla): `msstats` escribe en castellano, el streaming en catalán y un tipo que la web aún no traduce llega como su propio número («571, 1a falta»). Códigos de falta y palabra de FEB con la que se escriben:

    | `idMove` | Texto del acta | Falta |
    |---|---|---|
    | 531 | «Falta, 3a falta» (solo en el acta completa, para todas) | Personal |
    | 159, 160, 161, 162, 163 | «Personal», «Personal 1 / 2 / 3 tiros libres», «Personal TL Comp» | Personal |
    | 596 | «Falta de servicio» (en el saque, art. 34.1.2) | Personal |
    | 109 | «Falta en ataque» (le sigue su «Pérdida») | Ofensiva |
    | 165, 166, 168 | «Antideportiva 1 / 2 tiros libres», «Antideportiva TL Comp» | Antideportiva (desde octubre de 2026, la flagrante) |
    | 570, 571 | sin nombre en la web; 1 y 2 tiros libres | Disruptiva (**deducido**) |
    | 173, 537, 538 | «Técnica compensada», «Falta técnica 1 / 2 tiros libres» | Técnica |
    | 565, 566 | sin nombre en la web; 1 tiro libre | Técnica Categoría 2 (**deducido**) |
    | 540, 543 · 544, 545, 547 | «Técnica entrenador…» · «Técnica banquillo…» (sin `actorId`) | Técnica de nadie en pista |
    | 549, 563 | «Descalificante 2 tiros libres», «Descalificante compensada» | Descalificante |
    | 171 | «Descalificante sin falta de equipo» | Descalificante sin falta de equipo |
    | 200 | «Descalifcante de partido» (*sic*) | la marca GD del acta: sigue a la sanción que descalifica, no es otra |

    Las compensadas (163, 168, 173, 543, 547, 563) no llevan tiros ni dan el balón: `free_throws` no dice nada de ellas.
    Deducido del archivo: 570, 571, 565 y 566 aparecen con el reglamento FIBA de octubre de 2026 y guardan con las demás la misma proporción que en FEB. Con dos sanciones de las que descalifican nadie sigue jugando (21 casos); con un 571 de por medio sí (6 de 18), y un jugador con 565 y una técnica solo se va con la segunda técnica.
  - **Faltas de una jugadora**: el número de movimientos de falta suyos, incluida la marca 200, es `data.faults` en las 24.899 fichas del archivo. La cuenta del texto pasa a escribirse «6foul» desde la sexta.
  - Con datos reales trae `Rebote ofensivo` / `Rebote defensivo` explícitos, siempre con jugador (la muestra del repo no los tiene).
  - **Rebotes de equipo**: no están en el pbp (suma de rebotes del pbp = suma de `players[].data`, 12/12), pero **sí** en `stats.teams[].data.offensiveRebound/defensiveRebound`, que son mayores que la suma de jugadores (+0–3 ORB, +0–6 DRB).
  - Criterio opuesto al de FEB (donde el boxscore los excluye); los pipelines FBCYL usan el total de equipo.

### Rotaciones, identidad en movimientos y caja incompleta
- **Rotaciones de FBCYL (#839)**: `RotationService` identifica a cada jugadora por lo que da la caja (`stats.teams[].players[]` no trae `licenseId`: el `uuid`), pero las titulares, los tramos y los cambios salen de la reproducción del motor (`game_onoff`, #1216), que conoce a cada jugadora por el `actorId` del partido; `_fbcyl_key_by_actor` los junta con la clave de la caja. 
- **Identidad de un jugador en los movimientos (#818)**: `actorId` cambia de un partido a otro y `licenseId` es estable. La reproducción del motor (`game_onoff`) conoce a cada jugadora por el `actorId` del partido: el IN/OUT la busca por él (`find_fbcyl_player` desde el `uuid`) y las Combinaciones la guardan por `licenseId` (`fbcyl_licences`), para juntar sus partidos.
- **Caja incompleta (#815)**: el servicio de la FBCyl puede entregar `stats.teams[].players` truncada (Unileón 102–31 Artchivo, 17/10/2026: 2 jugadoras y ninguna, con `teams[].data` completo; `tests/fixtures/fbcyl_game_incomplete_box.json.gz`).
  - Una caja es completa cuando los puntos de sus jugadoras suman los del equipo (`data.score`; se cumple en 136 de 138 equipos-partido de un grupo).
  - La auditoría de calidad PBP (`Calidad PBP CSV`) toma los rebotes de la suma por jugadora (ni el PBP ni esa suma cuentan rebotes de equipo; el total de equipo sí, y con él la nota media de los partidos normales bajaría de 98,6 a 90,7)
  - así que en un equipo con la caja incompleta **no puntúa RebO/RebD** y la columna `Aviso` (la última) lo dice con lo que suman sus jugadoras; FEB toma la caja del `TOTAL` y no se ve afectada.
  - `quality_level` de `DERIVED` es otra cosa (las roturas de alternancia del tracker).

### Tiros
- **Tiros**: `players[].data.shootingOf{Two,Three}{Successful,Failed}Point[]` con `xnormalize`/`ynormalize` (0-100 %).
  - Verificado con la BD real: todos los tiros de **ambos** equipos caen en una sola mitad (x≈8-43), es decir, ya vienen "plegados" a una media pista
  - por eso se convierten siempre con `team=0` (el índice de equipo de FEB los espejaría).
  - Zonas/ratings: `shotcharts/fbcyl_zones`.
- Resolver el id: `_resolve_fbcyl_team_id` (repository_lineup).

### Web: team_id, trayectoria FEB y zonas de tiro
- **`team_id` en la web**: toda fila de equipo que llega a la web lleva `team_id` (el escudo de `TeamCell` sale de él). Los pipelines de FEB lo dejan en `_id` (su clave de grupo): `src/services/_team_id.with_team_id` lo copia, en las estadísticas de equipo y en Multifase; al sumar fases, `_id`, `team_id` y `player_id` se conservan, no se suman (#616).
- **Trayectoria de la ficha del jugador de FEB (#1082)**: `baloncestoenvivo.feb.es/jugador/<equipo>/<jugador>` trae la tabla `…trayectoriaDataGrid` (`Temp. | Categ. | Club [Equipo] | Licencia | Fecha alta | Fecha baja`, una línea por temporada y equipo; las fechas `dd/mm/aaaa`, la baja vacía mientras sigue).
  - La línea se une al equipo por el id del enlace `Equipo.aspx?i=` (el mismo de las cajas y distinto cada temporada), nunca por nombre.
  - Lector puro `src/local_data/feb_trajectory.py` (`parse_trajectory`; fixture real `tests/fixtures/feb_player_216888_950692.html.gz`): sin tabla o con una fecha ilegible es un `TrajectoryError` (un cambio de formato se ve, nunca es «sin bajas»).
  - `left_team`: baja ya alcanzada (el día de la baja ya está fuera; una baja futura sigue activo; sin línea o sin ficha **se queda**: no se oculta a nadie por no saberlo).
  - **FBCYL y las fuentes externas no tienen esta tabla**: no se filtra ni se calcula la racha sin jugar.
  - En la caja de FEB quien no juega aparece con 0 minutos **o no aparece**: las filas de jugador del contrato solo existen con minutos > 0, así que «no jugó» = sin fila en ese partido de su equipo.
- **Zonas de tiro de la web (#452)**: `shots/` de `web-data` lleva `zone_system: "engine"` y la zona de cada fila es una de las 10 de `live_core.zones` (`restricted_area`, `key_area`, `short_mid_range`, `medium_mid_range`, `long_mid_range`, `left_corner_three`, `left_wing_three`, `center_three`, `right_wing_three`, `right_corner_three`)
  - el sistema antiguo de la web (`paint`, `mid_left/center/right`, `corner_left`, `wing_left`, `top_three`…) **ya no existe**: los ficheros publicados antes del 09/11/2026 se republicaron y el frontend solo conoce las zonas del motor (un tiro con otra clave no cuenta).
  - El campo `zone_system` se sigue escribiendo como versión del sistema.
  - **Pista por fuente (#1223)**: cada tiro se clasifica con las líneas de las reglas de su partido, `live_core.zones.court_of(doc)` por `_league` (`Court`: media anchura de la zona, radio del triple, distancia de la esquina al eje). FIBA para FEB, FBCYL, ACB, Euroliga y FIBA; la **NCAA** tiene la zona de **3,66 m** (12 ft; FIBA 4,90 m) y el triple de FIBA (6,75 m, 6,60 m en las esquinas: desde 2019-20 en masculino y 2021-22 en femenino, antes 6,32 m). Comunes a todas: el marco (los conversores conservan la distancia al aro), la profundidad de la zona, el área restringida y la franja del triple frontal, que es un sector del análisis de 4,90 m para que las competiciones se comparen (decisión del 01/12/2026). ESPN da los tiros en pies enteros: los de 7 y 8 pies del eje son «Tiro corto» en la NCAA y «Zona» con FIBA; los de 6 pies quedan dentro de la zona (sobre la línea). La web dibuja la misma pista (`frontend/src/lib/courts.json`, vigilado por `test_court_geometry.py`).
  - **NBA (#1224)**: su pista ya está definida (`NBA`: triple a 7,24 m y 6,71 m en las esquinas, zona de 4,88 m) aunque la NBA **no es fuente todavía**; con las líneas FIBA sus dos entre 6,75 y 7,24 m saldrían triples. Falta, cuando se añada la fuente: que su conversor pliegue su pista de 28,65 × 15,24 m al marco conservando la distancia al aro, anclas de las burbujas de 45° fuera de su arco (las de hoy caen dentro) y comprobar con partidos reales que la zona de 2/3 coincide con la jugada (#1227).
  - Los informes de equipo, el scouting del rival y las asistencias (`assist_connections`) usan las mismas claves.

### Adaptador FBCYL a documento FEB (#445)
- **Adaptador a documento FEB (#445)** (`live_core/fbcyl_adapter.py`, `to_feb_document`): `{uuid, moves, stats}` → `{_id (= idMatchExtern), HEADER (equipos con `teamIdExtern`, local primero; `starttime` en el formato FEB; `source: "fbcyl"`), BOXSCORE (plantilla: la **licencia** de la jugadora, dorsal, nombre), PLAYBYPLAY.LINES, SHOTCHART con los tiros de las coordenadas (#446)}`. **Identidad estable (#1306)**: el motor y el paquete conocen a cada jugadora por su **licencia** y no por el `actorId` del partido (que FBCYL cambia en cada uno: antes una temporada eran 99 «jugadoras» con 1 partido cada una y el paquete no tenía baseline de nadie). La licencia es el `licenseId` de los movimientos de `msstats` y el `playerIdExtern` de las jugadoras del streaming (**el mismo número**: coincide en las 22 jugadoras de un partido real); una jugadora a la que ningún movimiento da licencia (un partido antiguo guardado sin ellas) conserva el id del partido.
  - Cada movimiento es una línea con acción FEB (`shoot`, `fthrow`, `rebound`, `lose`, `recovery`, `assist`, `blockshot`, `subst`, `foul`, `timeout`, `period`) y texto FEB
  - «Falta recibida» se descarta (es la misma falta vista desde la víctima), los rebotes ofensivo/defensivo son una sola línea `rebound` (el motor decide cuál es, como en FEB), `pf_count` es la cuenta de movimientos de falta de la jugadora, una técnica del banquillo o del entrenador se escribe como en FEB («(EQUIPO) Entrenador: FALTA Técnica.»), la falta lleva « Tiros libres: k» según su `idMove` (`fbcyl_moves.free_throws`; el acta completa escribe todas sus faltas con 531, que no lo dice) y se añade un «Comienzo del Cuarto N» por periodo.
  - Con ello el motor, el constructor de paquetes, el evaluador y el generador de demos funcionan igual con FBCYL (tienen un `Feed` por liga en `live_prep/game_sources.py`).
  - Sin shotchart las reglas de zonas no disparan y sin columna «Formación» la regla de formación queda apagada.
  - **Experimental**: el pbp lo anotan los clubes y tiene errores que el feed no corrige; los paquetes lo marcan con `competition_meta.data_quality = "experimental"`.
  - En directo, el mismo documento sale del streaming (`from_streaming`, #446; ver LIVE, *FBCYL en directo*).

## FIBA (fuente externa `fiba`; `_id` = `fiba:<gameId>`; #887, informe [evaluaciones/2026-11-18_fiba-cuadre.md](evaluaciones/2026-11-18_fiba-cuadre.md))
- Fuente: la ficha pública `fiba.basketball/en/events/<evento>/games/<id>-<equipos>` (Next: los datos van en los trozos `self.__next_f.push`; sin clave).
  - `fiba_page.parse_game` lee: `game` (`gameId`, `teamA`/`teamB` con `organisationId`, `gameDateTime` local, sede, `round`, `competition` con `ageCategory` y `gender` `Men`/`Women`)
  - `gameDetails.c[]` (un objeto `T_<organisationId>` por equipo con `Score`, `Periods` —`Q1`..`Q4` y **`OT1`, `OT2`… en las prórrogas**—, `Stats` con **los totales oficiales** y `Children[]` = un `P_<personId>` por jugador con su caja: `PTS FG2M/A FG3M/A FTM/A OR DR REB AS ST TO BS PF FD`, `TP` (`mm:ss` en pista), `PM`, `EFF`, `Starter`, `HasPlayed`)
  - las plantillas (`playersTeamA/B`: `personId`, nombre, dorsal, posición)
  - y `playByPlay.items.<periodo>.items[]` (`ac`, `txt`, `Time` restante, `SA`/`SB`, `oId` = equipo, `pId` = jugador, `p2Id`, `made`, `pts`, `x`, `y`, `order`; `"$undefined"` = ninguno).
- **Biografía (D3b-2)**: la ficha de cada partido lleva la plantilla del equipo con la biografía de cada jugador (`rosterA`/`rosterB`: fecha de nacimiento, altura en cm, nacionalidad, club), así que no hace falta la página del equipo.
  - Cada jugador de `BOXSCORE.TEAM[].PLAYER` guarda `birth` (`AAAA-MM-DD`), `height` (cm en texto), `nationality` y `club`; lo que la ficha no dice (la altura falta en algunos equipos, p. ej. 11 de 12 jugadoras sin altura en un partido femenino) queda `null`, nunca cero ni inventado.
  - Es un dato extra: una ficha sin ese bloque se lee igual con los campos vacíos.
  - El enlace con la persona de FEB (D3c) usará estos campos con la corroboración de #885.

### Códigos de evento y convenciones
- Códigos de evento: `P2`, `P3`, `FT`, `REB`/`TREB` (de jugador/de equipo, el texto dice ofensivo o defensivo), `ASS`, `ST`, `TO`/`TTO` (de jugador/de equipo), `BS`, `FOUL`/`RFOUL` (falta / falta recibida), `SUBST`, `TIMO`, `JB`, `JS`, `STARTP`/`ENDP`, `STARTG`/`ENDG`.
- **Convenciones comprobadas**: los totales de equipo de FIBA **incluyen** los rebotes del propio equipo (`T_OR`, `T_DR`, `T_REB`) y las pérdidas de equipo (`T_TO`)
  - una sustitución es **un evento** con `pId` (entra) y `p2Id` (sale) en el EuroBasket absoluto y **dos** (`in`/`out`) en formación
  - `HasPlayed` puede ser falso con minutos (usar los minutos)
  - la prórroga dura 5 min.

### Documento canónico
- Documento canónico (`fiba_canonical.to_canonical`): el de FEB con `_league: "fiba"` y ids `fiba:<id>`
  - `BOXSCORE.TEAM[].TOTAL` es la suma de **jugadores** (`ro`/`rd`/`rt` sin los de equipo) y `TEAMACTIONS` lo del equipo (juntos, la cifra oficial)
  - `PLAYER[].min` en segundos y el quinteto inicial en `sta: "*"` (lo lee la conciliación de minutos) y, como FEB, en `inn` = `1`/`0` (lo lee la reproducción del motor, `game_onoff`; los cuatro conversores externos, #1222)
  - las líneas de la jugada a jugada con los textos que lee el motor (`TIRO DE 2 ANOTADO`, `MATE`, `Faltas: n.`, `ENTRA/SALE DE PISTA`)
  - la «falta recibida» va en `logParam4` de su falta.
  - Sin `SHOTCHART` (las coordenadas no están llevadas a las zonas del motor).

## Convenciones de cálculo

### Rebotes y pérdidas (épica #347, #351, #372; FBCYL #373)
- **Rebotes y pérdidas** (épica #347, FEB: #351, #372): se cuentan los de equipo y solo se muestra ese cálculo.
  - Por equipo y partido, los rebotes del pbp (jugador + equipo; ofensivo = rebota el equipo que falló, siempre) son válidos si **no son menos** que los del boxscore (`ro` / `rd`, ORB y DRB por separado); si no, se usa el valor del boxscore y se marca `*_source`.
  - Igual con las pérdidas (el boxscore no incluye las de equipo).
  - Los rebotes reparados por el tracker solo afectan a las posesiones, nunca al ORB%.
- **FBCYL (#373)**: el boxscore de equipo (`stats.teams[].data`: `offensiveRebound`, `defensiveRebound`, `lost`) **incluye** los rebotes y pérdidas de equipo y los movimientos casi no los traen (ni un rebote de equipo en 17 partidos reales), así que el pbp queda por debajo en 23 de 34 equipo-partidos (ORB) y gana el boxscore: la misma regla («pbp si no es menos»), que aquí elige el boxscore casi siempre.
  - Puntos, tiros de campo y libres de los movimientos coinciden con la caja en 29-33 de 34.
  - Sin `starting` (todos `false`) ni shotchart: el quinteto inicial es quien tiene un «Entra al campo» a las 0:00 del 1.er periodo (`fbcyl_starters`) y `pts_paint` es `None`.
  - `DERIVED` de FBCYL (lo leen las agregaciones de temporada, las rutas `/possessions` y la web «Análisis pbp», #432: agrupan por `ext_id` y toman el nombre de `stats.teams`; los partidos no fiables se excluyen y se cuentan como en FEB) lleva `id` = `teamIdIntern` (el de los movimientos) y `ext_id` = `teamIdExtern` (el estable), y los minutos del partido salen de `periodDurationList`.

### Dorsal (#599)
- **Dorsal (#599)**: las líneas del pbp **no llevan el dorsal** de quien actúa (`idPlayer`, `idLicense` y `logParam1..10` no lo son; lo que parece coincidir son valores pequeños como el del tiro).
  - Lo llevan el `no` de `BOXSCORE.TEAM[].PLAYER[]` —en los partidos terminados siempre; en el **directo de 2ª y 3ª FEB no** (solo `{id, name}`), sí en el de la LF Challenge— y cada tiro de campo de `SHOTCHART.SHOTS[]` en `player` (**número**, con `team` 0/1, `quarter`, `t`, `m`):
  - `live_core/jerseys.py` los cruza con los intentos de campo del pbp por (cuarto, reloj, equipo, resultado) para saber el número de cada jugadora (4.747 de 4.747 parejas correctas en 235 partidos de 2026/27).
  - Las faltas del pbp llevan además en `logParam4` la licencia de quien las recibe (#593).

### Posesiones, calidad y fiabilidad
- **Posesiones**: recuento exacto del tracker (`src/live_core/possessions.py`); los tiros libres técnicos no son posesión.
  - El nivel de calidad del partido (`quality_level`: ≤ 4 roturas de alternancia `ok`, 5-7 `doubtful`, ≥ 8 `unreliable`) es solo **informativo**.
  - Un partido es **fiable** (`reliable`, #390) para las cifras que dependen de las posesiones si **no más del 10 % de sus puntos** se anotan en posesiones de origen desconocido (`unknown_pts_pct`: al feed le falta el evento que cerró la posesión rival) **y** su recuento exacto no discrepa más de un 10 % de la estimación.
  - Con 1.733 partidos esto excluye 5.
  - **Líneas repetidas** (partido 2536129): las que el feed repite literalmente (mismo número y contenido) se descartan al leer los eventos (`game_events`); mismo número con contenido distinto es una corrección y se conservan ambas. El análisis marca `rebounds_coherent` = `orb + drb ≤ rebotes de box + rebotes de equipo del pbp` (informativo, no se persiste en `DERIVED`; la regla por métrica de #351 no cambia; #1123).
  - Se usa la **estimación** `FGA − ORB + TOV + 0.44·FTA` (`estimate_possessions`, con los rebotes y pérdidas ya validados) en los partidos no fiables o sin pbp (ambos equipos usan la misma fuente), y las cifras por origen, por cuarto, situaciones y tiempos muertos los dejan fuera (`Excl.` en la web).
  - **Límite de los datos**: las roturas vienen de errores de anotación del propio feed que no se pueden reconstruir sin vídeo; el boxscore y el PDF se calculan con los **mismos eventos**, así que cuadran con el pbp (número de líneas, rebotes por jugadora) pero **no validan la atribución**.
  - Esa estimación es el único respaldo: los pipelines de temporada, la evolución y la ingesta histórica la usan con 0,44 (solo FBCYL conserva 0,45, #373).
  - `team_game_possessions` (`src/pbp/game_possessions.py`) lo calcula por partido y `DERIVED` lo guarda.
  - Ritmo: posesiones por 40 minutos **jugados**, prórroga incluida, en todas las competiciones (#1174): FEB por `HEADER.QUARTERS`, FBCYL por `stats.period` (5 min por periodo pasado el cuarto). Una sola definición, `pbp.game_possessions.game_pace` (las posesiones de `DERIVED`, o la estimación de la caja si no hay), que la web reproduce desde las filas (`gameLog.gamePace`), el paquete live (`pace_per_40`) y el informe de scouting usan. TOV% `TOV/(FGA+0.44·FTA+TOV)` · FTr `FTA/FGA`.

- **FTr** (tiros libres intentados por tiro de campo) es un **porcentaje** en todas las tablas y publicaciones (`config/formulas.json`: `free_throw_rate`, escala 100; como eFG%, TOV% y ORB%, #1166): temporada, jugadoras, quintetos y IN/OUT (un decimal) y análisis de partido (dos); lo escribe la web con un decimal y `%`. Los factores del motor live (`live_core.four_factors`, `forecast/factors.ts`, el informe de scouting) trabajan con la **razón 0-1** por dentro, porque pesan diferencias; solo la muestran ×100.

### Filas del contrato de la web (`run_local_export.py`, #327)
- **Filas del contrato de la web (`run_local_export.py`, #327)**: una por equipo y partido con lo que lee el `$group` de temporada.
  - **Lo que la fila dice de sí misma (#1164)**: `export.normalise_team_row` añade a cada fila de equipo su `league` (`feb`, `fbcyl` o la fuente externa), `real_possessions` y `possessions_per_40` de los dos lados (`opponent_…`) y `total_rebounds` / `opponent_total_rebounds` (FEB: defensivos + ofensivos; FBCYL: el total de su boxscore). Los lectores (`aggregateTeams.ts`, `evolution.ts`, `gameLog.ts`, `market/advanced.py`) ya no distinguen FBCYL porque la fila traiga `fouls`: leen `league` (`isFbcylRow`; una fila publicada antes, sin `league`, se lee con la regla antigua hasta la siguiente publicación). `possessions` no cambia (por 40 min en FEB, real en FBCYL): el contrato solo crece. Los productos son los de los lectores y en su orden (`posesiones × (minutos / 40)`, `posesiones × (40 / minutos)`): ninguna cifra publicada cambia.
  - En FEB, `possessions` va **reescalada a 40 minutos** (`possessions_per_40`: un partido con prórroga cuenta menos por fila) y la fila lleva `game_minutes` (40 + 5 por prórroga, #672) para que quien necesite la cuenta cruda —Evolución— la recupere (`possessions × game_minutes / 40`); las filas publicadas antes de #672 no la traen y se leen como 40.
  - **Registro único de fórmulas (#1153)**: `config/formulas.json` define cada tasa de equipo una vez (`scale·(num)/(den)`, combinaciones lineales de contadores: puntos, tiros, `fta`, rebotes propios y del rival, posesiones propias `poss` y del rival `opp_poss`); lo leen `src/stats/formulas.py` (`evaluate`, `mongo_expression`: los pipelines de temporada FEB, FBCYL y del rival y los campos por partido), `frontend/src/lib/formulas.ts` (alias `@config`: tabla de Equipo, Multifase, Evolución) y el vector `tests/formulas/vector.json` (fórmulas de manual, independiente del registro). Una tasa con denominador 0 es `None` (0 en las tablas, `None` por partido).
    - Las que antes diferían y ahora son una: **TOV%** = `TOV/(FGA+0.44·FTA+TOV)` en Equipo, Multifase, Evolución y consistencia (antes TOV/posesiones); **ORB%** = `ORB/(ORB+DRB rival)` y **DRB%** = `DRB/(DRB+ORB rival)` también en Multifase (antes sobre los rebotes propios); **DRtg/DER** = puntos recibidos / posesiones del **rival** también en Multifase y por partido (antes las propias); **ROB%** y **TAP%** = robos o tapones × 100 / posesiones del **rival** en todas partes (decidido el 27/11/2026: Equipo usaba las propias, la tasa por partido de TAP% usaba los 2PA rivales). AST% (`assist_rate`) y ORtg siguen sobre las posesiones propias.
    - Multifase suma además `opponent_possessions` y `opponent_rebounds_off/def` de cada fase.
  - **Esquema de periodos (#1131)**: los documentos canónicos externos dicen su regulación en `HEADER.PERIODS` (`{regulation, minutes}`; NCAA masculina 2×20, `ncaa_canonical`); FEB y FBCYL no lo traen y son 4×10. `game_minutes` (Mongo), el tiempo transcurrido de cada jugada (`live_core.events.parse_line`), el fin de partido (la reproducción de `game_onoff`: IN/OUT, Combinaciones y Rotaciones) la conciliación de minutos y, desde #1209, el tracker de posesiones (`track(..., scheme)`: dónde empieza y acaba cada periodo), los minutos del partido de `analyse_game` (`game_minutes`), las ventanas de inicio y fin de periodo (`situation_stats`), los tiempos muertos del último minuto (`timeout_effects`) y el reloj de las filas de posesiones (`possession_core`) lo leen de ahí; cada prórroga son 5 min. En `DERIVED.TEAM[].periods` cada periodo lleva sus minutos (20 en una mitad) y la prórroga va marcada `ot: true` (#1101: en un partido en mitades es el periodo 3); el pipeline de periodos de los informes y la web agrupan en `OT` lo marcado y, en partidos guardados antes de la marca, todo periodo posterior al 4.º. Antes dos mitades contaban 30 minutos: ritmo un 33 % alto y ORtg/DRtg un 25 % bajos. Los documentos ya archivados de NCAA masculina no traen `PERIODS` hasta que el refresco los vuelva a pedir y convertir (`NcaaSource.refetch_filter`, OPERATIONS; #1195); el vector completo `web_data_ext` incluye un partido real de NCAA masculina (2×20 = 40 min). La app live sigue con 4×10 por defecto (`FEB_SCHEME`: las fuentes externas no pasan por la app; sus reglas de reloj, `clutch` y el resumen por periodo, no reciben esquema).
  - **Ratings con posesiones reales (#1154)**: ORtg/DRtg y las tasas por posesión (AST%, ROB%, TAP%, TOV%) dividen entre la cuenta **real** (`possessions × game_minutes / 40`: `total_possessions` en la temporada); solo el **ritmo** va por 40 min (`pace_possessions` = suma de `possessions` por fila, y `possessions_per_game` = `pace_possessions / partidos`). Antes dividían los puntos reales entre posesiones reescaladas y un partido con una prórroga inflaba ORtg/DRtg un 12,5 %. **FBCYL (#1155)**: sus filas llevan las posesiones **reales** (`DERIVED` o estimación) y `game_minutes` (suma de los cuatro `stats.periodDurationList`, p. ej. 4×8 = 32 en minibasket; 40 si la lista no da cuatro cuartos reales; sin prórrogas, porque los pipelines no leen `moves`); el ritmo es `real × 40 / game_minutes` (`pace_possessions`, `possessions_per_game`, `pace`) y los ratings dividen entre la cuenta real. Evolución FBCYL (Python y `evolution.ts`) lee `DERIVED` como las tablas de temporada. Los quintetos y el IN/OUT de FBCYL siguen con la estimación del boxscore (pendiente). Las tasas por partido del consistency (`oer_game`...) dividen entre la cuenta real (`real_poss`).
  - FBCYL no reescala.
  - **Un dato que la fuente no da es `null`, no 0 (#1132)**: en las filas de jugador de la web `pllss` (+/-), `rf` (faltas recibidas) y `val` (valoración) son `null` cuando el documento no las trae —ninguna fuente externa escribe `pllss`; NCAA deja `rf` y `val` vacíos—, y `player_game_fields` ya no las rellena con «0». La web suma solo los partidos que lo traen (`null` si ninguno) y promedia sobre ellos: `total_pllss`, `pllss_per_game` y `valoracion_per_game` salen `null`, la pantalla escribe «—» y los cuartiles los saltan. Un 0 real sigue siendo 0. FEB y FBCYL traen los tres, así que sus cifras no cambian. El oráculo de Python suma los nulos como 0 (`$sum`), pero solo se compara con FEB (vectores).

### Fecha de un partido FBCYL (#681)
- **Fecha de un partido FBCYL (`stats.time`, #681)**: hoy `Oct 3, 2026, 6:30:00 PM` (coma tras el año y un espacio fino, U+202F, antes de `PM`); antes `Oct 4, 2025 7:00:00 PM`.
  - **No existe `stats.startDate`** en los documentos.
  - Los pipelines la leen con `aggregation/fbcyl_date_expr.py` (acepta las dos grafías; `$dateFromString` no tiene `%I`/`%p`, así que la hora se suma a mano al día) y Python con `utils.time_utils.fbcyl_game_day`.
  - Los fixtures de FBCYL usan la grafía actual.

### Zonas: valoración relativa (#760)
- Zonas: valoración **relativa a la distribución de la competición** (`shotcharts/zone_rating`, #760): la referencia de cada zona es el % de acierto de cada equipo (de cada jugador si se pide un jugador), ponderado por sus intentos (cuantil por la inversa de la cdf ponderada)
  - `above` por encima del cuartil superior, `below` por debajo del inferior, si no `average`
  - sin mínimo de tiros (cada entidad pesa lo que tiró; < 10 tiros = `low_sample`, solo un aviso)
  - también `percentile` y `league_pct` (suma de las entidades).
  - Con 2 equipos los cuartiles coinciden con los extremos (esperado).
  - Gemelo en `localdata/shots.ts`, paridad con `tests/local_vectors/shots_*.json`.
  - Zonas: 10 (ver `src/live_core/zones.py`, paridad con `src/shotcharts/detailed_zones.py`); en esta geometría la pintura (`zona`) concentra ~31 % de los tiros y las esquinas ~1,5 % (límite de los datos de origen).
