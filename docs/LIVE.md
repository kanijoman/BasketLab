# Motor de partido en vivo (para Claude)
Objetivo: durante un partido FEB, mostrar métricas y **alertas con propuestas** (quién entra por quién) en segundos. El motor es **biblioteca estándar** y corre en la tablet Android con **Pyodide**; BasketLab genera antes un *paquete de preparación* con la temporada. Formatos: [DATA_FORMATS.md](DATA_FORMATS.md).
## Mapa del documento
- `## Módulos`, `## Boxscore en vivo` -> qué hace cada módulo de `src/pbp`, `src/live_core`, `src/live_prep`; de dónde salen val/adv/dev/dorsal del boxscore.
- `## App Android`, `## Modo en directo de la app`, `## Demos de la app`, `## Interfaz de la app live`, `## Versión y actualización de la app` -> cómo es la app (capas, FEB en vivo, pestañas, actualización).
- `## Grabador del feed en directo`, `## Grabación reproducible`, `## Grabación local del directo y FBCYL en directo`, `## Retraso del feed` -> grabar y reproducir feeds; FBCYL en directo; latencia y sondeo.
- `## Lista de partidos del equipo`, `## Paquete .bpkg`, `## Publicación automática de paquetes`, `## Plantilla de FEB` -> calendario, formato y cifrado del paquete, índice, jornadas, acceso por alcances, roster.
- `## Feedback de la 0.3.2 en el motor`, `## Feedback de la 0.3.3 en el motor`, `## Feedback de la 0.3.2 en la app` -> cambios por feedback del staff (resumen de cuarto, parciales, flujo de Partidos).
- `## Feedback del staff`, `## Registro de eventos y ventanas`, `## Tiempos muertos FIBA y fase del partido` -> valoración de alertas, `LiveGame.log` y `windows.py`, `timeouts.py`, `game_context.py`.
- `## Reglas de alertas` (### por familia, tablas R/P/G/Z/J/V/F/T/C/W), `## Modos de alertas`, `## Alineación indebida`, `## Textos de las alertas`, `## Quinteto en pista y paradas` -> umbrales y comportamiento de cada regla.
- `## Probabilidad de victoria`, `## Ritmo del partido`, `## Posesiones` -> `win_prob`, palancas, calibración; `PaceModel`; tracker de posesiones.
- `## Evaluador de reglas`, `## Informe de scouting del rival`, `## Análisis post-partido` -> `rule_evaluation`, `scouting_report`, `postmatch`.
- `## Datos`, `## Verificado`, `## Pruebas`, `## Límites y pendientes`, `## Canario de formato FEB`, `## Pantalla Partido y partidos finalizados` -> snapshot, paquete, severidades; vectores y CI; límites conocidos.
- Historia (incidentes, «antes/ahora», cronología por issue): [historia](evaluaciones/2026-11-27_historia-live.md).

## Módulos: src/pbp, src/live_core, src/live_prep (piezas del motor)

### src/pbp: parsers sin BD
- `src/pbp` (`game_events` (eventos normalizados de un documento), `period_scheme` (`scheme_of`: periodos del documento, `HEADER.PERIODS`; NCAA masculina 2×20, el resto 4×10; `live_core.clock.Scheme` con `period_length`/`period_start`/`elapsed_seconds` opcionales, #1131), `possession_core` (filas de posesiones a partir del tracker de `live_core`) y `possession_quality` (contadores del pbp para auditarlo contra el boxscore)): parsers sin BD; la lógica de posesiones y rebotes vive en `live_core`.

### src/live_core: entrada, análisis, paquete y pruebas (stdlib)
- `src/live_core` (stdlib; test de frontera con `pymongo/numpy/requests…` bloqueados):
  - Entrada: `clock` (periodos 4×600 s, prórrogas 300 s; FEB da tiempo **restante**), `events` (línea PBP → `Event`), `state` (`LiveGame`: marcador, faltas, tiros, rebotes ORB/DRB inferidos, minutos, **stint** con crédito de descanso —media parte reinicia, cuartos acreditan 90 s, #930—, log de eventos `[elapsed, team, kind, value, player]`, ver *Registro de eventos y ventanas*), `shots` + `zones` (zonas de tiro, familias), `engine` (`LiveEngine.update(doc)`: incremental, reconstruye si cambia el historial; reloj de la cabecera; cada línea se lee una vez por su contenido, #1179).
  - Análisis: `fbcyl_adapter` (partido FBCYL → documento FEB, #445, y **en directo desde el streaming, #446**: vive aquí porque la tablet solo lleva `live_core`; ver DATA_FORMATS y *FBCYL en directo*),
    - `boxscore` (la tabla de la pestaña Boxscore, #593; ver *Boxscore*),
    - `jerseys` (el dorsal de cada jugadora leído del shot chart, #599; ver *Boxscore*),
    - `advanced_stats` y `advanced_ratings` (las fórmulas de la estadística avanzada individual de la web, que viven aquí para que el boxscore en vivo calcule **lo mismo**; `src/stats` las reexporta),
    - `four_factors` (las fórmulas: pesos de Oliver, posesiones estimadas, factores, encogimiento al prior; las usan también los pipelines de temporada y las secciones de `web-data`) y `four_factors_model` (el modelo del partido en vivo, que lee `RuleConfig`: palanca principal y proyección; aparte desde #945 para que ajustar un umbral de las reglas no recalcule `web-data`),
    - `events_fbcyl` (movimientos de FBCYL como el mismo `Event`) y `fbcyl_moves` (qué es cada movimiento por su `idMove` y qué falta es, con la palabra de FEB; la única tabla, la leen `events_fbcyl` y `fbcyl_adapter`, #1439; códigos en DATA_FORMATS),
    - `lexicon` (las palabras que concuerdan con el género de la competición, #475: `rule_config.gender`, masculino neutro si no se dice),
    - `version` (hash del motor para el «Acerca de» y **`REPLAY_COMPAT`**, el número con el que la app sella lo que guarda —partidos finalizados y grabaciones, #562—: se sube a mano, aquí y en `feed/replayCompat.ts`, cuando un cambio hace poco fiable la revisión de lo guardado antes; la app avisa de esos partidos y propone eliminarlos),
    - `coherence` (las alertas no se contradicen, #568: algunas toman una **postura** sobre un tema —ritmo subir/bajar, rotación mantener/cambiar; `stance_of` es una tabla por regla—; una alerta con la postura **contraria** a otra dicha hace menos de `conflict_window_s` = 300 s espera (no se da por dicha: vuelve si sigue valiendo) salvo que sea más grave, y entonces avisa «Cambia lo dicho antes (…)»),
    - `fouls` (qué es cada falta y qué trae: el único sitio que lee la palabra del feed, cuáles cuentan para el bonus y si una jugadora está descalificada, con el reglamento FIBA de octubre de 2026; ver *Revisión de las reglas actuales* y *Sanciones, tiempos muertos y faltas en el cierre*, #1441, #1451),
    - `scoresheet` (qué apunta el acta, #1440: la **básica** de FBCYL —todas sus competiciones menos Primera Nacional Femenina— no lleva rebotes, asistencias, robos, tapones, faltas recibidas ni más pérdidas que las de las faltas en ataque, y un cero de esos no es un cero. Se reconoce en el partido: ningún rebote tras `SHOTS_WITHOUT_REBOUND` = 20 tiros de campo entre los dos (en las 6.138 actas completas del archivo el primero llega como muy tarde tras 13); el primer rebote la hace completa, y si nadie del paquete tiene un rebote en la temporada se da por básica desde el salto. Entonces `analysis.scoresheet = "basic"`, no se evalúan `NEEDS_FULL` (`turnover_streak`, `game_flow_windows`, `own_orb_player`, `static_offense`), los factores `tov` y `orb` no puntúan ni son palanca (`four_factors.missing`), el resumen de periodo y el informe no hablan de ellos, y las posesiones son una estimación sin rebotes ni pérdidas: sirven para compararlas con las habituales, contadas igual, no como valor absoluto),
    - `score_settle` (el play-by-play llega **detrás del marcador**: las reglas de acciones recientes —rachas de tiro, parciales, sequías, pérdidas seguidas, tiempos muertos— esperan mientras la cabecera (`snapshot["scoreboard"]`, los puntos de `HEADER.TEAM.pts`) tenga puntos que el log aún no tiene, y hablan en el sondeo siguiente si lo visto sigue valiendo, #564, #1443; mismo patrón que `lineup_settle`),
      - el **resumen de cuarto** también espera, a 0:00, a que cabecera y log digan lo mismo (su marcador sale de una y su parcial del otro); cuando el reloj de la cabecera pasa al 10:00 del cuarto siguiente (10-100 s después) se dice igual;
      - la diferencia **normal** es lo que han diferido siempre en los últimos `log_lag_max_s` = 90 s de juego (`ScoreLag`): una corrección de la mesa (3 de 6.120 partidos FEB) deja de esperarse, y solo cuenta lo que haya por encima de ella;
      - medido en las dos grabaciones reales, sondeando cada 10 s: la cabecera va una canasta por delante en 26 de 1.324 sondeos, tres seguidos como mucho; la espera no quita ni retrasa ningún aviso, y con sondeos cada 2,5 s evita un «Sin canasta de campo en 3:13» dicho con el triple ya en el marcador;
      - los documentos simulados (`truncate_doc`, `eval_feed` y las demos que salen de él) llevan en la cabecera los puntos de sus líneas (`replay.running_score`), nunca el marcador final;
    - `score_text` (cómo se escribe un marcador en los avisos: **como el marcador del partido, el equipo local primero**, con la diferencia siempre para nosotros — «22-24 (+2 para nosotros)» si el local es el rival —, y en el resumen de cuarto el marcador de la cabecera de FEB cuando el log no coincide, sin lo que ya sea del cuarto siguiente, #560, #1443),
    - `summary_cause` (las claves del resumen de un cuarto que **explican**: causa de la ventaja y faltas de equipo, #485, #487),
    - `possessions` y `possession_types` (tracker de posesiones, una sola máquina de estados para live, scouting y estadísticas; ver *Posesiones*),
    - `pace` (ritmo del partido en posesiones/40 min, +/- sobre el ritmo habitual propio y del rival y proyección final; ver *Ritmo*),
    - `profiles` (tasas por 40', roles inferidos por z-score, `impact40`),
    - `recommender` (relevos de rol parecido y quinteto equilibrado),
    - `proposals` (tipos de propuesta que no son relevos: `timeout` y `tactic`), `rules_fouls`,
    - `rules_team` (faltas propias, bonus y faltas del rival),
    - `rules_run` (parcial rival y pérdidas; ver *Revisión de las reglas actuales*),
    - `rules_lineup` (mínimo de jugadoras de formación en pista; ver *Alineación indebida*), `rules_rotation` (índice de fatiga),
    - `rules_rest` (descanso de las importantes en partido decidido; ver *Descanso en partido decidido*),
    - `rules_streaks` (rachas de tiro de equipo; ver *Rachas de tiro de equipo*),
    - `rules_flow` (sequías, parciales y conteos en ventana; ver *Reglas de flujo del partido*),
    - `rules_players` (jugadores en racha y jugadora clave rival; ver *Jugadores en racha y jugadora clave rival*), `rules_discipline` y `rules_timeouts`,
    - `rules_timeout_review` + `timeout_review` (**aviso de cada tiempo muerto, propio o rival, con el análisis de los 2 minutos anteriores y posteriores**, 23/10/2026; ver *Tiempos muertos*) (sanciones, faltas en el cierre y presupuesto de tiempos muertos; ver *Sanciones, tiempos muertos y faltas en el cierre*),
    - `rules_closing` y `rules_summary` (cierre, ventaja, ritmo y resumen de cuarto; ver *El cierre, el resumen y el ritmo*),
    - `lineups` y `rules_plusminus` (quintetos y +/- en vivo; ver *Quintetos y +/- individual en vivo*),
    - `rules_zones` (zonas propias y del rival; ver *Zonas de tiro propias y del rival*),
    - `clutch` (analítica clutch por jugadora; ver *Analítica clutch por jugadora*),
    - `version` (versión del motor: hash de sus fuentes; ver *Interfaz de la app live*),
    - `lineup_settle` (cuándo fiarse de quién está en pista; ver *Quinteto en pista y paradas*),
    - `recording_builder` (grabación incremental de un feed en el formato de `recorded_feed`; ver *Grabación local del directo*),
    - `postmatch` y `postmatch_text` (informe post-partido: evolución, parciales con su explicación, quintetos, lo bueno y lo mejorable y las alertas del partido; ver *Análisis post-partido*),
    - `recent_timeout` (sin tiempo muerto tras otro reciente; ver *Feedback de la 0.2.5 en el motor*),
    - `win_prob` (probabilidad de victoria en vivo; ver *Probabilidad de victoria*), `rules_four_factors`,
    - `rules_rival` (jugador rival "haciendo daño" y zonas),
    - `windows` (estadísticas de una ventana del registro, sequías, rachas de tiro y causas de un mal tramo),
    - `timeouts` (presupuesto FIBA, último tiempo muerto y episodio),
    - `game_context` (fase del partido y ajuste de severidad; ver *Tiempos muertos FIBA y contexto del partido*),
    - `advice` + `advice_types` (`AdviceEngine.evaluate/analyze`, dedupe y re-armado; `RULES` = lista de `(id, regla)`),
    - `config` (`RuleConfig`: **todos** los umbrales y el interruptor `rules_off`; `RULE_IDS`).
  - Paquete y pruebas: `package` (`PreparationPackage`, JSON canónico + SHA-256 + versión), `replay` (`truncate_doc`, `ReplayClock`),
    - `fake_feb` (servidor FEB simulado; con `--recording` reproduce una grabación real),
    - `recorded_feed` (`RecordedFeed`: reconstruye el documento que FEB servía en cada segundo de una grabación empaquetada),
    - `vectors` (ejecutor de vectores compartidos),
    - `session` (`LiveSession`: paquete + motor + alertas en un objeto; entradas `*_json` para Pyodide: `start_json(paquete, modo)`, `set_mode_json`, `load_replay_json`, `replay_json`, `update_json`; replay de un partido terminado a cualquier segundo).

### src/live_prep: game_sources, level_gap, package_builder, evaluador, crypto
- `src/live_prep`: (`game_sources.games_of_sources` entrega los partidos **por fecha de juego** —`_id` de desempate, fecha ilegible al final—, no por `_id`: el rating Kalman depende del orden, #854; lee primero solo `_id` y fecha y luego cada partido uno a uno) `roster_fetcher` (plantilla de FEB: quién es jugadora de formación; ver *Plantilla de FEB en el paquete*),
  - `package_builder` (reproduce los partidos con `LiveEngine`: mismas definiciones que en vivo; `SeasonAccumulator` acumula **todos** los equipos y da el paquete de cualquier pareja con los partidos añadidos hasta entonces), evaluador de reglas (`rule_evaluation` + `eval_cli`, `eval_source`, `eval_feed`, `eval_labels`, `eval_metrics`, `eval_coach`, `eval_report`; ver *Evaluador de reglas*),
  - `db_source` (lee Mongo con proyección incl. `SHOTCHART.SHOTS`),
  - `game_sources` (**de dónde salen los partidos de un paquete, #456**;
  - un `Feed` por liga, FEB y FBCYL, y una colección solo se mezcla con las de su liga: la colección del partido más todos los partidos de sus dos equipos en el resto de colecciones FEB de la misma temporada —fase de grupos de la Copa, su liga, 1ª FEB para un rival de otra categoría—;
  - esos partidos alimentan las tablas de los equipos, las bases de liga —`league_rates`, dispersión, zonas,
  - `sample_games.league`— salen de la colección propia, **salvo en una eliminatoria o play-off** (`is_knockout`: «Play-offs», «Eliminatorias»…, #464): ahí la liga es **toda la competición y temporada** (fase de grupos de la Copa, grupos regulares de una liga antes de sus play-offs; fuente de liga aunque no tenga partidos de los equipos), porque un cruce tiene 1 partido por equipo;
  - los grupos A/B de 2ª FEB siguen siendo ligas distintas;
  - `category_strength` y `level_gap` (**equipos de divisiones distintas, #464**: cada partido lleva la división del catálogo de su colección —`LEVEL_KEY`—, la de un equipo es donde juega la mayoría de sus partidos y, si los dos difieren, el paquete lleva `baselines.cross_division` y el prior de matchup se corrige: el rating neto del prior se **desplaza `LEVEL_GAP_NET_RTG` = 20 por 100 posesiones por división de diferencia** (calibrado el 22/10/2026, #503, con 58 partidos de Copa entre divisiones de 2024/25 a 2026/27: +23,0 ± 2,3;
  - se usa 20 a propósito porque la temporada en curso sale menor y sus ratings son ruidosos;
  - sin constante, se reduciría a la mitad) y los Four Factors, sin unidades que mover, se reducen siempre a la mitad;
  - `python -m src.live_prep.level_gap --season 2026 --season 2025 --season 2024` repite la estimación (cada temporada se carga con `run_refresh.py --config` de Copa, Primera FEB y Segunda FEB;
  - Tercera FEB solo hace falta si juega la Copa);
  - la app lo avisa en el panel del paquete), un partido en dos colecciones cuenta una vez; si falla el listado, solo la propia.
  - Límite: el ajuste es lineal por división y se calibró casi solo con 2.ª–1.ª FEB (55 partidos; 3.ª–2.ª, 3), `sample_games` deja ver la muestra),  `package_crypto` (AES-256-GCM + PBKDF2, compatible con WebCrypto),
  - `recording_pack` (empaqueta una grabación en un fichero pequeño).

## Boxscore en vivo (#593, 0.4.2): analysis.boxscore, dorsal, val/adv/dev, +/-

### analysis.boxscore, dorsal (jerseys) y last_stat
- `analysis.boxscore = {jugador: {val, adv, dev, no}}` (`boxscore.build`, en cada actualización; vacío si el estado no es el de la máquina de estados).
  - Más campos del estado: `players[*].fd` (**faltas recibidas**), `players[*].no` (**dorsal**, texto: «04» conserva el cero; sale del `no` del boxscore del documento —lo trae el adaptador FBCYL, **el directo de FEB no lo trae**— y `build` lo completa con el `dorsal` de `tables.roster` del paquete, que gana el del documento; sin ninguno, `null`, y un 0 es un dorsal).
  - **De dónde sale el dorsal, por prioridad (#599)**: 1) el `no` del boxscore del documento (el adaptador FBCYL y la LF Challenge lo traen; **el directo de 2ª y 3ª FEB no**);
  - 2) el **leído del shot chart del partido en curso** (`jerseys.infer_numbers`: el pbp no lleva dorsal, pero cada tiro de campo del shot chart lleva el número —`player`— con equipo, cuarto, reloj y resultado;
  - se cruza con los intentos de campo del pbp por (cuarto, reloj, equipo, anotado) y solo se vota cuando la clave es inequívoca —mismas líneas que tiros y un solo jugador—, gana el número más votado y un empate no dice nada;
  - sobre los 235 partidos de 2026/27 salen 4.747 parejas y **las 4.747 coinciden con el boxscore oficial**, para el 94,6 % de las jugadoras con minutos —las demás no tiraron—;
  - la jugadora lo tiene desde su primer tiro de campo);
  - 3) el `dorsal` de `tables.roster` (plantilla actual de FEB);
  - 4) el `dorsal` de `tables.players`/`rival_players`, **el que llevó en su último partido de la temporada** (el publicador lo guarda al reproducir los partidos, aditivo; llega a las jugadoras del filial que no están en la plantilla).
  - La inferida va antes que las del paquete porque en el 1,3 % de las jugadas el dorsal cambia entre partidos.
  - **Efecto colateral** (medido el 27/10/2026, [estudio](evaluaciones/2026-10-27_zonas-por-jugadora-2a-3a-feb.md): `rival_player_zone` da 1,6 avisos por equipo-partido en 2ª/3ª FEB y las jugadoras avisadas tiran 1,09 pts/tiro después frente a 1,00 de media, sin distinguirse del ruido; se deja como está y se revisa con el feedback):
  - ese mismo mapa número→jugadora alimenta las **zonas de tiro por jugadora** (`zone_players`, regla `rival_zone_player`), que en el directo de 2ª/3ª FEB no se podían atribuir (0 jugadoras con zonas en los dos equipos de 2536311):
  - `ShotTracker` guarda los tiros y atribuye a cada jugadora con el mapa de cada momento, así que los tiros vistos antes de conocer el número también cuentan y `snapshot.last_stat = {seq, player_id, team_id, keys, also}` (la última acción que cambió el boxscore de alguien: `keys` son las columnas que cambiaron, también `on_court` en una sustitución; `also` el jugador que recibe una falta;
  - `seq` crece con cada una y la pantalla lo usa como clave del resaltado, determinista tras saltos y reinicios).

### Faltas recibidas, val, adv, dev y +/-
- **Faltas recibidas**: en FEB la línea `foul` lleva en `logParam4` la **licencia** de quien la recibe y la licencia de cada jugador sale de las demás líneas (`idLicense`); `LiveGame` guarda licencia→jugador y cuenta por licencia, y **resuelve en el snapshot** (no al leer la línea: el que recibe puede no haber hecho nada aún).
  - En FBCYL `fbcyl_adapter` emparejaba «Falta recibida» con su falta (siempre contiguas y con el mismo reloj, en cualquier orden: 37 y 37 en una partida real) y ya no la descarta: la pone en `logParam4` de la línea de la falta y la licencia de FBCYL es el id del jugador.
  - Contrastado con el PDF oficial (`tests/fixtures/feb_pdf_player_ground_truth.json`, 4 partidos, 90 jugadores): faltas cometidas y recibidas **exactas en todos**.
- **`val`**: la valoración del PDF FEB (puntos + rebotes + asistencias + robos + tapones + faltas recibidas − tiros de campo fallados − tiros libres fallados − pérdidas − faltas cometidas) **sin descontar los tapones recibidos** (no vienen en la línea del tapón; decisión del usuario): es el Val del PDF más los tapones recibidos del jugador; exacto en 87 de 90 jugadores y nunca a más de 1 (el pbp y el boxscore oficial difieren en una acción en algunos jugadores).
- **`adv`**: las 15 columnas de la estadística avanzada de la web (Usg%, ORtg, DRtg, NetRtg, eFG%, TS%, FTr, 3Pr, %AST, %TO, %ROB, %TAP, %RD, %RO, PIE%) con el **mismo código** (`advanced_stats.AdvancedStatsCalculator`) aplicado al partido en curso: los minutos del equipo (`team_minutes`) son los que han jugado sus jugadores (no 200 por partido) y las posesiones del rival las exactas del tracker (la estimación de `four_factors` sin ellas).
  - `None` con menos de `boxscore_min_seconds` (120 s) de partido del jugador, en los porcentajes de tiro sin tiros y en ORtg/DRtg cuando falta con qué calcularlos.
- **`dev`** (degradado de color de la pestaña): cuánto se aleja cada columna de **lo que el paquete dice que ese jugador hace en sus minutos**, en [−1, 1] con el signo de «bueno» (pérdidas y faltas, invertidas).
  - Esperado = tasa por 40 min (`tables.players`/`rival_players`: `impact40`, `rates`, `pf_per40`, `ft_pct`) × segundos / 2400; ruido de un recuento √(esperado + 1) (el paquete trae la media del jugador, no su dispersión), el de un porcentaje el binomial; se satura a `boxscore_z_max` (2) ruidos.
  - Columnas con promedio comparable: `pts`, `fg3m`, `ftm`, `orb`, `drb`, `reb`, `ast`, `stl`, `blk`, `tov`, `pf`, `efg`, y desde #699 `ts` y `ftr` (referencia: `impact40`/`rates` del paquete).
  - La estadística avanzada se colorea con la desviación de su equivalente: %AST→`ast`, %ROB→`stl`, %TAP→`blk`, %RD→`drb`, %RO→`orb`, %TO→`tov`, TS%→`ts`, FTr→`ftr`, eFG%→`efg`.
  - **Todo lo demás, contra su temporada (feedback de la 0.5.2: «sigue habiendo campos no coloreados»)**:
  - el paquete trae en cada fila de `tables.players`/`rival_players` lo que faltaba (`live_prep.season_figures`: `fd_per40`, `pm_per40`, `val_per40`, `val_gross_per40`,
  - `fg2_pct` y `fg_pct` contraídos a la liga como `ft_pct`,
  - `min_share` y `adv` = Usg%, ORtg, DRtg, NetRtg, 3Pr y PIE% de la temporada con `boxscore.figures`, el **mismo código** que el partido, sobre los totales de la temporada con 200 minutos de equipo por partido, como la web) y `boxscore._season_deviation` compara:
  - FR (`fd`) y Val (`val`, ruido √(lo que suma y resta en la valoración)) como recuentos; T2 (`fg2`) y TC (`fg`) binomiales;
  - +/- (`pm`) con ruido √(puntos del partido × su parte de los minutos);
  - Usg% y 3Pr como proporción de las jugadas del equipo en pista o de sus tiros de campo (**verde = por encima de lo habitual**, no tienen lado bueno);
  - PIE% frente a su PIE de temporada escalado por su parte de los minutos del equipo;
  - ORtg, DRtg (invertido: menos es mejor) y NetRtg con ruido 100 × 1,15 / √posesiones (sus jugadas, o las del rival mientras está en pista).
  - Cada columna por separado: con un paquete anterior a la 0.5.2 esas columnas siguen sin color y el resto igual.
  - **Solo los minutos no tienen color** (jugar más no es mejor) y una celda vacía (el +/- o la avanzada de los totales) tampoco.
  - **Totales de equipo (#699)**: `analysis.boxscore_teams = {equipo: {columna: desviación}}` (`boxscore.team_totals`): cada total frente al **rival** (no hay media de temporada del equipo en el paquete), mismo signo de «bueno» e invertido en pérdidas y faltas, ruido √(propio + rival + 1), espejo entre los dos equipos y vacío mientras ninguno ha hecho nada;
  - desde la 0.5.2 también FR, Val (ruido √(lo que suma y resta de los dos)) y T2 y TC (diferencia de porcentajes con el ruido binomial de ambos).
  - Sin entrada si el jugador no tiene línea base, le falta algo de lo que se compara o lleva menos de 120 s. Los dos parámetros son de negocio y provisionales (`RuleConfig`).
- **+/-** (`pm`): el del motor, en directo. Contra el PDF es **exacto en el 95 % de los partidos** (73 de 77: 790 de 790 jugadores en 37 partidos de 2024-25) y la suma por equipo siempre cuadra;
  - en el resto a algún compañero le sale 1-4 puntos distinto porque el PDF reparte un punto con un orden de sustituciones interno de FEB que no está en el feed (#594, [estudio](evaluaciones/2026-10-27_mas-menos-frente-al-pdf.md): ordenar de otra forma, también por `LogTimeUtc`, empeora).
  - Se corrigió además el +/- de un titular visto tarde: está en pista desde el salto inicial y su +/- es el margen de su equipo hasta entonces.

## App Android (apps/live-android): motor en Worker, capas, pruebas
- React 18 + Vite + TS + Capacitor 8. El motor corre **en un Web Worker** con Pyodide (runtime incluido en la app: sin CDN, funciona offline).
  - `apps/live-android/scripts/sync-engine.mjs` copia a `public/` (git-ignorado) las fuentes de `src/live_core` (`engine/live_core.json`), el runtime de Pyodide y los datos demo (paquete de `tests/live_vectors` + `feb_game.json`).
  - Capas: `engine/bridge.ts` (`LiveBridge`, lado TS de `session.py`; solo cruzan strings JSON) → `engine/worker.ts` (cola en orden) → `engine/client.ts` (`EngineClient`/`EngineApi`, promesas) → `ui/App.tsx` (marcador, controles, alertas con propuestas).
  - Hoy solo hay **modo demo** (replay del partido de ejemplo a 1×-60×); una fuente real (FEB en directo, #118/#119) y la descarga del paquete desde Drive (#133) se enchufan a la misma `EngineApi`.

### Ritmo de las alertas: alertPacer (#375)
- **Ritmo de las alertas (#375)**: `ui/alertPacer.ts` (`AlertPacer`, hook `useAlertPacer`) presenta las alertas de una ráfaga de una en una: la primera al momento y las siguientes cada `ALERT_COOLDOWN_MS` = 3 s, ordenadas por severidad.
  - Las **críticas** no esperan y reinician el reloj; con más de `MAX_PENDING` = 6 pendientes el resto se agrupa en una tarjeta resumen («+N avisos más», categoría `resumen`).
- **Racimos (#1262; decisión del 04/12/2026)**: los avisos dichos a ≤ `CLUSTER_WINDOW_S` = **30 s de reloj de partido** del primero de un racimo, en el mismo periodo, sin encadenar (`ui/alertClusters.ts`, `ClusterClock`, uno por partido: `App` lo reinicia con el ritmo), son **una tarjeta que crece** (`AlertList`, `clusterUnits`): cabecera con cuántos y la gravedad máxima (borde de su color) y la hora del primero, y dentro cada aviso, el más grave arriba, con su propio «Descartar» (su valoración no cambia); la tarjeta va donde está su aviso más nuevo (sube al crecer) y se resalta al entrar uno. Un racimo de uno es la tarjeta de siempre. El ritmo de 3 s y las críticas que no esperan siguen igual: la tarjeta crece al ritmo del `AlertPacer`. #1177 midió con 60 s el 81 % de los críticos y de aviso en racimos ([evaluación](evaluaciones/2026-12-03_racimos-y-quien-entra.md)).
  - Lo que no es el flujo normal (salto en la línea de tiempo, reproducción, partido cargado) y todo lo pendiente al pasar la app a segundo plano se muestra de golpe.
  - El motor ya contó todas las alertas como vistas: solo cambia el momento en que aparecen.

### Pruebas y rendimiento de la app
Pruebas (todo en la nube, workflow `live-android.yml`): vitest con **Pyodide real** reproduciendo los vectores de referencia, cliente del worker, UI; Playwright en Chromium con viewport Pixel 7 (arranque real del worker, alertas, sin scroll horizontal, controles ≥ 44 px, actualización < 1 s). APK: ver [OPERATIONS.md](OPERATIONS.md). Medido en PC (no en tablet): arranque del worker+Pyodide ≈ 10 s en frío, actualización de motor < 100 ms.

## Grabador del feed en directo (#171): recorder.py, feb-record.yml, recording_report
- Sin partido real no se pueden calibrar las reglas (#118), así que `src/live_prep/recorder.py` **graba lo que FEB sirve** durante un partido: sondea BoxScore, ShotChart y KeyFacts (play-by-play; los tres devuelven el mismo esqueleto con su sección rellena) cada 10 s desde 5 min antes del inicio hasta que `HEADER.status == '3'`.
  - Salida por partido en `recordings/<código>/`: `polls.jsonl` (una línea por petición: hora, HTTP, ms, tamaño, hash, ¿cambió?, cabeceras útiles, `game_status`, `pbp_lines`, `last_log_utc`, `shots`), `bodies/` (JSON gzip **solo cuando cambia**), `calendar.jsonl` (cómo se ve la fila del partido en el calendario mientras se juega) y `meta.json`.
  - Renueva el JWT ante 401 y registra los errores sin parar.
  - `python -m src.live_prep.recording_report <dir> [--replay]` resume: transiciones de estado (404 → 2 → 3), **cadencia real** de cambios del PBP, **retraso** (hora de la petición − `LogTimeUtc`), tiempos de respuesta, renovaciones de token y, con `--replay`, si `LiveEngine` digiere los documentos reales y cuánto tarda cada actualización.
- **Automático**: `feb-record.yml` ejecuta cada 15 min (06-22 UTC) un *planner* (`recorder plan`) que lee `config/feb_watchlist.json` (`teams` y `matches`) y los calendarios que vigila (`record` de cada competición activa de `config/competitions.json`, #724, que `recorder.load_watchlist` suma a los `calendars` del fichero: calendarios de FEB que se vigilan (URL, o `URL#t=<temporada>&g=<grupo|all>` para un grupo: `schedule_client.fetch_calendar_ref`;
  - las fases eliminatorias, de `Series.aspx` con `parse_series`;
  - una página de series compartida por varias rondas —Copa de España— se reparte por fase: `phase_matches`, y una ronda aún sin sortear queda vacía); `teams`: ids de equipo → todos sus partidos; `matches`: códigos sueltos;
  - `competitions`: calendarios cuyos partidos se graban **todos**) y los calendarios;
  - si un partido vigilado empieza en ≤ 45 min (o ya está en juego) lanza un job que espera al inicio, graba y sube el artefacto `recording-<código>` (90 días) con el informe. Manual: *Run workflow* con códigos.
  - **Ventana (#205)**: el `schedule` de 15 min de GitHub corre solo 4-5 veces al día, así que el planner mira **hasta 3 h antes** del inicio (`PLAN_BEFORE`; el job duerme hasta el inicio) y acepta una ejecución **hasta 2 h después** (`PLAN_AFTER`; graba lo que queda), y además se dispara **tras cada *Atlas refresh*** (`workflow_run`, 3 veces al día).
  - Presupuesto del job (`timeout-minutes: 355`): espera ≤ 3 h + grabación ≤ 170 min (`--max-minutes`); lo vigila `test_workflows_yaml.py`.
  - Dos disparos del mismo partido no duplican: el segundo espera en la cola (`concurrency`) y sale al ver el partido terminado.
  - Límites: el tope de 6 h de los jobs y GitHub desactiva los `schedule` tras 60 días sin actividad en el repo.
  - Respaldo manual si aun así no sale: *Run workflow* con `teams=1008631` (o el código del partido) antes del inicio.

## Grabación reproducible (#174): recording_pack, recorded_feed, fake_feb, modo Partido real
- `python -m src.live_prep.recording_pack recordings/<código> -o tests/recordings/<código>.rec.json.gz` empaqueta lo que guardó el grabador (58 MB por partido) en ~24 KB: el PBP de un partido es **solo-añadir** (línea más nueva primero), así que cada línea se guarda una vez con el *frame* en que apareció (`f`), el de sus correcciones (`fix`) y el de su desaparición (`r`); los tiros igual; los frames llevan cabecera y marcador;
  - y se guardan las **ventanas de 404 por endpoint**.
  - `live_core/recorded_feed.RecordedFeed.document_at(t, endpoint)` reconstruye (exactamente, comprobado frame a frame) el documento que FEB servía `t` segundos después del primer sondeo, o `None` en un 404 o antes del primero. Stdlib: también servirá en la tablet.
  - `python -m src.live_core.fake_feb --recording <fichero> --speed 60 --start-at <s>` sirve BoxScore/KeyFacts/ShotChart de ese partido con su ritmo y sus rarezas reales.
  - Fixture: `tests/recordings/2524470.rec.json.gz` (Zamora–León, 10/10/2026; `.gitignore` exceptúa `tests/recordings/`).
  - Simplificaciones: un único estado por instante (el desfase de hasta 24 s entre los tres endpoints no se reproduce; solo sus 404).
  - **Modo «Partido real» de la app (#174, parte 2)**:
  - el selector *Partido de la demostración* (`ui/DemoControls`) cambia entre el partido de ejemplo (corte de un partido terminado por tiempo de juego, `replay`) y **Zamora–León** reproducido como llegó de FEB:
  - `LiveSession.load_recording` / `play(t)` (`session.py`; en Pyodide `load_recording_json` / `play_recording_json`, puente `LiveBridge.loadRecording` / `playRecording`, `EngineApi.loadRecording` / `playRecording`) alimentan el motor con `update` —el camino de la fuente real— a 1×–300×.
  - `play` devuelve `{feed: 'ok' | 'waiting' | 'gap', output}`: antes del primer sondeo `waiting` y durante un 404 real de cualquier endpoint `gap` (el motor **no** se actualiza, como un sondeo fallido; la UI avisa «FEB no responde (404)»).
  - Datos: el script `apps/live-android/scripts/sync-engine.mjs` copia a `public/demo/` el paquete (`tests/recordings/2524470.package.json`, 8 partidos previos, 13 KB) y la grabación descomprimida (`recording.json`, ~330 KB); sin red.
  - El e2e reproduce el partido completo en un navegador real con Pyodide y comprueba el 38-59 oficial.

### Demos de equipos de interés hechas de partidos terminados (#441): demo_builder
- **Demos de equipos de interés hechas de partidos terminados (#441)**:
  - `python -m src.live_prep.demo_builder --collection <colección> --team <id> [--code <partido>]` (necesita Mongo;
  - con `PYTHONPATH=".;src"`) convierte un partido terminado en la misma grabación (`recorded_feed`: los sondeos que la app habría recibido con la latencia de FEB —`eval_feed.finished_game_polls`— y un último fotograma con el partido finalizado) y construye el paquete con **solo los partidos anteriores** de ese partido y `competition_meta.match` (plantilla con `fetch_rosters`; `--no-roster` la omite).
  - Sin `--code` elige con el evaluador de reglas el partido donde el equipo recibe más tipos de alerta tras algo de historial (`best_match`).
  - Escribe `tests/recordings/<código>.rec.json.gz` + `.package.json`, que `sync-engine.mjs` empaqueta en la app.
  - Hechas el 21/10/2026: Cultural y Deportiva Leonesa 2536133 (2ª FEB A), Llíria 2536311 (2ª FEB B) y CAJA RURAL RDL 2536851 (3ª FEB A-B); Universidad de León (FBCYL, partido 264803, marcado como experimental) se hizo con el adaptador de #445 (`--team 39609`; sin plantilla de FEB).
  - `tests/recordings/demos.json` (`{"default": "2524470"}`) fija el partido con el que abre la app (Zamora–León); el resto, del más reciente al más antiguo, con la competición en el selector (`competition` y `teamId` del manifiesto) y **las demos de los equipos marcados como de interés (#440) primero**.
  - Regenerarlas cuando crezca el esquema del paquete (`test_live_demo_matches.py` lo vigila).

### Correcciones de líneas del feed en LiveEngine (#1119-#1121)
- FEB **corrige líneas del PBP mientras se juega** ([historia](evaluaciones/2026-11-27_historia-live.md#correcciones-de-líneas-del-feed-en-liveengine-1119-1121)): cada línea aplicada guarda una huella de su contenido y cualquier cambio fuerza la reconstrucción (`tests/test_live_core_engine_corrections.py`).
  - Después (#1120, #1121): una línea que **desaparece del medio** del documento sin marca de borrado fuerza la reconstrucción; un documento **más antiguo** que lo aplicado (todo lo que le falta está después de su última línea y lo que tiene es lo aplicado: copia rancia del CDN, respuesta vacía) se **ignora**, y con dos líneas del mismo número gana la última del documento (`tests/test_live_core_engine_vanished_lines.py`).
  - El reloj del juego nunca retrocede por una línea tardía y `LiveEngine` aplica las líneas en **orden de juego** (reloj y luego número, como `track()` y DERIVED); una línea tardía que llega en un sondeo posterior reconstruye el partido, así que posesiones, quintetos y minutos en vivo son los de después del partido (#1119, `test_live_core_late_line.py`).

### Coste por sondeo (#1179, #1180)
- **Dos de cada tres sondeos repiten el documento anterior** (476 de 709 en 2524470, 515 de 869 en 2536133): `update_json` / `update_streaming_json` comparan el texto que llega con el del último sondeo calculado y, si es el mismo, no parsean ni recalculan: devuelven la salida ya serializada **sin alertas nuevas** y anotan el sondeo en la grabación (cada sondeo es un fotograma). `play` hace lo mismo con el fotograma de la grabación (no lo reconstruye ni lo copia). Cambiar el modo de alertas invalida lo guardado; una lectura FBCYL que retrocede no cuenta como sondeo calculado. Guarda: `tests/test_live_core_session_repeat.py` (sondeo a sondeo sobre 2536133, la salida es la de calcularlo todo).
- `LiveEngine` guarda cada línea leída **por su contenido** (`_events(doc, read)`): una línea corregida es contenido nuevo y se lee otra vez; leer todas las líneas en cada sondeo era el 62 % del motor (`tests/test_live_core_engine_incremental.py`; los vectores live no cambian).
- Medido en PC (CPython, `update_json` sondeo a sondeo como en la app): media 6,2 → 2,0 ms y 6,7 → 2,8 ms; mediana 7,0 → 0,4 ms y 7,2 → 0,6 ms. La reproducción grabada (demo): 11,5 → 4,9 ms y 16,9 → 6,1 ms.
- **No se hace** (medido el 03/12/2026): seguir tiros y dorsales de forma incremental (`infer_numbers` y `ShotTracker.update` son ≈ 18 % del motor, que es ≈ 30 % de un sondeo calculado); enviar al worker solo el documento cambiado (el worker ya no lo procesa: solo se ahorraría copiar el texto); y precompilar el motor para Pyodide (importarlo cuesta 155-212 ms frente a ≈ 1,3 s de cargar Pyodide, en Node en PC). Retroceder en una reproducción sigue reconstruyendo el motor desde el principio.

## Modo en directo de la app (#217): febClient, LiveFeed, useLiveFeed, reconexión (#219, #220)
- Con un paquete cargado, el panel *Partido en directo* (`ui/LiveConnect`) conecta con FEB para el partido del paquete (`competition_meta.match.code`; si no lo trae, se escribe el código) y alimenta el motor con `update`.
  - Piezas en `apps/live-android/src/feed/`: `febClient` (`extractToken`: JWT del `<input type="hidden">` de `baloncestoenvivo.feb.es/partido/<código>` o `Bearer` en un script; `FebClient.fetch(código, endpoint)` pide BoxScore/KeyFacts/ShotChart de `intrafeb.feb.es` con el token y lo **renueva una vez ante 401**; `defaultHttp`: HTTP **nativa** de Capacitor en la tablet —la página del partido no envía CORS, la API sí— y `fetch` fuera de ella),
  - `liveFeed` (`LiveFeed`: bucle de sondeo) y `useLiveFeed` (hook de React).
  - `LiveFeed`, construido con lo que mostró la grabación real: **404 antes del partido → «waiting»**, un sondeo por minuto;
  - **404 o error de red con el partido ya en marcha → «gap»**: no se actualiza el motor, se mantiene el último estado y se sigue cada 10 s (nunca «no empezado» ni «final»);
  - **429 de FEB (#1297)**: las tres peticiones de una ronda van **una tras otra** (no en paralelo) y la ronda se corta en la primera que dé 429; `FebClient` lo devuelve con `retryAfterS` (cabecera `Retry-After` numérica) sin renovar el token, y `FeedLoop` ensancha la espera entre rondas (el doble con cada 429, o lo que pida `Retry-After`, tope 120 s; cada ronda buena la reduce a la mitad hasta los 10 s). El aviso es «FEB pide frenar (429)». Antes del partido (404) no cambia nada;
  - **un endpoint que falla salta toda la ronda** (un documento incompleto confundiría al motor);
  - la ronda correcta fusiona los tres en un documento (igual que `merged_documents`);
  - el `status 3` llega ~15 min tarde: tras él se hacen unas rondas más (`tailPolls`, 3) y termina;
  - un fallo del motor se muestra como corte y no detiene el bucle.
  - **Pantalla encendida y reconexión (#219, #220)**: `feed/device.ts` (`Device`, `capacitorDevice`) esconde los plugins `@capacitor-community/keep-awake`, `@capacitor/app` y `@capacitor/network` tras una interfaz que los tests sustituyen (prop `device` de `App`).
  - Mientras la conexión corre (`connecting`/`waiting`/`live`/`gap`) `useLiveFeed` mantiene la pantalla encendida (el panel dice «Pantalla encendida mientras dure la conexión», o avisa si el dispositivo no puede) y la libera al desconectar, terminar o cerrar la app;
  - si la app **vuelve a primer plano** o **vuelve la red**, `LiveFeed.poke()` interrumpe la espera y sondea al momento (el WebView congela los temporizadores en segundo plano) y lo anota en el registro de sesión.
  - El token se renueva solo (ya lo hacía ante 401) y **no se persiste el último documento**: cada documento de FEB lleva todo el partido, así que reconectar reconstruye el estado completo; un cierre de la app no reanuda solo (hay que pulsar *Conectar*).
  - Se prueba en tablet real el sábado 17/10/2026.
  - La UI muestra «Conectando…», «Esperando el inicio del partido…», «En directo», «FEB no responde (…): se mantiene el último estado», «Partido finalizado». **La antigüedad del dato** va bajo el marcador («Dato de hace N s», #1175) y cuenta desde el último sondeo cuyo contenido **cambió** (`changedAt` de `FeedLoop`; `lastOkAt` es solo el último que respondió): FEB compara el documento fusionado; FBCYL, el cuerpo del flujo, y una lectura que retrocede (descartada por el motor) no cuenta. Igual en las dos ligas.
  - `capacitor.config.ts` activa `CapacitorHttp` (parchea `fetch`).
  - **Sin verificar en una tablet real** ni contra un partido en directo de verdad: la validación es con un FEB falso que sirve la grabación de Zamora–León (`feed/fakeFeb.ts`, gemelo en TypeScript de `fake_feb --recording`: misma página con JWT, 401 sin token, 404 donde los hubo).
  - Pendiente: mantener la pantalla encendida durante el partido y reconexión tras suspender la app (issues aparte).

## Demos de la app, local/visitante, logos y diseño compartido (#223, #228, #230)
- **Último partido procesado por defecto**: `apps/live-android/scripts/sync-engine.mjs` recorre `tests/recordings/<código>.rec.json.gz` + `<código>.package.json` (`apps/live-android/scripts/lib/manifest.mjs`), copia a `public/demo/` el paquete y la grabación descomprimida de cada uno y genera `public/demo/index.json` (código, título «Local – Visitante», equipos, fecha) **ordenado del más reciente al más antiguo**.
  - La app (`engine/demo.ts`: `loadManifest`, `loadMatch`) abre en el primero; el selector *Partido de la demostración* lista los partidos grabados y, al final, el de ejemplo, que es también la reserva si no hay grabaciones o el manifiesto no se lee.
  - Para añadir un partido: empaquetar su grabación con `recording_pack` y construir su paquete, y dejar ambos en `tests/recordings/`.
  - **El paquete de la demo debe ser del esquema actual** (#315: con uno antiguo no hay plantilla de FEB —ni alerta de alineación ni tarjeta de formación—, ni quintetos, ni zonas propias y concedidas, y las reglas nuevas no pueden saltar):
  - `PYTHONPATH=".;src" python tests/recordings/make_package.py <código>` lo reconstruye con los partidos anteriores al del paquete (necesita MongoDB y la web de FEB para las plantillas) y `tests/test_live_demo_package.py` falla si queda anticuado.
- **Local a la izquierda, visitante a la derecha** (`ui/Scoreboard`, `ui/teams.ts: orderTeams`): el motor envía `home_id` en el snapshot (el primer equipo de `HEADER.TEAM` de FEB; **hay que decirlo explícitamente porque el JSON de la sesión ordena las claves**) y en `meta.home_id` (`competition_meta.match.home` del paquete) para pintar el marcador antes del primer dato. Sin dato, nuestro equipo queda a la izquierda. Ningún equipo lleva etiqueta de «propio» (la app no es solo para un club, #322).
- **Logos** (`ui/TeamLogo`): primero la copia incluida en la app (`./logos/<id>.png`), luego la de FEB (`imagenes.feb.es/imagen.aspx?i=<id>&ti=1`) y, si falla, un círculo con las iniciales.
  - `npm run build` ejecuta `apps/live-android/scripts/fetch-logos.mjs`, que descarga los escudos de los equipos de las grabaciones y de los calendarios FEB activos de `config/competitions.json` a `public/logos/` y los reduce a 96 px con `sharp` (FEB sirve PNG de 500×500 de hasta 260 KB; quedan ~3-6 KB).
  - **No se commitean** (escudos de clubes en un repositorio público); si la descarga falla solo se avisa y se ven iniciales.
- **Diseño compartido** (`design/`): `tokens.css` (variables de superficie, texto, acento naranja, severidad, categoría, radios, espaciado y tipografía; oscuro por defecto y claro con `prefers-color-scheme`/`data-theme`), `tailwind-preset.cjs` y `README.md` con las reglas. La app lo importa con el alias `@design` y `styles.css` usa solo variables; la web lo adoptará en #188.

## Lista de partidos del equipo: MatchScheduleService, calendario FEB y grupos (#119, #449)
- `match_schedule_service` (el endpoint `GET /api/v1/live/matches/{collection}` se retiró con la API, #1199): próximos partidos con fecha/hora (hora de Madrid) y los que están en juego, del calendario público de FEB.
  - **URL del calendario**: `COLLECTION_META.competition_url` (se guarda al hacer scrape) o, si no existe, se busca la competición **por nombre** (`_competition` de los partidos) en la lista de FEB (`calendario.aspx?g=<id interno>&t=<temporada>&nm=<slug>`; el `g` de FEB **no** es `HEADER.CompID` ni el número 9 de `calendario/lf2/9/…`). **Competiciones con varios grupos (#449)**:
  - esa página enseña **un solo grupo** (la misma URL para el A y el B de 2ª FEB),
  - así que si `COLLECTION_META` trae `season_value` y `group_value` el calendario se lee del grupo con `schedule_client.http_group_calendar`,
  - que usa la **misma navegación que `get_matches`** (`FEBWebScraper.group_page`: la página que ya muestra temporada y grupo se lee tal cual —el postback del grupo ya seleccionado devuelve la página **sin calendario**—, otra temporada por la URL de su año o postback, otro grupo por postback de ASP.NET, un grupo ausente del desplegable por la página de resultados;
  - sin selector de grupos, la página es el grupo), con caché de un minuto por grupo;
  - un grupo que no se puede leer es un aviso, nunca el calendario de otro grupo.
  - Lo usan `upcoming`, `next_round` y la comprobación de frescura de Atlas (`DataFreshnessService`).
  - El grabador (`recorder plan`) sigue leyendo calendarios por URL de competición.
  - Los equipos se identifican por `Equipo.aspx?i=<id>` (mismo id que en los partidos).
  - **Estado**: una fila con fecha = `scheduled` (en la grabación real de Zamora–León (#118) la fila **siguió así durante todo el partido y mucho después**, sin marcador: por eso, si la hora ya ha pasado —y hasta 3 h—, se pregunta a la API en directo, máx. 3: en juego → `live`, terminado → se oculta, 404 (inicio retrasado) o fallo → sigue `scheduled`);
  - una fila con marcador que **no está en nuestra BD** se consulta (máx. 3) a la API en directo de FEB (404 = aún no empezó, `2` = `live`, `3` = finalizado) y solo se lista si está `live`. Nunca lanza: fallos de FEB → `warning`.
  - Límites: competiciones con varios grupos (la página muestra el grupo por defecto; haría falta el `group_value`), y la representación real de un partido en juego en el calendario aún no está verificada (#118).
  - Al preparar un paquete se elige el partido, que se guarda en `competition_meta.match` del paquete (la app lo muestra); el endpoint que los sugería se retiró en #202 junto con `POST /live/package`.

## Paquete .bpkg de extremo a extremo: sobre cifrado, importación, compatibilidad (#133)
1. **El endpoint `POST /live/package` se retiró en #202** (la página *Preparación live* de la web ya se había retirado en #667 y la app descarga los paquetes publicados: la preparación la hace `run_package_publish.py` en Actions, sin contraseña de usuario). 
2. **`.bpkg`** = sobre JSON `{"v":1,"alg":"AES-256-GCM","kdf":"PBKDF2-SHA256","iterations":600000,"salt","iv","ciphertext"}` (`live_prep/package_crypto`) que contiene el `PreparationPackage` (JSON canónico + SHA-256 + versión de esquema).
3. **App → Paquete de preparación → Importar**: descifra con WebCrypto (`apps/live-android/src/package/crypto.ts`), el motor valida checksum y versión (`LiveSession`), se guarda en IndexedDB (`storage.ts`) y se usa en los siguientes arranques; muestra resumen (`summary.ts`) y permite quitarlo (vuelve al modo demo). Con paquete real la app queda a la espera del partido en directo (#118/#119).
Compatibilidad Python↔WebCrypto: `tests/live_vectors/demo.bpkg` (committed, contraseña de prueba en `make_demo_bpkg.py`; **hay que regenerarlo cuando cambia el esquema del paquete**: `PYTHONPATH=. python tests/live_vectors/make_demo_bpkg.py`, y el test de descifrado y los de la app fallan si no se hace) se descifra en `test_live_prep_crypto.py` y en el test de la app sobre los mismos bytes; regenerarlo solo si cambia el formato. Pendiente: publicar/descargar desde Drive (#162).

## Publicación automática de paquetes (#175): live-packages, índice, jornadas, competiciones, acceso
- `live-packages.yml` se ejecuta **tras cada refresco del archivo** (así los datos están al día; #724, paso 4: los partidos salen del archivo privado restaurado en un Mongo efímero, ya no de Atlas), a mano y en PR (solo valida la configuración).
  - `run_package_publish.py` (`src/live_prep/publisher.py`) toma el `team_id` de `config/package_publish.json` (`upcoming` = cuántos rivales próximos, 3 por defecto), busca sus próximos partidos con `MatchScheduleService` en las competiciones activas del catálogo `config/competitions.json` (#724;
  - los grupos de cada una salen de `packages_groups` y `COLLECTION_META`) (misma fuente de verdad que el refresco), construye **un paquete cifrado por rival** (el partido más cercano contra él;
  - el partido va en `competition_meta.match`) y escribe `<team_id>/<rival_id>.bpkg` + `index.json` (`{v, generated_at, packages[{team_id, rival_id, rival, collection, match, file, sha256, bytes}]}`).
  - El workflow lo sube **forzando un único commit** a la rama huérfana `live-packages` (sin historial).
  - La app lo lee por `https://raw.githubusercontent.com/kanijoman/BasketLab/live-packages/index.json` y `.../<team_id>/<rival_id>.bpkg` (CORS abierto, caché de CDN ≈ 5 min).
  - La rama incluye `frontend/vercel.json` con `git.deploymentEnabled: false`: así la integración de Git de Vercel no intenta construir la rama en cada publicación.
  - Un rival cuyo paquete falla se omite y se informa (run en rojo, el resto se publica).
  - Paquetes de partidos ya jugados desaparecen en la siguiente ejecución. En la app: ver abajo.

### Jornadas completas, equipos que descansan e índice (#286, #172, #1105)
- **Los equipos que descansan (#1105)**: el índice lleva `teams` (por colección: `{id, name}` de **todos** los equipos del calendario de la competición, `MatchScheduleService._teams_of`, calculado de la misma lectura del calendario;
  - `publish_round_bundles(teams=…)` y `build_index(teams=…)`), porque las jornadas listadas solo traen los equipos que juegan y un equipo que descansa (UNILEON en el grupo A-1, jornada 9) no estaba en el selector ni se podía marcar de interés.
  - La app (`optionsOf(rounds, filters, teams)`, `RoundPackages`) ofrece esos equipos, y al elegir uno muestra su estrella y, si no tiene partido en lo publicado, «no juega en las jornadas publicadas (descansa esta jornada): su próximo partido saldrá aquí cuando se publique».
  - Un índice sin `teams` (de antes) se comporta como siempre y las apps antiguas lo ignoran.
  - **Jornada completa de cada competición (#286, #172)**: además de los rivales del club,
  - `publisher.publish_round_bundles` (con `"rounds": true` en `config/package_publish.json`, por defecto) escribe, **para cada competición activa de `config/competitions.json`** (#724), un fichero `rounds/<colección>__r<jornada>.bpkgz` **por cada jornada que viene a continuación**, con el paquete de todos sus partidos por jugar (`MatchScheduleService.next_rounds`, #450).
  - **El tiempo manda, no el número de jornada**: los aplazados y los **adelantados** (equipos que juegan dos jornadas en un fin de semana para ahorrar un viaje largo) también son próximos partidos.
  - Los partidos por jugar de cada jornada se parten donde dos consecutivos distan más de `ROUND_GAP_DAYS` (3: un aplazado a semanas vista es un bloque aparte y queda fuera) y se publican **enteros** los bloques que *empiezan* a ≤ `ROUND_START_WINDOW` (5 días) del próximo inicio: entran la jornada adelantada, la intersemanal y un torneo de varias jornadas en un fin de semana (Copa de España, fase de grupos: 4 equipos, 3 jornadas);
  - la jornada del fin de semana siguiente (6-7 días después) **no entra, ni siquiera sus primeros partidos**.
  - Sin partidos con fecha, o sin calendario (las fases de eliminatoria de la Copa no salen en el calendario), no hay paquete. `next_round` queda como la mayor de ellas.
  - La lectura del calendario es la del grupo (#449) y el publicador hace **una sola pasada** por la colección para todas las jornadas y reparte los paquetes por jornada.
  - `round_packages.build_round_packages` hace **una sola pasada** por la colección con un `SeasonAccumulator` que sigue a todos los equipos de la jornada y saca un paquete por partido de él (los números son los del constructor de siempre; el coste no crece con el número de partidos);
  - **cada partido lleva un paquete desde cada uno de sus dos equipos** (el del club o el del local primero, el «por defecto»), para que cualquier club pueda seguirlo;
  - las plantillas de FEB se piden una vez por equipo.
  - El conjunto va en **un solo sobre** (una derivación de clave) con el JSON **comprimido antes de cifrar** (`"z": "gzip"` en el sobre; el cifrado no se comprime):
  - la jornada de LF Challenge (8 partidos, 16 paquetes) pesa unos 120 KB y se construye en ~14 s. `index.json` conserva `v: 1` y `packages` (una app anterior solo lee eso) y añade `rounds[{collection, round, file, sha256, bytes, club, matches[{code, start, home, away, own_id, own_ids, is_club}]}]` (`own_id` = el lado por defecto, `own_ids` = los dos equipos, el por defecto primero;
  - una app anterior encuentra el primer paquete del partido, el por defecto) y `club_team_id`.
  - Para publicar otra competición basta añadirla a `config/competitions.json`.
  - La app (`ui/RoundPackages`, `package/remote.orderRounds`) lista *Jornadas completas* con **la competición del club primero y su partido primero**;
  - cada partido ofrece **«Seguir como X»** para cada equipo (`package/remote.sidesOf`, `pickPackage`; un índice sin `own_ids` da un solo botón) y baja el paquete de la jornada una vez (verifica el SHA-256, lo descifra y descomprime con `DecompressionStream`), lo guarda en memoria y instala el paquete del partido elegido.
  - Sin límite de equipos propios: la app funciona igual fuera de un club.

### Datos de competición en el índice, favoritos y rule_config por competición (#438, #440, #439)
- **Datos de competición en el índice (#438)**: cada entrada de `rounds[]` y `packages[]` lleva `competition: {key, label, competition, group, season, level, gender, category, age_group}` (`category` = `senior`/`formacion` y `age_group` = `U12`…`U18` del catálogo, #1055; sin categoría en el catálogo es sénior) (aditivo: las apps anteriores lo ignoran; la app etiqueta y filtra con esto, no parseando el nombre de la colección).
  - Los nombres salen de `COLLECTION_META` y `level`/`gender`/`clubs` del catálogo de competiciones `config/competitions.json` (#724; antes la lista `competitions` de `config/package_publish.json`) (`competition_info.py`; se casa por nombre ignorando mayúsculas y puntuación).
  - `clubs` = clubes cuyos rivales se preparan en esa competición (si no, `team_id`); un directorio por club en la rama, y no se publica.
  - Los equipos «de interés» **no** se publican: los marca el usuario en la app.
  - **En la app (#440, pestaña Partidos)**: `package/filters.ts` filtra las jornadas por competición, grupo, texto (equipo o competición, sin mayúsculas ni acentos) y «solo de interés»; los filtros se recuerdan en el dispositivo (`basketlab-live-filters`), y uno recordado que ya no se publica no oculta todo.
  - Los títulos salen de `competition` del índice (sin él, del nombre de la colección: un índice antiguo funciona igual).
  - `package/favorites.ts` guarda **solo en el dispositivo** la lista `{teamId, name, scope}` de equipos de interés (estrella ☆ junto a cada equipo;
  - **el equipo es el club en una categoría (#1055)**: se reconoce por id, o por nombre **dentro de la misma categoría** —`teamScope`: sénior de cualquier división, o el grupo de edad de formación, más la rama—, porque los ids cambian cada temporada pero un club se llama igual en todas sus categorías;
  - un favorito guardado antes (sin `scope`) se lee como sénior y un partido de un índice sin categoría se reconoce por el nombre como antes; también vale para FBCYL con `teamIdExtern`);
  - `orderRounds(rounds, favorites)` pone primero las competiciones y partidos con un equipo de interés, luego el club.
  - **`rule_config` por competición (#439)**: la entrada del catálogo puede llevar `rule_config` (campos de `RuleConfig`; `rules_off` con ids de regla conocidos: un error tipográfico se rechaza al leer la configuración porque el motor lo ignoraría), que viaja dentro de cada paquete de esa competición (`to_package(rule_config=…)`) y que `AdviceEngine.from_package` aplica.
  - Hoy ninguna competición lo usa: el spike #436 confirmó 4×10 min, prórroga de 5 y tiempos muertos FIBA en 2ª y 3ª FEB (sin cambios en `clock.py` ni `timeouts.py`) y la regla de jugadoras de formación sigue en todas (el motor la apaga si la plantilla no trae la columna).
  - Liga U (U22, masculina, sin ascensos ni descensos: sin nivel): su plantilla trae la columna de formación (comprobado el 21/10 con Burgos, Real Madrid y Casademont), así que la regla aplica.
  - Una competición nueva: añadir su entrada al catálogo (sin ella solo falta `level`/`gender`).

### Sin contraseña en la app y acceso por alcances (#410)
**Sin contraseña en la app**: la app no pide ni guarda ninguna contraseña. Se quitaron el campo (`PasswordField`), `package/passphrase`, la lectura del sobre v1 (`decryptPackage`/`decryptEnvelope`) y la importación manual de un fichero `.bpkg` (que también la pedía); el paquete llega siempre de la lista de próximos partidos y se abre con el alcance (abajo). Un índice antiguo (v1, sin `wraps`) se lista pero no se ofrece: el panel dice «formato antiguo» hasta la siguiente publicación (`mode: scoped`). El endpoint `POST /api/v1/live/package` y `demo.bpkg` siguen para pruebas de Python.

- **Acceso por alcances, sin contraseña en la beta (#410)** (`live_prep/package_scopes`, `package_sealing`, `invite`; app `package/crypto` `decryptScoped`, `package/rights`, `package/inviteLink`):
  - el sobre v2 `{"v":2,"alg":"AES-256-GCM","iv","ciphertext"[,"z"]}` no lleva derivación:
  - se cifra con una clave aleatoria propia (CEK) y esa clave va **envuelta una vez por alcance** (AES-GCM con la clave del alcance y el nombre del alcance como dato autenticado) en `wraps` de la entrada del índice (índice **v2**; el v1 por contraseña se sigue leyendo).
  - Las claves de alcance son HKDF-SHA256 de un secreto maestro y el nombre del alcance (nada que guardar).
  - Mientras la beta está abierta el índice publica `open_key` (la del alcance `abierto`) y la app abre sola; la pestaña dice «Acceso abierto».
  - Con la clave activada el índice no la publica y la app muestra «Sin acceso» y el campo **Invitación (enlace o clave)**: la invitación es un token `bl1.<base64url JSON>` (alcance, clave, caducidad) o el enlace `basketlab-live://invite#<token>` (filtro de intents en `AndroidManifest.xml`, `listenInviteLinks`); se guarda como derecho del dispositivo (`localStorage` `basketlab-live-rights`, uno por alcance, la caducidad es solo de la app).
  - `publisher` elige el modo con `access.mode` (`legacy` por defecto hasta la release de la app que lee v2; ver OPERATIONS).
  - La pestaña *Paquetes* se llama **Partidos** (el concepto «paquete» queda interno; el id de pestaña sigue siendo `paquetes`).
  - Vectores: `tests/live_vectors/demo_scoped.json` (committed, `make_demo_scoped.py`).

### Descarga en la app: RemotePackages (#175, #342)
**Descarga en la app (#175)**: panel *Próximos partidos* (`ui/RemotePackages`, `package/remote`, `package/install`). Lee `index.json` al abrir (y con *Actualizar lista*), muestra rival, fecha y jornada; *Descargar* baja el `.bpkg`, **verifica su SHA-256 contra el índice** (caché de CDN o fichero dañado → error, no se instala), lo abre con la clave del alcance del dispositivo (la `abierto` que publica el índice, o la de una invitación), lo valida el motor y lo guarda en IndexedDB (`installPackage`). Sin conexión: aviso y se sigue con el paquete guardado.

**Respuesta de la descarga (#342)**: al descargar un partido sale «Descargado: X contra Y. Ya puedes seguirlo desde la pestaña Partido» y el botón de ese partido (y de ese equipo, en las jornadas) queda deshabilitado con **«Ya disponible»**; el otro equipo del mismo partido sigue descargable. Lo que está cargado lo dice la app (`PackageSummary.teamId` + `match.code`, también tras reabrirla); suelto, el componente recuerda su última descarga. Solo hay un paquete cargado a la vez: descargar otro libera el botón anterior.

## Feedback de la 0.3.2 en el motor (21-22/10/2026, issues #475, #483, #485-#489): resumen de cuarto, claves, ritmo, zonas, género
- **Resumen de cada cuarto (#486)**: abre siempre con el **marcador del partido**, el **parcial del periodo** y su diferencia («Fin del 3.er cuarto: marcador 50-59 (-9); 3.er cuarto 12-24 (-12).»; en el descanso, también la 1.ª parte y el 2.º cuarto). `evidence` lleva `score`, `period_points` y `half_points`.
- **Claves que explican (#485)** (`summary_cause`): la clave `cause` busca el factor (tiro, pérdidas, tiros libres) que se aleja de lo habitual de la pareja —`four_factors_prior` del paquete— más de `summary_cause_z` (1,0) desviaciones, con la dispersión de un partido escalada al largo del periodo, y va en el mismo sentido que el resultado («Ventaja por el tiro: 75 % de campo vs 38 % del rival»);
  - si el periodo se ganó o perdió por ≥ `summary_cause_net` (5) y nada se aleja de lo habitual, la clave `no_cause` lo dice («sin causa clara: puede no ser sostenible»), con menos prioridad. Umbrales provisionales, en `RuleConfig`.
- **Faltas de equipo (#487)**: «Faltas propias: 7 (el rival lanzó 9 tiros libres) frente a 4 del rival; con problemas: A (3), B (2)» y el ajuste rota al primero (`summary_foul_trouble_pf` = 2).
- **Palanca de ritmo (#488)**: criterio de **ventaja competitiva**, no solo el marcador.
  - Si el ritmo de los últimos `wp_pace_recent_s` (5 min) cambió ≥ `wp_pace_recent_delta` (4 posesiones por 40 min) respecto a lo anterior y esos minutos dieron un resultado de ≥ `wp_pace_recent_min_net` (3) puntos, se mantiene (o empuja) el régimen que nos favoreció y se abandona el que no: **más rápido y a favor → subir/mantener; más rápido y en contra → bajar; más lento y a favor → mantener bajo;
  - más lento y en contra → subir** (la palanca lleva `reason {kind: benefit|harm, faster, change, net}` y los textos lo dicen: «el ritmo subió (+9) y nos perjudicó (-9 en los últimos minutos)»; `win_flip` y `pace_control`).
  - Sin cambio de ritmo o sin resultado, la palanca es la de siempre: quien va por detrás gana con más posesiones, quien va por delante con menos.
  - El resumen de cuarto aplica lo mismo (`pace_key`): ritmo alto y cuarto ganado → mantener; alto y perdido → **bajar**; bajo y ganado → mantener bajo; bajo y perdido → subir.
- **Recordatorio de tiros libres del cierre (#489)**: además del briefing (una vez por periodo, a ~2:00 desde #932; antes 4:00), `closing_ft_reminder` (emitida por la regla `closing_briefing`) repite **cada `closing_ft_every_s` (60 s)** y **al instante si cambia quién está en pista** quiénes tiran bien los libres (propios) y a quién hacer falta (rival), mientras el final siga igualado.
- **Zonas (#483)**: cada familia dice lo que vale («las alas (triples a 45°)», «las esquinas (triples)», «el centro del arco (triple frontal)», «la media distancia (tiros de 2 puntos fuera de la zona)»; `zones.ZONE_DEFINITIONS`). **Ala = triple a 45°.**
- **Género (#475)**: `rule_config.gender` (`F`/`M`; el catálogo del publicador lo inyecta con el género de cada competición y `demo_builder --gender`) decide jugador/jugadora, «sin ella»/«sin él», «atacarla»/«atacarlo» y los adjetivos de la jugadora o el jugador —«eliminad-a/o» al llegar a 5 faltas, «descalificad-a/o» tras una antideportiva o técnica— (`lexicon`, `ending`; #1323: el aviso de la quinta falta decía «eliminada» en una competición masculina); sin dato, masculino neutro. Un texto nuevo con una persona como sujeto usa el `lexicon`, nunca un adjetivo fijo. #1347: «no dejarle tirar cómod-a/o» (`lexicon.comfortable`, alerta del anotador rival); el texto de scouting de la zona peligrosa no lleva palabras con género. El informe posterior lleva `gender` y la app titula «Jugadoras»/«Jugadores» según él. Las demos femeninas (Zamora–León, Universidad de León) llevan `gender: F`.

### Tiempos muertos analizados: timeout_review, timeout_followup (23/10/2026, #524)
- **Tiempos muertos analizados (23/10/2026)**: petición del staff de un aviso de tiempo muerto, propio o rival, con un análisis breve de los 2 minutos anteriores y posteriores (¿fatiga?, ¿cortar un parcial?, ¿preparar una jugada?), con cambios, defensas alternativas y lo que ha ido bien y mal.
  - `timeout_review` lee el tiempo muerto en cuanto está en el feed y `timeout_followup` dice a los 2 minutos si ha funcionado; las dos son `info`, una vez por tiempo muerto (clave por equipo y segundo), y un motor que arranca tarde no repasa los de hace más de 5 minutos. El marcador que dice `timeout_review` es el del tiempo muerto, aunque el repaso salga más tarde (#1453).
  - Todos los umbrales son provisionales (`RuleConfig`, prefijo `timeout_`).
  - **Medido el 10/11/2026 con 571 partidos de 14 competiciones** ([informe](evaluaciones/2026-11-10_avisos-tiempo-muerto.md), #524): 1,71 repasos y 0,76 seguimientos por 10 min de un equipo (todo informativo; el volumen no ha cambiado con 2,4 veces más partidos);
  - **subir `timeout_run_net`/`timeout_tov_n` no reduce el volumen**, solo cambia el motivo escrito (cada tiempo muerto tiene su repaso);
  - el seguimiento dice «Sin efecto claro» en el 54 % de los casos y es la palanca si hubiera que reducir.

### Racha de un jugador sin cruzar el cuarto (#621)
**Racha de un jugador sin cruzar el cuarto (0.4.2, #621)**: `player_form` (`rival_hot_run`, `own_hot_player` y «está en racha» de la rotación) no mira antes del inicio del cuarto en juego, como las ventanas de los parciales (#515): «D. Bulto: 7 puntos en los últimos 2:30» salía al empezar el 2C con puntos del 1C.

## Feedback de la 0.3.3 en el motor (23/10/2026, #515, #516, #517, #518, #519): parciales sin cruzar cuartos, flujo, remontada, revisión
- **Parciales sin cruzar cuartos (#515)**: `windows.run_start(snap, longitud)` corta la ventana de un parcial en el inicio del periodo; `rival_run`, `long_run`, `own_run` y el «motivo para quedarse» de la fatiga la usan, y desde la 0.5.2 también **las pérdidas**: `turnover_streak` y las ventanas de 3 min de `window_rule` (`rival_orb_window`, `points_off_turnovers`, `rival_turnovers`). Cuando el periodo es más corto que la ventana el texto dice lo que contó (`windows.recent_text`: «en lo que va de cuarto (1:40)», o «de prórroga») y `evidence.window_s` de `turnover_streak` es ese tramo.
- **Avisos de flujo sin repetir lo contado (#517)**: `window_rule` (`rival_orb_window`, `points_off_turnovers`, `rival_turnovers`) guarda en `ctx.memory["flow_said"]` dónde terminó la ventana de su último aviso y solo cuenta lo posterior. La ventana del aviso siguiente empieza **un segundo después** del último dicho: las ventanas incluyen los dos extremos (#619).
- **Remontada contada por lo propio (#516)**: la clave del resumen dice «de −12 a +12 (parcial propio de +24)» (`_net_rise`) con la propuesta «Repetir lo que provocó el parcial propio», y el «Parcial en contra» que es la caída que originó esa remontada ya no se repite; una caída posterior sí.
- **Alineaciones indebidas en Oviedo (#518)**: no hay cambio de código. Un partido finalizado guardado lleva **el paquete con el que se siguió** y su `rule_config`. Se pueden eliminar (#512). **Prórroga inexistente al revisar (#561)**: en `LiveSession.load_replay` la línea de cierre «Fin del Cuarto 4» (segundo 2400, que es también el inicio del periodo 5) cuenta como el final del periodo que cierra (como ya hacía `replay`).

## Feedback de la 0.3.2 en la app (22/10/2026, issues #474, #476, #477, #478, #482, #484, #490): pestaña Partidos, filtros, avisos
- **Pestaña *Partidos* (#476, #477)**: aquí se **eligen los partidos** (`ui/MatchLibrary.tsx`): demos con la competición y las de los equipos de interés primero, «Partido de ejemplo», los **finalizados** guardados en el dispositivo y las grabaciones del directo; cada demo (en el selector *Demos*) tiene **«Ver»** (abre el partido y va a la pestaña *Partido*) e **«Informe PDF»**.
  - La pestaña *Partido* ya no tiene el selector (muestra el título del partido y el transporte) ni el aviso de demostración.
  - El PDF de una demo sale de la **última del paquete de grabación** (`report_json` acepta un documento final o una grabación empaquetada) y lleva el género del paquete (`rule_config`).
- **Filtros (#474)**: liga (FEB/FBCYL, solo si hay más de una; se lee de `competition.league` o del prefijo `FBCYL_` de la colección), competición, grupo, **equipo elegido de una lista de la competición** (ya no hay búsqueda libre) y «Solo de interés»; un valor recordado que ya no se publica se ignora.
- **Próximos de tus equipos de interés (#478)** (`package/upcoming.ts`): el siguiente partido de cada equipo marcado (hasta 2 h después de empezar sigue contando), con su competición y el botón «Seguir como».
- **Avisos (#482)** (`notify/*`, `@capacitor/local-notifications`): notificaciones **locales** de la app, sin servidor, **15/30/60 min antes** de esos partidos (activables en el mismo panel; por defecto apagadas; el permiso se pide al activarlas, Android 13+); se reprograman cada vez que se lee la lista y al pulsar una la app abre *Partidos*.
  - Límite: si la app no se abre tras publicarse una jornada, no conoce el partido (alternativa futura: push remoto). No funcionan en el navegador.
  - **Diagnóstico de los avisos (#559, 0.4.1)**: con los avisos activados se ve la **lista de los programados** (partido y hora de cada uno) y, si Android 12+ no permite alarmas exactas (`checkExactNotificationSetting`), la nota «pueden llegar con retraso» con el botón *Permitir alarmas exactas*.
  - Los avisos se siguen programando solo con la pestaña *Partidos* abierta (el índice se lee ahí): programarlos al arrancar la app queda pendiente de decidir con el usuario.
  - `capacitorReminderPlugin` devuelve un objeto simple con los métodos del plugin.
  - **Regla**: un plugin de Capacitor nunca se devuelve tal cual desde una función `async` ni se pasa a `resolve()`; se usa en el sitio (`const { X } = await import(…)` y se llama) o se envuelve.
  - El test `notify/reminders.capacitor.test.ts` usa el `registerPlugin` real de Capacitor.
- **Detalle plegable (#484)** (`ui/CardDetails.tsx`): una flecha que gira, con nombre accesible «Ver/Ocultar detalle», en vez del texto.
- **Última jugada del feed (#490)**: bajo el marcador, el reloj y el texto de la última línea (`snapshot.last_event.text`, nuevo en el motor). En una falta, el texto dice las **faltas de equipo que cuentan para el bonus** («Faltas de equipo en el cuarto: 3»; en la prórroga, «desde el 4.º cuarto: 6»; `state._team_fouls_of_period`, #1346, #1441) en FEB y FBCYL: ni el acumulado del partido que escribe FEB ni el 0 fijo del adaptador FBCYL; las cuenta el propio motor (`fouls_by_period`), por equipo. **Posesión en el marcador**:
  - el motor sigue quién tiene el balón (`LiveGame.ball` → `snapshot.ball = {team_id, since, why}`: canasta → el otro equipo;
  - fallo → balón suelto (`team_id` null) hasta el rebote; tiro libre → quien lanza; pérdida → el otro; rebote/robo → quien lo coge; fin de periodo → nadie;
  - faltas, cambios y tiempos muertos no lo mueven) y `Scoreboard` resalta ese equipo (`has-ball`, icono de balón con `aria-label` «Tiene el balón: X»). Es informativo: ninguna regla lo usa.

### Flujo de Partidos y selector de tipo de partido (feedback 0.3.3: #507, #509-#511, #569-#571)
- **Flujo de Partidos (feedback de la 0.3.3: #507, #509, #510, #511)**: tipo de partido → liga (si hay más de una) → competición → grupo (si hay más de uno) → equipo, y **debajo la lista de lo que cumple los filtros**.
  - En *En directo* (`RoundPackages`, `package/upcoming.ts` `nextMatchList`) la lista es **el siguiente partido de cada equipo** (cada partido una vez; con equipo elegido, solo el suyo; sin equipo, primero los de los equipos de interés y luego por fecha; sin jornadas completas) y el botón es **«Seguir como» el favorito, siempre**: si hay un favorito solo se ofrece ese lado, con dos favoritos se elige, sin favoritos los dos.
  - Los avisos de partidos de interés quedan en su panel (`Reminders`).
  - Cada fila (`.remote-packages li`) es **texto arriba y botones debajo** (`round-info` + `round-sides`; competición en su línea, título con `overflow-wrap`), sin botón sobre el texto.
  - **«Qué partido ver» desaparece de la pestaña Partido** (`ReviewSwitch` borrado): la demo se elige en *Demos*, y para volver al partido del paquete hay **«Ver el partido del paquete»** en el panel del paquete y «Ver este partido» en su fila de la lista (`App.backToPackage`, solo si ahora se ve otra cosa).
  - Se pueden **eliminar partidos finalizados y grabaciones** (`RemoveButton`, con confirmación; `KeyedStore.remove`).
- **Selector de tipo de partido** (pestaña *Partidos*, `ui/PackagesTab.tsx`):
  - un desplegable **«Tipo de partido»** con *En directo* (por defecto: jornadas, próximos de tus equipos, «Seguir como», importar fichero), *Demos* (`MatchLibrary`, con filtros de **competición** y **equipo**;
  - el partido de ejemplo solo sale sin filtros) y *Finalizados* (finalizados guardados y grabaciones del directo; sin ellos, un aviso;
  - con filtros de equipo —de su título— y de competición —`FinishedMatch.competition`, #497, ausente en los guardados antes—).
  - Los filtros de demos y finalizados son el mismo hook (`ui/MatchFilters.tsx`: el equipo que no juega en la competición elegida se descarta).
  - La elección vive en `App` y se mantiene al cambiar de pestaña.
  - **Una sola lista de próximos partidos (#569, 0.4.0)**: bajo el desplegable van los filtros y la lista (`RoundPackages`); por defecto, con equipos de interés (☆), solo **el siguiente partido por fecha de cada uno** (un aplazado o adelantado cuenta, la jornada no; `nextMatchList`), sin ellos el siguiente de cada equipo con una invitación a marcar equipos; con algún filtro, lo que el usuario pide con los de interés arriba.
  - Los paquetes sueltos antiguos (`packages[]` del índice) solo se listan si el índice no trae jornadas (las jornadas cubren los mismos partidos), con los dos equipos y el propio en negrita.
  - **Desplegables propios (#571)**: `ui/Select.tsx` (botón con la opción elegida y lista debajo, táctil y con teclado) sustituye al `<select>` del sistema, que en Android sale como una lista de radio buttons;
  - en los tests, `apps/live-android/src/test/select.ts` (`pickOption`, `valueOf`, `optionLabels`) y el e2e de maquetación comprueba que la lista abierta no sale de la pantalla a 412 y 320 px. **Botones (#570)**: finalizados *Revisar · Informe · Eliminar*, grabaciones *Compartir · Eliminar* (el nombre accesible lleva el partido).
- **Escudos de FBCYL (#514)**: no están en el servidor de FEB; el calendario de cada grupo de FBCYL (`getAllGamesByGrupWithMatchRecords`) trae `logoLocal`/`logoVisitant` junto a `idLocalTeam` (= `teamIdExtern` de los partidos guardados). `apps/live-android/scripts/fetch-logos.mjs` los baja al compilar (`config/fbcyl_groups.json` lista los grupos; `fbcylLogosFromCalendar`) a `public/logos/<id>.png`; un grupo nuevo de FBCYL en las demos se añade ahí.
- **Pantalla de inicio = Partidos**: la app siempre abre en la pestaña *Partidos* (ya no se recuerda la última; `useTab(initial)`, `App initialTab` solo para tests) y pasa a *Partido* al elegir demo, grabado, finalizado o al cargar un paquete («Seguir como»).
- **Línea de tiempo (#472, refuerzo)**: la barra se remonta (`key`) al responder la pregunta o cancelar el gesto (`pointercancel`) y ignora cambios mientras hay pregunta, porque en algún dispositivo quedaba donde se había arrastrado tras cancelar. Sigue abierto hasta confirmarlo en la tablet.

### Partidos grabados: primer evento y siguiente evento (#346, #345)
- **Los partidos grabados empiezan en el primer evento (#346)**: la grabación de Zamora–León tiene ~270 s previos al partido (`SCHEDULED`, sin jugadas, reloj a 0:00).
  - `RecordedFeed.first_event_at()` da el primer instante con una línea de jugadas visible (0 si no hay ninguna) y `LiveSession.load_recording` lo devuelve como `start_at`; la app empieza la reproducción ahí (`beginRecorded`) y *Reiniciar* vuelve a ese punto.
  - La grabación **no se recorta** (el e2e del modo en directo usa esos estados de espera) y la línea de tiempo sigue mostrando el partido completo: se puede arrastrar hasta el principio.
  - **Siguiente evento (#345)**: `RecordedFeed.event_times()` lista los instantes en que aparece algo nuevo (una jugada o un tiro) y `load_recording` los devuelve como `events`;
  - el botón *Siguiente evento* de `ui/DemoControls` salta al siguiente (`goToNextEvent`) **sin pregunta ni aceleración**: entre dos eventos no pasa nada, así que el descanso entre periodos o un corte de FEB son un solo paso (un segundo toque rápido espera a que el motor termine el primer salto).
  - Solo en los partidos grabados; el de ejemplo y las grabaciones que no listan sus eventos no tienen el botón. No toca el modo en directo.

### Revisar partidos grabados con un paquete cargado (#344)
- **Revisar partidos grabados con un paquete cargado (#344)**: en la pestaña Partido, con un paquete, `ui/ReviewSwitch` ofrece *Partido del paquete* / *Revisar partidos grabados*.
  - Revisar abre el partido grabado por defecto (Zamora–León) con su selector (los grabados y el de ejemplo) **sin borrar el paquete** (sigue en IndexedDB y en la pestaña Paquetes); volver recarga el paquete con la conexión en directo.
  - Está deshabilitado mientras haya una conexión en directo.
  - Sin paquete no hay conmutador: los grabados ya están a la vista.
  - `App` distingue `liveMode` (paquete y no revisando) de tener paquete.

## Descartar alertas: FeedbackStore (#235, #933, #1178)
- **Desde #933 (feedback 2536159) los tres botones (Seguida, Descartada, Ya hecho) y el panel de copiar/descargar/borrar ya no están en la app.** Cada alerta lleva un **icono de papelera** («Descartar aviso», 44 px) en su cabecera: la saca del flujo y de los contadores y la deja en «Descartados · N», de donde «Recuperar» la devuelve.
  - Descartar guarda el veredicto `descartada` en el almacén (la clave de la alerta lo conserva al repetir la reproducción); es el **único** veredicto (`Verdict`), y uno anterior (`seguida`, `ya_hecho`) que quede en el dispositivo se lee como ninguno. **Nada se exporta ni se mide** (decisión del 26/11/2026, #1178): sin `export()`, sin `--feedback` en el evaluador.
  - Piezas en `apps/live-android/src/feedback/`:
  - `store` (`FeedbackStore`: guarda en `localStorage` un registro por alerta mostrada y por partido, con clave, regla, severidad, categoría, segundo de juego, hora real en que se mostró (`shown_at`, ISO, para cruzarla con `LogTimeUtc`), veredicto y hora en que se decidió;
  - una clave ya conocida conserva su primer registro, así que reiniciar el modo en directo no reescribe la historia;
  - si el almacenamiento falla sigue en memoria) y `useFeedback` (hook que `App` usa para registrar cada alerta al mostrarla).
  - **Contexto** = el partido del paquete (`live:<código>`; sin código, `live:<id del paquete>`) o, sin paquete, la demostración (`demo:<partido>`): cada partido tiene su historial.

## Registro de eventos y ventanas: LiveGame.log, windows.py (#237)
- `state.LiveGame.log` guarda, en orden cronológico, una entrada por evento relevante: `[elapsed, team_id, kind, value, player_id, period]` (`player_id` = `null` si el evento no tiene jugador).
  - Tipos: `pts` (puntos de un tiro anotado; el jugador que anota), `fg2` / `fg3` / `ft` (un **intento**: valor 1 anotado, 0 fallado; así se pueden medir rachas y tiros libres fallados), `tov` (sin jugador si es pérdida de equipo), `orb` (el reboteador; los defensivos no se registran), `stl` (equipo y jugador que roba) y `timeout` (sin jugador).
  - Un tiro anotado genera dos entradas: el intento y sus puntos.
  - El **periodo** va escrito porque el segundo no basta: el 0:00 de un cuarto y el 10:00 del siguiente son el mismo segundo (#1442). Una canasta sobre la bocina es solo del cuarto que acaba; un tiro libre a 10:00, del que empieza.
  - `windows` sigue leyendo entradas de 4 o 5 elementos (sin jugador o sin periodo); a la que no dice su periodo se lo da su segundo (`period_of`: el de una bocina, el cuarto que acaba).

`live_core/windows.py` (biblioteca estándar) trabaja sobre ese registro, siempre en segundos de juego y con la ventana `[inicio, fin]` **inclusiva**:
- **Una ventana que empieza o acaba con un periodo lee solo las entradas de ese periodo** (`of_periods(log, primero, último)`; `quarter_log(snap)`, las del cuarto en juego, para lo que corta `run_start`): por segundos, una canasta sobre la bocina estaba en los dos cuartos (#1442). Lo usan el resumen de cuarto, el ritmo de un periodo, los parciales, las pérdidas y los avisos de flujo del cuarto en juego, las jugadoras en racha, el repaso del tiempo muerto, el informe post-partido y los cuartos del scouting: los puntos de los periodos suman siempre el marcador.
- `window_stats(log, equipo, inicio, fin)`: puntos, `[anotados, intentados]` de `fg2`/`fg3`/`ft`, pérdidas (y por jugador), rebotes ofensivos, robos y tiempos muertos.
- `scoring_gap` / `field_goal_gap`: segundos desde la última anotación (tiros libres incluidos) o desde la última **canasta en juego**; sin anotaciones cuenta desde `since` (el inicio del partido por defecto).
- `last_shots` (últimos N intentos, del equipo o de un jugador) y `trailing_makes` (aciertos seguidos al final) para rachas; `player_points`.
- `run_causes(propio, rival, nombres, config)`: causas **ordenadas** de un mal tramo, en español (`{kind, count, points, text}`): pérdidas (con el jugador que las concentra si tiene 2 o más), rebotes ofensivos del rival, tiros libres fallados, triples y tiros libres del rival, tiro propio frío (< 30 %). Cada causa necesita `RuleConfig.cause_min_count` eventos (2) y se dicen como mucho `cause_max` (3); los pesos que las ordenan son heurísticos, sin calibrar. Base del diagnóstico de parciales y sequías (R1, R2, P1).
Vectores: `windows.stats`, `windows.gaps`, `windows.shots` y `windows.causes`.

## Tiempos muertos FIBA y fase del partido: timeouts.py, game_context.py (#239)
- **Tiempos muertos** (`live_core/timeouts.py`): `timeouts_left(snap, equipo)` aplica el reglamento FIBA: **2 en la 1.ª parte, 3 en la 2.ª** (como mucho **2 en los últimos 2:00 del 4.º**: dentro de esa ventana `min(3 − usados, 2 − usados en la ventana)`) y **1 por prórroga**; los no usados no se acumulan y nunca sale un número negativo.
  - `last_timeout`, `timeout_within(snap, equipo, s)` («recién pedido») y `episode(snap, equipo)` = `periodo:segundo` del último tiempo muerto propio del periodo (o del inicio del periodo): una clave construida con él deja que una alerta sobre el mismo problema vuelva a saltar **después** de que el entrenador reaccione y no antes.
  - El snapshot solo guarda los segundos de cada tiempo muerto (`teams[id].timeouts`), así que el periodo se deduce del reloj: uno pedido justo al abrirse un periodo cuenta para el nuevo, y los posteriores al reloj del snapshot se ignoran.
  - Un equipo que el snapshot no conoce tiene el presupuesto completo.
- **Fase del partido** (`live_core/game_context.py`): `game_phase(snap, propio, rival, config)` → `{phase, margin, remaining_s}` (margen desde el lado propio). **`decided`**: |margen| ≥ `decided_margin` (20) con menos de `decided_remaining_s` (8:00) del 4.º. **`close_late`**: |margen| ≤ `close_margin` (6) con `close_remaining_s` (2:00 desde #932, feedback 2536159; antes 4:00) o menos del 4.º, o en prórroga dentro de ese margen. Si no, `normal` (también sin los dos equipos en el marcador). Umbrales **provisionales**, a confirmar con el staff.
- **Ajuste de la severidad** (`adjust_for_phase`, `PHASE_SHIFT`): en `decided` bajan un nivel `four_factors`, `rival` y `gestion`, y las faltas **y la rotación (fatiga) se mantienen** (#320: ahí solo se muestran fatiga y rotación, ver *Feedback de la 0.2.5 en el motor*); en `close_late` suben un nivel `faltas` y `gestion` (tiempos muertos) y baja `rotacion` (los mejores se quedan en pista).
  - Una alerta cuya severidad cambia lleva la fase en la clave (`clave~fase`) y en la evidencia (`phase`, `base_severity`); la que la fase deja igual conserva su clave.
  - **Duplicados** (`AdviceEngine._is_new`, `_record`): una alerta que la fase cambia cuenta lo ya dicho con su clave sin etiquetar (un cambio de fase no repite lo que el staff ya vio, ni en las de un solo disparo ni dentro de la ventana de re-armado). Al revés depende: la dicha **rebajada** no bloquea la normal, que sale cuando el partido se reabre; la dicha **más alta** (faltas y gestión en `close_late`) cuenta también como dicha en su clave normal y no se repite cuando el final deja de estar igualado (#1453: le pasaba al 28 % de los banquillos con un final igualado, hasta 8 alertas de golpe).
  - La repetición de una clave etiquetada sigue siendo `clave~fase#n` (ver #234).
  - Se apaga con `rules_off: ["game_context"]` (`config.FEATURE_IDS`: funciones del motor que se apagan como una regla pero no tienen alertas propias).
- **Análisis** (`analysis.context`): `{phase, margin, remaining_s, timeouts: {own, rival}}` para la app (tipo `GameContext` en `engine/types.ts`; aún sin tarjeta). Base de R7, F2 (presupuesto de tiempos muertos) y C1 (cierre igualado).

## Reglas de alertas: catálogo por familia (rules_*)
Efecto de cada regla sobre los conteos de alertas de Zamora–León: [historia](evaluaciones/2026-11-27_historia-live.md#efecto-de-cada-regla-en-zamoraleón-conteos-de-alertas).

### Revisión de las reglas actuales (#241): foul_trouble, team_fouls, rival_run, turnover_streak, fatigue_high, four_factors_lever
Una regla **no se repite por tiempo**: cada cosa nueva es una clave nueva y, si no hay nada nuevo, se calla. Quedan con `rearm_s` solo las que lo piden a propósito (`formation_lineup`, #272); `fatigue_rearm_s` y `ff_lever_rearm_s` siguen en `RuleConfig` pero ya no los usa ninguna regla. Las reglas del parcial y las pérdidas pasan a `live_core/rules_run.py`; `rules_team.py` queda para las faltas. `RuleContext` gana `recommender` (para reglas que proponen relevos) y `memory` (lo que una regla recuerda entre evaluaciones, uno por motor).
| Regla | Cambio |
|---|---|
| **R4** `foul_trouble` | **2 faltas: aviso solo en la 1.ª parte y solo para las propias (#622, 28/10/2026: lo esperaba el staff antes de la 3.ª; #929: como mínimo aviso, no info; `evaluate_player_fouls(early_notice=True)`, el recomendador no lo pide)**, nunca en la 2.ª; |
| **F3** `team_fouls` (bonus propio) | gravedad por el tiempo de periodo que queda: a punto de entrar en bonus, aviso (info con menos de `bonus_short_left_s` = 2:00); ya en bonus, crítica con más de `bonus_long_left_s` (5:00), aviso hasta 2:00 e info después. Una sola alerta por periodo. **Qué cuenta** (`fouls.is_team_foul`, `bonus_fouls`; #1441, también para `rival_near_bonus` y el briefing del cierre): toda falta de una jugadora, sea del tipo que sea (FIBA 42.1.1), no las del entrenador ni el banquillo, y **la prórroga sigue con las del 4.º cuarto** (42.1.3: «Equipo con 5 faltas desde el 4.º cuarto…»). Comprobado con los tiros libres del feed: con 3 contadas, el 43 % de las personales los da; con 4, el 98 %, también en la prórroga (5.289 partidos FEB) |
| **R8** `rival_foul_trouble`, `rival_near_bonus` | un rival importante (`avg_min` ≥ `rival_important_avg_min_s`, 20 min) es **aviso**; |
| **R1** `rival_run` | niveles por puntos netos en `run_window_s` (150 s): info desde `run_net_info` (6), aviso desde `run_points` (8) y crítica con 8 o más del rival sin respuesta; las causas del tramo (`run_causes`) en el texto; propuesta de tiempo muerto si quedan; calla en el minuto siguiente al nuestro; clave `rival_run:<episodio>:<nivel>` |
| **R3** `turnover_streak` | ≥ `turnover_streak` (5, antes 4: #426) pérdidas propias en `turnover_window_s` (300 s); propone tiempo muerto (si quedan); si un jugador tiene `turnover_player_min` (3) o más de las pérdidas, lo nombra («3 de Ana») y propone «Sacar a Ana del manejo del balón» (táctica con `player_id`); calla tras nuestro tiempo muerto; los relevos del recomendador van después; clave por episodio |
| **R5** `fatigue_high` | escalada **aviso (índice 80 = `fatigue_alert_index` = `fatigue_warning_index`) → crítica (`fatigue_critical_index`, 95)**; |
| **R6** `four_factors_lever` | solo si **cambia la palanca** o su déficit **empeora `lever_step_pts100` (5)** puntos por 100 respecto al peor ya dicho, medido sobre el valor **sin contraer** (`pts100_raw` en el análisis); |
| **R7** contexto | hecho en #239 |

#### Detalle de la tabla: Revisión de las reglas actuales
- **R4** `foul_trouble` · Cambio (sigue):
  - 3 faltas solo con más de `foul_min_left_s` (6:00) de partido por jugar: **aviso en cualquier parte** (#929: antes info en la 1.ª, por debajo de la 2.ª falta); 4 faltas, crítica siempre; **5 faltas (eliminada): aviso una vez por jugadora propia, «Reorganizar el quinteto»** (#1211, feedback 0.8.0). Los mensajes dicen las faltas del partido, sin «en el periodo».
  - **Ninguna alerta de faltas en los últimos `foul_quiet_last_s` (40 s) del partido** (#403, `rules_fouls.game_end_quiet`; la prórroga cuenta su propio periodo):
  - ni la 3.ª ni la 4.ª propia, ni `rival_foul_trouble`, ni `rival_foul_pair` (apenas queda tiempo para usarlas). No afecta al final de un cuarto.
  - `evaluate_player_fouls(…, seconds_left, min_left_s)`; `clock.game_seconds_left`
- **R8** `rival_foul_trouble`, `rival_near_bonus` · Cambio (sigue):
  - el texto y la propuesta táctica dicen «Balón a X, que provoca contacto (N % en tiros libres)» (#698: la propia en pista que a la vez provoca contacto, z de `ftr` ≥ `contact_ftr_z` (0,5), y convierte,
  - `ft_pct` ≥ `contact_min_ft_pct` (0,65); gana el mayor producto de ambos;
  - un paquete sin `ft_pct` decide solo por contacto y no dice el porcentaje) o, sin nadie así, «Atacar el aro y forzar el contacto»
- **R5** `fatigue_high` · Cambio (sigue):
  - la banda «info» (60-80) se cerró en #426 (era el 62 % de las alertas de fatiga y no se seguía más);
  - en partido decidido el índice baja `decided_fatigue_offset` (15), una vez por nivel y stint (clave `fatigue:<id>:<segundo en que empezó el stint>:<nivel>`);
  - con parcial propio (≥ `own_run_net`) o el jugador en racha (3 tiros de campo seguidos anotados) baja un nivel (nunca por debajo de info), lo dice y lleva `~context` en la clave.
  - **Espera mientras un tiempo muerto está abierto** (#400): FEB escribe las sustituciones de la parada *después* de la línea `timeout` (mismo reloj) y un sondeo puede caer en medio, con el quinteto viejo en pista;
  - si el último evento es un tiempo muerto del segundo actual (`rules_rotation._stoppage_open`) la regla no emite y la clave no se guarda, así que sale con el siguiente evento si sigue en pista.
  - Los pesos del índice siguen sin calibrar; el umbral sí (calibración de 3 temporadas, #426)
- **R6** `four_factors_lever` · Cambio (sigue):
  - la palanca ya dicha se mantiene mientras siga costando puntos y la nueva no sea claramente peor (histéresis). Memoria en `ctx.memory["lever"]`.
  - El mensaje lleva también el valor sin contraer · **y no antes de `ff_lever_gap_s` (300 s) después de la anterior** (22/10/2026: 1,10 por 10 min, 55 % repetida, 21 % seguida;
  - el cambio espera y se dice entonces si sigue cumpliéndose) Texto en lenguaje de staff (#566, 0.4.0;
  - una guarda con `ast` lo exige a todas las reglas: ver TESTING):
  - «Tiro: acertamos el 60 % de nuestros tiros (los triples valen más) frente al 75 % del rival: nos cuesta unos 12 puntos cada 100 posesiones», sin siglas ni referencia al ajuste con el histórico (el número del mensaje es el ya ajustado).

### Fatiga con poca muestra y suelo absoluto (#479, feedback 0.3.2)
- Reglas (umbrales confirmados por el usuario el 22/10/2026): 1) una línea base de **menos de 3 partidos (`fatigue_min_games`) o de 8 tramos (`fatigue_min_stints`) no se usa**: se toma el tramo por defecto (`fatigue_default_avg_stint_s` = **300 s**) y se dejan fuera los componentes de minutos (un paquete que no dice su muestra, como los antiguos, se fía como antes);
  - 2) **suelo absoluto**: ninguna alerta con menos de 5:00 seguidos en pista (`fatigue_floor_warning_s`) ni crítica con menos de 7:00 (`fatigue_floor_critical_s`);
  - 3) la tarjeta dice el **tramo habitual** («3:35 seguidos en pista (su tramo habitual: 1:48)») y la evidencia lleva `avg_stint_s` y `sample {games, stints, trusted}`.

### Reglas que estaban aplazadas (#249 a #253): P5, P6, J8, G4, C2, W1
Las cinco reglas de prioridad C del catálogo, integradas al cerrar la épica #260. Sin datos nuevos en el paquete ni en el estado. Umbrales **provisionales** en `RuleConfig`.
| Regla (id de `RULE_IDS` · id de la alerta) | Dónde | Condición | Texto y propuesta |
|---|---|---|---|
| **P5** `after_timeout_scoring` · `rival_scores_after_timeout` (#249) | `rules_flow.py` y `windows.scores_after_timeouts` | el rival anota (≤ `timeout_score_window_s` = 30 s) tras ≥ `timeout_score_n` (2) de al menos `timeout_score_min` (2) tiempos muertos suyos; un tiempo muerto aún dentro de su ventana y sin canasta no cuenta | info `rival` «anota al salir de sus tiempos muertos (2 de 3)»; táctica «Defensa especial del saque». Clave por número de tiempos muertos contados: vuelve si crece |
| **P6** `period_edges` · `period_edge_deficit` (#250) | `rules_summary.py` | en la pausa (mismo disparo y respaldo de 60 s que C3), los **primeros** o los **últimos** `edge_window_s` (2:00) de los cuartos jugados suman ≤ −`edge_net` (6) con ≥ `edge_min_periods` (2) cuartos negativos | info de categoría `resumen`: «Inicios de cuarto: −5, −4 (−9 acumulado). Preparar la salida del próximo cuarto» / «Cierres de cuarto…»; una vez por tipo y pausa (`edges:<tipo>:<periodo>`) |
| **J8** `own_orb_player` · `own_orb_player` (#251) | `rules_players.py` | una propia en pista con ≥ `orb_player_min` (3) rebotes ofensivos y ≥ `orb_player_excess` (2) sobre lo que dan sus minutos y su tasa (`rates.orb40` del paquete, 1,5 por 40 sin ella) | info «mantenerle en pista»; **su aviso de fatiga baja un nivel** («está dominando el rebote ofensivo», en `_reason_to_keep`). Vuelve cada 3 rebotes |
| **G4** `static_offense` · `static_offense` (#252) | `rules_flow.py` | ≥ `static_min_fgm` (10) canastas con asistencias / canastas ≤ `static_ast_share` (0,35) | info «Juego estático: 3 asistencias en 10 canastas (30 %). Mover el balón»; una vez por mitad; nunca con acta básica (#1440) |
| **C2** `comeback_plan` · `comeback_plan` (#253) | `rules_closing.py` (usa `PaceModel`) | 4.º cuarto, ≥ `comeback_margin` (8) abajo y ≤ `comeback_left_s` (10:00) | info: posesiones que quedan por equipo (ritmo actual × tiempo), **netos por posesión que hacen falta** frente a los de hoy y el consejo: |
| **W1** `win_flip` · `win_flip` (#258) | `rules_winflip.py` (usa `WinProbabilityModel`) | la probabilidad de victoria **cae `wp_flip_drop` (0,20) o más en `wp_flip_window_s` (300 s)**: se compara la actual con la más alta de la ventana (la regla guarda el historial en `ctx.memory`, sin estado nuevo en el motor; un salto atrás del reproductor lo recorta) | warning (categoría `probabilidad`): «ha caído de X % a Y % en los últimos 5 min (experimental)» con la **palanca principal** de la probabilidad (#256) y, si es un factor, la propuesta del recomendador; sin palanca fiable avisa igual. |

#### Detalle de la tabla: Reglas que estaban aplazadas
- **C2** `comeback_plan` · `comeback_plan` (#253) · Texto y propuesta (sigue):
  - posesiones extra si hacen falta ≥ `comeback_hard` (0,5), ritmo normal si no. **Calla si hacen falta más de `comeback_max_need` (1,5)**:
  - una remontada imposible no es un plan (en Zamora–León salía «+3,76 netos por posesión»). Cada 4 minutos de reloj.
  - Provisional hasta tener la probabilidad de victoria calibrada (épica #261) · una vez por bloque de `comeback_every_s` (360 s; antes 240, 49 % repetidas el 22/10/2026): como mucho dos en los últimos 10 minutos
- **W1** `win_flip` · `win_flip` (#258) · Texto y propuesta (sigue):
  - `rearm_s` = la ventana (no se repite mientras el punto alto siga dentro). Se silencia en partido decidido.
  - **Provisional**: umbral a confirmar con el staff y **amplifica el error de la franja media** de la probabilidad (en Zamora–León salta 2 veces, una de ellas en el 1.er cuarto): valorar con uso real

### Zonas de tiro propias y del rival (#247): rules_zones, Z1-Z5
`live_core/rules_zones.py`, sobre las familias de zonas de `rules_rival` y su `_expected` (la propia temporada del paquete contraída a la liga con `zone_shrink_n0`). Umbrales **provisionales** en `RuleConfig`.
- **Datos nuevos**: el snapshot lleva **`zone_players`** (equipo → jugadora → zona → `{a, m, pts}`):
  - el SHOTCHART trae el **dorsal** (`player`, verificado: los 121 tiros del partido de muestra casan con el `no` de la caja) y `LiveEngine` lo mapea a la jugadora con la caja (`engine._dorsals`; «04» y «4» son el mismo dorsal; un tiro de dorsal desconocido cuenta para el equipo pero no para ninguna jugadora; las jugadoras suman el equipo zona a zona, comprobado en el partido de muestra).
  - El paquete añade a `tables.zones` **`own`** (las zonas de tiro de nuestro equipo) y **`rival_conceded`** (las zonas de los tiros que la defensa del rival ha dejado hacer), junto a `league` y `rival`.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **Z1** `own_zones` · `own_zone_hot` | familia con ≥ `zone_min_attempts` (7), ≥ `zone_min_makes` (3) y `zone_pps_excess` (0,7) pts/tiro por encima de lo esperado | info «Desde el aro anotamos 6/6 … Insistir por ahí»; categoría `four_factors` |
| **Z2** `own_zones` · `own_zone_cold` | ≥ `zone_min_attempts` (7) intentos y `zone_pps_excess` (0,7) pts/tiro por debajo de lo esperado | info «Cambiar la selección de tiro» |
| **Z2** `own_zones` · `own_zone_selection` | la **media distancia** concentra ≥ `zone_share` (35 %) de los tiros, ≥ `zone_share_excess` (15 puntos) sobre lo habitual y ≥ `zone_min_share_attempts` (8) | info «Mala selección: buscar tiros cerca del aro o desde el triple» |
| **Z3** `rival_defence_zones` · `rival_concedes_zone` | el rival concede en la temporada ≥ `zone_concede_excess` (0,15) pts/tiro sobre la liga (contraído, con ≥ 20 tiros de temporada) **y** nosotras ya anotamos ahí en directo (≥ `zone_confirm_attempts` (3) y al menos la media de la liga) | info `rival` «Atacar por ahí»; sin `rival_conceded` en el paquete no dice nada |
| **Z4** `rival_zone_player` · `rival_player_zone` | una rival con ≥ `zone_player_min_attempts` (4), ≥ `zone_player_min_makes` (3) y ≥ `zone_player_pps` (1,5) pts/tiro desde una familia | aviso `rival`, táctica «Negarle X a Y» con su jugadora; una vez por jugadora y familia |
| **Z5** `paint_battle` · `paint_battle` | diferencia de puntos en la pintura (aro + zona) ≥ `paint_diff` (14) | detrás: aviso «Cerrar la zona»; delante: info «Seguir atacando dentro»; una vez por sentido y periodo |

### Quintetos y +/- individual en vivo (#248): lineups, R9, J7
`live_core/lineups.py` (`LineupTracker`, que posee `LiveGame`) y `rules_plusminus.py`. Umbrales **provisionales** en `RuleConfig`.
- **Estado**: con los cinco en pista de cada equipo, `tick` reparte los segundos al quinteto (solo con exactamente 5), `points` da cada canasta como «a favor» al quinteto de quien anota y «en contra» al rival y al **+/-** de cada jugadora en pista, y `refresh` abre el tramo (*stint*) del quinteto nuevo cuando cambian los cinco.
  - El snapshot lleva, por jugadora, **`pm`** (todo el partido) y **`stint_pm`** (desde que entró) y, por equipo, **`lineups`** (cada quinteto con `seconds`, `pts_for`, `pts_against`, `stints`, el más jugado primero) y **`lineup_now`** (el quinteto en pista con lo de SU tramo actual y `since`, el segundo en que entró).
  - **`lineup_gap`** (#1124) cuenta, por equipo, los segundos de juego con 4 o 6 en pista (una sustitución que FEB no escribió): no acreditan a ningún quinteto y así el hueco es visible, no silencioso;
  - `lineup_gap` cuenta también el juego legítimo con menos de cinco (ocho inscritas y el resto eliminadas: es inusual pero legal);
  - la regla de fatiga no habla con el equipo propio sin exactamente cinco en pista salvo que no pueda poner cinco (las que no tienen cinco faltas ni están descalificadas, en pista o en el banquillo, son menos de cinco: entonces jugar con cuatro es lo que parece;
  - una lesión no está en el feed, así que ahí se calla), y una jugadora que salió y vuelve a actuar (tiro, rebote, pérdida…) sin línea de entrada se da por en pista (una falta no la devuelve, ni una línea tardía de antes de su salida, ni una acción en los 10 s siguientes a su salida: el reloj de un cambio no es exacto, partido real 2536311).
- **Cinco previsto cuando el feed no lo escribe (#1299)**: FBCYL y algunos partidos de FEB (Universidad de León–Babieca) no traen las entradas del salto, y el motor solo pone en pista a quien actúa. `live_core/forecast_starters.py` (`forecast_starters`, llamado por `LiveSession.update` sobre el snapshot, antes de las reglas) completa hasta cinco por equipo con quienes más veces empiezan (`starts` del baseline de cada jugadora en `tables.players`/`rival_players`, que cuenta `SeasonAccumulator` con `tip_off_starters` en FEB y FBCYL), solo en el 1.er cuarto y mientras el equipo no tenga ninguna sustitución, y las marca `forecast: true`; sin `starts` o con menos de cinco, solo las que haya. Es lo que se **muestra** (el estado del motor, minutos y quintetos no cambian). La app dibuja la prevista con un punto hueco «○» y «En pista (prevista)»; en cuanto el feed da el cinco o hay un cambio, desaparece lo previsto. Los paquetes anteriores no traen `starts`: se regeneran.
- **Partido terminado (#1215)**: `LiveGame(starters=...)` pone en pista desde el segundo 0 a las titulares que da `src/pbp/onoff_stats.tip_off_starters` (FEB y fuentes externas: `inn` de la caja; FBCYL o caja sin cinco `inn` exactos —ninguno, o una fuente que marca solo algunas—: `fbcyl_starters`); en directo no se pasa y una titular entra en pista con su primer evento. `game_onoff` (mismo módulo) recorre así un partido terminado y da por cinco en pista, combinación de 2 a 5 (`segments`: las veces que coincidieron; un tramo sin cinco no las corta) y jugadora ON/OFF lo que cambió cada evento en la caja del motor, los segundos y las posesiones del tracker (`analyse_game`, lo que guarda `DERIVED`), cada una en el cinco en pista en la línea que la cierra (convención del 30/11/2026); sin cinco exactos, a `gap`. Validado: el +/- ON de todas las jugadoras de 2536901 es el `pllss` oficial.
- **Validado con datos reales**: el +/- de **todas** las jugadoras del partido de muestra coincide con el `pllss` de la caja oficial de FEB; los puntos de todos los quintetos suman el marcador de cada equipo y el tiempo suma el partido.
- **Paridad con la web**: la web publica los quintetos de `src/pbp/onoff_stats.game_onoff` (#1215), el mismo modelo de pista: segundos y puntos iguales a los del motor en el partido de muestra (`test_live_prep_lineups.py`).
- **Paquete** (`tables.lineups`, antes siempre vacío): los `LINEUPS_PER_TEAM` (30) quintetos más jugados del equipo propio y del rival en la temporada: `team_id, players, seconds, pts_for, pts_against, stints, games, net40`. Se descartan los de 0 segundos.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **R9** `lineup_net` · `lineup_net` | el quinteto propio en pista lleva ≤ −`lineup_net` (6) tras ≥ `lineup_min_s` (3:00) juntos | aviso «Valorar cambio» con los nombres, el neto y, si el paquete tiene el quinteto con ≥ `lineup_season_min_s` (10 min), su net rating por 40 min de la temporada; relevos del recomendador para el peor de los cinco (su `stint_pm`). Una vez por tramo |
| **J7** `player_plus_minus` · `player_plus_minus` | una jugadora propia en pista con ≤ −`pm_player_net` (8) desde que entró, ≥ `pm_player_min_s` (4:00) en pista y ≥ `pm_player_gap` (3) peor que la media de sus compañeras en pista | info «Valorar relevo» con los relevos del recomendador. **Calla si todo el quinteto va mal** (es un problema del quinteto, lo cubre R9) y mientras R9 está activa. Una vez por tramo |

### Analítica clutch por jugadora (#274): clutch.py
Qué hace una jugadora en un final igualado, desde los partidos previos (`live_core/clutch.py`, `state.py` y `package_builder.py`).
- **Ventana**: la de `close_late` (`close_margin` 6 y `CLUTCH_WINDOW_S` 4:00 del 4.º cuarto, o prórroga; **no** es la de `close_late`, que pasó a 2:00 en #932: la muestra de los paquetes conserva sus 4:00). La diferencia que cuenta para un evento es la **anterior** al evento. Se usan los valores por defecto de `RuleConfig`, no los del paquete.
- **Estado**: cada jugadora del snapshot lleva `clutch` y `q4` (`fga, fta, ftm, tov, pts, sec`): los intentos, tiros libres, pérdidas, puntos y **segundos en pista** dentro de la ventana y, aparte, en todo el 4.º cuarto (el respaldo). Los segundos se reparten por intervalos entre relojes y solo cuenta la parte que cae en la ventana (la ventana puede abrirse en mitad del intervalo).
- **Paquete** (`tables.players[pid].clutch` y lo mismo en `rival_players`): `clutch.summarize` con los totales de la temporada.
  - **Responsabilidad** (`usage`): (tiros + pérdidas) por 10 min, con un tiro libre = 0,44, contraída a su uso normal con un prior de `SHRINK_SECONDS` (10 min). Es la estable: son pocos minutos por partido.
  - **Acierto** (`pps`): puntos por tiro contraído a los de su temporada (`pps_season`) con un prior **mucho más fuerte** (`PPS_PRIOR_SHOTS` = 60 tiros) y `ft_pct` de tiros libres contraído al de su temporada. `effective` es verdadero solo si el acierto contraído supera el de su temporada.
  - **Muestra**: `basis: "clutch"` con `sample: "ok"` desde `MIN_SECONDS` (4 min); por debajo usa el 4.º cuarto (`basis: "q4"`, `sample: "small"`: «muestra pequeña»); sin ninguna, `basis: "none"`.
- Esquema **aditivo**: un paquete sin `clutch` sigue funcionando. Cambia el digest del snapshot y los vectores. Sin cambio en las alertas actuales; lo usa K2 (#275) en el briefing de cierre.
- **Límite**: el partido real grabado (Zamora–León) no tuvo cierre igualado, así que no hay datos reales de clutch para validar; los tests son sintéticos.

### El cierre, el resumen y el ritmo (#246): C1, C3, C4, G1, K2
Umbrales **provisionales** en `RuleConfig`.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **C1** `closing_briefing` · `closing_briefing` (`rules_closing.py`) | cierre igualado (`close_late`: 2:00 o menos y ±6, o prórroga; 4:00 hasta #932); **un briefing por periodo** (`closing:<periodo>`); necesita `game_context` | aviso que el cierre sube a crítico: tiempos muertos que quedan (propios y del rival), faltas de equipo del bonus, |
| **C3** `period_summary` · `period_summary` (`rules_summary.py`) | fin del 1.º, 2.º (descanso: **toda la 1.ª parte**) y 3.º periodo (`remaining == 0`); si el sondeo no vio ese instante, **hasta `summary_grace_s` (60 s) después de empezar el siguiente** (la clave `summary:<periodo>` evita repetirlo) | info de categoría nueva **`resumen`** (etiqueta «Resumen», icono `ListChecks`, color `--cat-resumen`): marcador del periodo, |
| **C4** `advantage_management` · `advantage_management` | 4.º periodo, +`advantage_margin` (10) o más con menos de `advantage_remaining_s` (5:00) | info; tres tácticas: gastar reloj, no conceder triples, evitar faltas |
| **G1** `pace_control` · `pace_control` | **solo en los últimos `pace_max_left_s` (360 = 6:00) del partido** (#401) y con la **palanca de ritmo** de la probabilidad de victoria (`WinProbabilityModel.levers`: posesiones restantes estimadas, rating neto estimado y marcador) valiendo ≥ `pace_min_gain` (0,01) de probabilidad | info: **bajar** el ritmo si vamos por delante («evitar el vuelco»: menos posesiones, menos varianza), **subir** si vamos por detrás («forzar la remontada»); cuenta con ~N posesiones por equipo, marcador y proyección; con el partido decidido la palanca es ruido y calla; clave `pace:<sentido>:<periodo>`. Umbrales provisionales a confirmar con el staff |

#### Detalle de la tabla: El cierre, el resumen y el ritmo
- **C1** `closing_briefing` · `closing_briefing` (`rules_closing.py`) · Texto y propuesta (sigue):
  - **tiros libres propios de hoy si son malos** (T5 integrado: ≥ `ft_cold_min_attempts` con ≤ 50 %) y, **si el paquete trae `ft_pct`**,
  - las 2 mejores tiradoras de tiros libres en pista y a quién hacer falta del rival (las 2 peores en pista).
  - Propuestas: tiempo muerto, «Balón a X y Y», «Hacer falta a Z»
- **C3** `period_summary` · `period_summary` (`rules_summary.py`) · Texto y propuesta (sigue):
  - hasta **3 claves** (las primeras que se cumplen de: **remontada** (#402, #419: **dentro del periodo resumido**: el punto más bajo del neto desde que empezó —el marcador de salida cuenta— ≥ `summary_comeback_deficit` 8 por debajo de cero y ≥ `summary_comeback_recovery` 8 recuperados hasta el final;
  - el descanso lo mide sobre la 1.ª parte entera, «Remontada en la 1.ª parte: de -10 a +6»;
  - un déficit de un cuarto anterior ya no se cuenta), su complementario **parcial en contra** (caída del marcador neto ≥ `summary_collapse_drop` 10 desde su mejor punto dentro del periodo; #1348: si el periodo cerró por encima de donde acabó la caída, el texto lo dice: desde un empate, «Llegó a ir -12 (…) y acabó en -10» (es una desventaja, no un parcial); desde una ventaja, «Parcial en contra: -14 (…); acabó en -8» (`rules_summary._conceded_run_text`);
  - ajuste «parar el parcial antes»), pérdidas, rebotes ofensivos del rival, anotadora rival ≥ 8, tiros libres, triples, triples del rival, tiro de campo, faltas de equipo y, si queda hueco, **parcial del cuarto** ≥ `summary_period_net` 8;
  - umbrales provisionales) y 1-2 ajustes, que van **como propuestas** y no en el mensaje (#421).
  - Un periodo tranquilo dice «Sin claves destacadas». **Ritmo (#419, `summary_pace.py`)**:
  - el mensaje acaba con el ritmo del periodo (posesiones por 40 min, media de los dos equipos, `FGA − ORB + TOV + 0,44·TL` sobre el registro) «frente a N antes» (el partido hasta ahí) y «habitual: X el nuestro e Y el rival» si el paquete lo trae;
  - sin ≥ 8 posesiones por equipo en la ventana no hay línea.
  - Solo es **clave** `pace` si el cambio ≥ `summary_pace_delta` 4 va con el resultado del periodo (≥ `summary_pace_min_net` 3 puntos):
  - más rápido y ganado → «Mantener el ritmo alto…», más lento y perdido → «Subir el ritmo…». Ya no hay ninguna frase de ritmo sin dato

- **K2 (#275)** en el mismo briefing, con los datos clutch del paquete (`clutch`, ver *Analítica clutch por jugadora*):
  - **las 2 rivales en pista que más responsabilidad asumen** en un cierre (por `usage`; la etiqueta «eficaz» solo si su acierto contraído supera el de su temporada; «muestra pequeña» si el dato sale del 4.º cuarto) con la táctica «Vigilar a X y Y en el cierre», y **a quién buscar en el equipo propio** (las 2 propias en pista con más responsabilidad, las eficaces primero: «Buscar a X y Y en el cierre»).
  - Solo jugadoras en pista; sin `clutch` en el paquete no dice nada de esto.
  - La evidencia lleva `rival_clutch` y `own_clutch`.
- **Paquete** (`package_builder`): cada jugadora de `tables.players` y `rival_players` lleva `fta` y **`ft_pct`** (porcentaje de tiros libres contraído a la media de la liga con `FT_PRIOR_ATTEMPTS` = 10 intentos de peso: un 1/1 no es una tiradora del 100 %) y `baselines.ft_league_pct` (la media de liga, con las jugadoras que cumplen `MIN_LEAGUE_SECONDS`). Esquema **aditivo**: un paquete antiguo sin esos campos sigue funcionando y C1 deja fuera esa parte.
- **`RuleContext`** gana `pace` (el `PaceModel` del motor).

### Sanciones, tiempos muertos y faltas en el cierre (#245): F1, F2, T1, T2, F4, V2
Umbrales **provisionales** en `RuleConfig`.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **F1** `disqualification` · `disqualification_risk` (`rules_discipline.py`) | una jugadora con **una** flagrante (o antideportiva) o **una** técnica de categoría 1 (FIBA 2026, 41.4: se descalifica con 2 flagrantes, 2 técnicas de categoría 1 o 1 de cada; la disruptiva y la técnica de categoría 2 no suman) y que no esté ya fuera | propia: aviso «tiene una falta flagrante: otra más y queda descalificada. Defender sin riesgo», con la palabra del feed; rival: info «atacarle». Clave `sanction:<id>:<u><t>`: una vez por situación |
| **F2** `timeout_budget` · `timeout_budget` (`rules_timeouts.py`) | 4.º cuarto, entre 4:00 (`timeout_budget_s`) y 2:00 y los **3** tiempos muertos de la 2.ª parte sin usar: en el último 2:00 solo caben 2 | aviso «usar uno antes o se pierde»; propuesta de tiempo muerto con los que quedan |
| **F2b** `first_half_timeouts` · `first_half_timeouts` (`rules_timeouts.py`, #427) | 2.º periodo, con `half_close_s` (120) o menos y tiempos muertos propios sin usar: no pasan al descanso (FIBA: 2 en la 1.ª parte, sin arrastre); los entrenadores los gastan en el último 2:00 de Q2 y el 37 % de las mitades no usa ninguno | aviso con los 2 sin usar, info con 1: «usar uno para preparar la última posesión de la parte»; propuesta de tiempo muerto con los que quedan; una vez. El final del partido lo cubren `timeout_budget` y `closing_briefing` |
| **T1** `timeout_review` · `timeout_review` (`rules_timeout_review.py` + `timeout_review.py`, 23/10/2026) | un tiempo muerto de cualquiera de los dos equipos ya en el feed (y de hace menos de `timeout_fresh_s` = 300 s) | **Ventana del motivo y de «lo bueno y lo malo»: |
| **T2** `timeout_followup` · `timeout_followup` (mismo módulo) | pasados `timeout_review_window_s` (120 s) del tiempo muerto o acabado su cuarto (≥ `timeout_followup_min_s` 30 s; no cuenta lo del cuarto siguiente) | info: «Tras el tiempo muerto propio: 6-2 en los 120 s siguientes (+4). Ha funcionado / No ha funcionado / Sin efecto claro» (`timeout_followup_net` 3) con «Mantener lo que ha funcionado» o, si no, otro tiempo muerto si quedan y cambiar de defensa o de quinteto; del rival solo si **ha respondido** (`timeout_rival_answer_net` 4) con «Ajustar la defensa» |
| **F2** `timeout_budget` · `rival_no_timeouts` | 4.º cuarto, con 4:00 o menos, el **rival sin tiempos muertos** y diferencia ≤ `timeout_pressure_margin` (10) | info «presionar hasta el final»; categoría `rival` |
| **F4** `key_fouls_close` · `key_fouls_close` | cierre igualado (`close_late`), una propia **clave** (`avg_min` ≥ `rest_important_avg_min_s`) en pista con **4 faltas** | aviso que el cierre sube a crítico: «defensa sin riesgo, evitar la falta» (necesita `game_context` encendido) |
| **V2** `rival_foul_pair` · `rival_foul_pair` | **dos** rivales en pista con ≥ `rival_pair_pf` (3) faltas | aviso «atacarles»; clave con los dos ids · una pareja **nueva** no se dice antes de `rival_pair_gap_s` (300 s) de la anterior (61 % repetidas el 22/10/2026) |

#### Detalle de la tabla: Sanciones, tiempos muertos y faltas en el cierre
- **T1** `timeout_review` · `timeout_review` (`rules_timeout_review.py` + `timeout_review.py`, 23/10/2026) · Texto y propuesta (sigue):
  - la mayor de `timeout_review_window_s` (120 s) y `run_window_s` (150 s)** (#931, 2536159: un 6-0 que el aviso de parcial veía salía «sin motivo claro» porque empezó hace 140 s). info, una vez por tiempo muerto:
  - «Tiempo muerto propio/del rival (2.º cuarto, 3:38, 17-22): <motivo>. Ha ido bien: … Ha ido mal: …» con el **motivo** leído de los `timeout_review_window_s` (120 s) anteriores, sin cruzar el cuarto:
  - parcial en contra del que lo pide (`timeout_run_net` 6; sin otra causa, un parcial de `timeout_good_net` (4) ya es el motivo, #1213: el motivo y el «ha ido bien/mal» no se contradicen), última posesión del cuarto (≤ `timeout_last_possession_s` 45 s), `timeout_tov_n` (3) pérdidas, `timeout_drought_s` (90 s) sin anotar, jugadores cansados (índice de fatiga),
  - el rival anota casi todo (`timeout_scoring_n` 3 canastas con ≥ `timeout_scoring_pct` 75 %, #565),
  - el marcador en contra de ≥ `timeout_deficit` (6) en el partido (**nunca las faltas**, propias o rivales: una falta no es el motivo de un tiempo muerto, #563),
  - o «sin motivo claro: descanso o preparar una jugada»;
  - lo que ha ido bien/mal **para nosotros** (parcial, tiro, pérdidas, rebotes, triples del rival); propuestas:
  - la respuesta a la causa del parcial (salir al tirador, cerrar el rebote, asegurar la salida del balón, defensa alternativa…),
  - descanso con la rotación del recomendador si es fatiga,
  - y en un tiempo muerto del rival la defensa del saque y mantener la intensidad

- **Tipos de falta** (`fouls.foul_type`, #1451; las palabras de FEB, en DATA_FORMATS): `personal`, `offensive`, `disruptive`, `flagrant`, `unsportsmanlike`, `technical` (categoría 1 o sin categoría), `technical_2`, `disqualifying` y `disqualified` (fuera sin falta de equipo).
- **Contadores de la jugadora** (`state.py`, snapshot `players[id]`): `unsportsmanlike` (antideportivas y flagrantes) y `technical` (sin las de categoría 2) son lo que suma para la descalificación; `flagrant` (cuántas llama así el feed) y `disqualified` (una descalificante) solo aparecen si las hay. `fouls.is_disqualified` lo resume para las reglas. En el partido de muestra la única antideportiva (4.º cuarto, 5:24) sale con `(1, 0)` y las demás con `(0, 0)`. Una técnica del entrenador o del banquillo no es de ninguna jugadora.

### Jugadores en racha y jugadora clave rival (#244): rules_players, J1-J4, V1
`live_core/rules_players.py`, sobre `windows.player_form(log, equipo, jugador, ahora, ventana)` → `{pts, made_in_row}` (puntos y canastas de campo seguidas al final de sus intentos de la ventana; un fallo rompe la racha). Umbrales **provisionales** en `RuleConfig`.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **J1** `rival_player_form` · `rival_hot_run` | rival en pista con ≥ `hot_player_pts` (7) puntos en `hot_player_window_s` (3 min) o ≥ `hot_player_row` (3) canastas seguidas | aviso; táctica «2x1 o cambiar el emparejamiento sobre X»; una vez por jugadora y periodo |
| **J2** `rival_player_form` · `rival_dependence` | una rival con ≥ `dependence_min_pts` (12) y más del `dependence_share` (40 %) de los puntos de su equipo | info; táctica «Negar el balón a X»; una vez por jugadora y mitad |
| **J3** `own_player_form` · `own_hot_player` | lo mismo que J1 para una propia en pista | info «Buscarle»; **además el aviso de fatiga de esa jugadora baja un nivel** (R5 usa la misma definición de racha: `rules_rotation._reason_to_keep`) |
| **J4** `own_player_form` · `own_cold_player` | propia en pista con ≥ `cold_player_min_fga` (6) tiros de campo, eFG ≤ `cold_player_max_efg` (0,30) y un volumen ≥ `cold_player_volume_ratio` (1,5) veces el habitual (`rates.fg2a40 + fg3a40` del paquete × minutos jugados) | info; táctica «Buscar otro tirador»; sin línea base no dice nada |
| **V1** `rival_star_bench` · `rival_star_out` / `rival_star_back` | su jugadora clave (`rival_key_n` = 1: mayor producción = `avg_min` × `impact40.pts` del paquete) **sale** de pista → «momento de apretar» (info); **vuelve** con ≥ `key_return_pf` (3) faltas → aviso «atacarla» | recuerda quién estaba en pista en `ctx.memory["rival_star"]`: necesita evaluaciones en orden (como hace el motor) y no dice nada en la primera; cada salida es una clave nueva (`star_out:<id>:<n>`) |
- Categorías: J1, J2 y V1 `rival`; J3 y J4 `four_factors`. Sin cambios en la app. V1 (la jugadora clave por producción) y K2 (las que más asumen en el cierre, por clutch) son avisos distintos y se complementan.

### Reglas de flujo del partido (#242): rules_flow, R2, P2-P4, G2, G3, G5
`live_core/rules_flow.py`, sobre `windows` (`scoring_gap`, `field_goal_gap`, `window_stats`, `run_causes` y el nuevo `points_after_turnovers`: puntos del rival en los `tov_points_horizon_s` (8 s) siguientes a una pérdida propia, cada canasta una sola vez). Umbrales **provisionales** en `RuleConfig`.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **R2** `scoring_drought` · `own_drought` | propio sin anotar (los tiros libres cuentan) ≥ `drought_own_s` (4:00); crítica desde `drought_critical_s` (6:00) | aviso «Sequía de 4:21 sin anotar (causas del tramo)…»; propuestas: tiempo muerto (si quedan) y táctica «Cambio de sistema»; las causas son `run_causes` de la ventana |
| **R2** `scoring_drought` · `rival_drought` | rival sin anotar ≥ `drought_rival_s` (3:30) **y** nosotros hemos anotado después | info «ventana para correr» (categoría `rival`); táctica «Correr: transición y ritmo alto» |
| **P2** `scoring_drought` · `fg_drought` | sin canasta de campo ≥ `drought_fg_s` (3:00) pero con tiros libres entre medias (si no se ha anotado nada, lo dice R2) | aviso; táctica «Atacar el aro y cambiar de sistema» |
| **P3** `long_run` · `long_run` | neto ≤ −`long_run_net` (10) en `long_run_window_s` (5 min) | aviso; propuesta de tiempo muerto con los que quedan |
| **P4** `long_run` · `own_run` | neto ≥ `own_run_net` (8) en `run_window_s` (150 s) | info «no romper el quinteto y preparar la defensa tras el tiempo muerto del rival» |
| **G2** `game_flow_windows` · `rival_orb_window` | ≥ `rival_orb_n` (3) rebotes ofensivos del rival en `flow_window_s` (3 min) | aviso `four_factors`; táctica «Cerrar el rebote» y, con paquete de jugadoras, los relevos de la palanca `def_reb` |
| **G3** `game_flow_windows` · `points_off_turnovers` | ≥ `tov_points_n` (6) puntos rivales tras nuestras pérdidas en la ventana | aviso; táctica «Balance defensivo tras pérdida» |
| **G5** `game_flow_windows` · `rival_turnovers` | ≥ `rival_tov_n` (4) pérdidas del rival en la ventana | info `rival`; táctica «Mantener la presión defensiva» |
- **Una vez por episodio** (`timeouts.episode`: tramo desde el último tiempo muerto del equipo en el periodo; clave `drought:<periodo:segundo>`) y **callan el minuto siguiente a nuestro tiempo muerto** (`after_timeout_quiet_s`, 60 s): si la sequía sigue después, vuelven con la clave nueva. Categorías: R2/P2/P3/P4 `gestion` (la fase `decided` baja un nivel y `close_late` sube uno), G2/G3 `four_factors`, rival `rival`.

### Rachas de tiro de equipo (#243): rules_streaks, T1-T5
`live_core/rules_streaks.py`, sobre `windows.last_shots`. Una racha son los **últimos N intentos** de un tipo (del más antiguo al más reciente); sin N intentos todavía no hay racha. Umbrales **provisionales** en `RuleConfig`.
| Regla (id de `RULE_IDS` · id de la alerta) | Condición | Texto y propuesta |
|---|---|---|
| **T1** `cold_shooting` · `cold_fg_streak` | propio: ≤ `cold_fg_max_made` (0) de los últimos `cold_fg_n` (8) tiros de campo (dobles y triples) | aviso «Racha fría: 0/8…»; táctica «Juego interior y buscar la falta» |
| **T2** `cold_shooting` · `cold_3p_streak` | propio: ≤ `cold_3p_max_made` (0) de los últimos `cold_3p_n` (7) triples | info «Triples fríos…»; táctica «Atacar el aro, menos triples» |
| **T3** `rival_hot_shooting` · `rival_hot_streak` | rival: ≥ `hot_fg_min_made` (7) de los últimos `hot_fg_n` (8) tiros de campo | aviso; táctica «Cambiar de defensa o subir la presión» |
| **T4** `rival_hot_shooting` · `rival_3p_streak` | rival: ≥ `hot_3p_min_made` (5) de los últimos `hot_3p_n` (6) triples | info; táctica «Cerrar la línea de 3 puntos» |
| **T5** `free_throw_cold` · `ft_cold` | propio, todo el partido: ≤ `ft_cold_max_pct` (50 %) con ≥ `ft_cold_min_attempts` (8) intentos | info; en `close_late` es aviso; táctica «Balón a los buenos tiradores de tiros libres en el cierre» (se integra en C1, #246) |
- **Categorías**: T1, T2 y T5 `four_factors` («Juego»); T3 y T4 `rival`. Sin cambios en la app.
- **Repetición**: la clave de T1-T4 lleva el **bloque de N intentos** en el que está el equipo (`cold_fg:<intentos // N>`): una racha que sigue es la misma alerta y solo vuelve tras una ventana entera nueva de intentos, no en cada cambio de cuarto o tiempo muerto (con la clave por episodio salían 14 alertas en Zamora–León y con esta 7). T5 sale una vez en juego normal (`ft_cold:normal`) y otra en el cierre (`ft_cold:close_late`).
- **Volumen de triples (T2, #291)**: `cold_3p_volume` (dentro de `cold_shooting`): la parte de los tiros que son triples hoy supera en `three_volume_margin` (0,10) la habitual del equipo (`baselines.fg3_rate_own` del paquete: triples intentados / tiros de campo de toda la temporada; `fg3_rate_rival` es la del rival), con al menos `three_volume_min_fga` (12) tiros y un acierto de triple ≤ `three_volume_max_pct` (25 %).
  - Info «Volumen de triples muy alto (14 de 26 tiros, el 54 % frente al 30 % habitual) con 3/14. Atacar el aro»; una vez por bloque de `three_volume_block` (8) triples. Sin tasa en el paquete no dice nada.
  - **No salta en Zamora–León**: su paquete grabado es anterior a este campo.

### Feedback de la 0.2.5 en el motor (#316, #317, #318, #320)
- **Fatiga y tiempos muertos (#316)** (`state.TIMEOUT_CREDIT_S` = 30 s, provisional): un tiempo muerto, de **cualquiera de los dos equipos** (paran los dos), acredita descanso a quien está en pista, como ya hacían el descanso entre cuartos (`QUARTER_BREAK_CREDIT_S`, 90 s desde #930 —el descanso real es de 2:00; antes 60 s—) y el largo (reinicia el `stint`): el `stint` baja, los minutos jugados no. Cambia el índice y las claves de la alerta de fatiga (en el partido de ejemplo el índice máximo pasa de 60,5 a ~45; con 45 s de crédito era 39, demasiado).
- **Faltas de quien entra (#317)** (`Recommender._available`, `_with_fouls`; `RuleConfig.foul_risk_pf_first_period`=2, `foul_note_pf`=2): el recomendador ya excluía a quien tiene el aviso de faltas (3 o más) o 5; ahora, además, **en el 1.er cuarto con 2 faltas tampoco entra**, y cuando entra con **2 o más faltas** la propuesta lo dice («Entra con 2 faltas») y lleva `pf_in`. Vale para relevos, palancas y modo descanso.
- **Sin tiempo muerto tras otro (#318)** (`recent_timeout.adapt_for_recent_timeout`, `RuleConfig.timeout_recent_s`=120, 0 lo desactiva): si el equipo propio pidió un tiempo muerto en los últimos 120 s, una alerta que lo proponía **pierde la propuesta `timeout`**, su texto («Valorar tiempo muerto») dice «Ya hubo un tiempo muerto hace poco: valorar un cambio táctico o de rotación» y lleva una propuesta `tactic` en su lugar.
  - Las reglas de parcial ya callaban 60 s tras un tiempo muerto propio (`after_timeout_quiet_s`): esto cubre desde ahí hasta los 120 s y a todas las reglas con propuesta de tiempo muerto.
- **Partido decidido (#320)** (`game_context.kept_when_decided`, `RuleConfig.decided_only_rotation`=True, `decided_fatigue_offset`=15): con la fase `decided` (criterio sin cambios) **solo se muestran las alertas de fatiga y rotación** (categorías `rotacion` y `descanso`) más las que son reglas del juego (`disqualification_risk`, `formation_lineup`); el resto se **silencia sin registrarse**, así que vuelve si el partido se reabre.
  - La fatiga **no baja de nivel** y **avisa antes** (el índice sube 15 puntos antes de compararlo con los umbrales), y el relevo propuesto da **prioridad al banquillo** (`Recommender.suggest_rest`: quien menos ha jugado hoy), con el relevo de rol parecido como respaldo.

### Descanso en partido decidido (#273): rest_starters
Con la fase `decided` (ver *Tiempos muertos FIBA y contexto del partido*: |margen| ≥ 20 con menos de 8:00 del 4.º) el resultado ya no cambia: se propone **descansar a las importantes y dar minutos a los perfiles más bajos**.
- **Regla** `rest_starters` (`live_core/rules_rest.py`, en `RULE_IDS`; necesita `game_context` encendido y las líneas base del paquete). **Importante** = en pista, con `avg_min` ≥ `rest_important_avg_min_s` (1200 s = 20 min) y al menos `rest_important_today_s` (600 s = 10 min) jugados hoy. Una alerta **por jugadora importante y partido** (clave `rest:<id>`; si el partido se reabre y vuelve a decidirse no se repite), de las que más minutos llevan hoy a las que menos, y **cada alerta mete a alguien distinto**.
- **Quintetos del paquete en el recomendador (#132)** (`Recommender._lineup_signal`, `tables.lineups`; `RuleConfig.rec_lineup_min_s`=120, `rec_lineup_min_share`=0,01, `rec_lineup_prior_s`=1800, `rec_lineup_weight`=0,03): cada relevo `suggest_swaps` forma un quinteto nuevo;
  - si la temporada lo trae con al menos `rec_lineup_min_s` (**umbral adaptativo**: como mínimo 2 min juntos y como mínimo el 1 % de los minutos que el equipo ha jugado en la temporada, `partidos jugados × 40 min × 0,01` con `baselines.sample_games.own`;
  - propio de esta función: la alerta `lineup_net` sigue en `lineup_season_min_s` = 600 s), su net rating por 40 min **contraído a cero** por el tiempo juntos (`net40·s/(s+1800)`) mueve la puntuación (σ) y la propuesta lleva `lineup_net40`,
  - `lineup_seconds` y «El quinteto resultante: +X por 40 min en N min juntos».
  - No reemplaza al equilibrio del quinteto (un relevo desequilibrado sigue detrás).
  - Sin datos suficientes del quinteto no cambia nada; `suggest_rest` no lo usa. Pesos provisionales.
- **Modo «reparto de minutos»** (`Recommender.suggest_rest`): sin similitud de rol. Entra quien está en el banquillo, **ha jugado menos hoy y promedia menos minutos** que la importante, ordenados por minutos de hoy (quien no ha jugado, primero) y luego por minutos medios. Respeta faltas (no entra quien está en problemas o eliminado), fatiga y el mínimo de jugadoras de formación (L2). Cada propuesta es un `sub` con `mode: "rest"`, `minutes_today_s` y `avg_min_s`.
- **Ganando**: aviso (`warning`) «Partido decidido (+N): descansa a X (m min hoy) y da minutos a Y (sin minutos hoy)». **Perdiendo**: información (`info`) con otro texto («si el cuerpo técnico da el partido por perdido, X puede descansar y entrar Y»), porque algunos entrenadores prefieren mantener a las mejores.
- **Categoría `descanso`** (etiqueta «Descanso», icono `Coffee`, color `--cat-descanso`): nueva a propósito, porque `PHASE_SHIFT` rebaja `rotacion` en `decided` y el aviso de ganar quedaría en información.

## Modos de alertas: agresivo, medio, conservador (#130)
- El staff no tiene criterio para ajustar umbrales sueltos: **elige cuántas alertas quiere** y los valores los fijamos nosotros.
  - `src/live_core/modes.py` (`MODES`, `mode_overrides`): **agresivo** (más avisos y antes), **medio** (la configuración de serie, `{}`) y **conservador** (solo lo claro).
  - Cada modo es un conjunto de valores de `RuleConfig` (fatiga, parciales, rachas sin anotar, palanca de Four Factors, `wp_flip_drop`, quinteto y +/-, pérdidas seguidas, zonas, finales de cuarto, jugadora caliente, rebotes y pérdidas del rival, tiros fallados), los mismos ajustes a cada lado del de serie (un test lo exige). #426 recentró los modos tras subir el de serie:
  - fatiga 65/75 · **80/80** · 85/90 y pérdidas 4 · **5** · 6 (sin remedir; los modos no se han calibrado con el evaluador).
  - `AdviceEngine.from_package(paquete, modo)` los aplica **por debajo del `rule_config` del paquete** (lo que dice el paquete gana).
  - En la app: *Acerca de → Modo de alertas* (`ui/useAlertMode`, recordado en `localStorage` `basketlab-live-alert-mode`; Medio por defecto), con una descripción llana de cada uno;
  - el motor oye el modo antes del primer paquete (`EngineApi.setMode` → `set_mode_json`, también con la sesión en marcha: reconstruye el motor de alertas, que olvida lo ya dicho, y la lista de la app no repite claves) y queda en el registro de sesión y en el JSON del feedback (`alert_mode`).
  - **Valores provisionales**: fijados a mano alrededor de los de serie y comprobados sobre el partido grabado (Zamora–León: 113 alertas en agresivo, 102 en medio, 81 en conservador; las críticas se mantienen).
  - Calibrar con el evaluador de reglas (#238) y los partidos reales; sin prisa, con el feedback del staff por modo.

## Alineación indebida: jugadoras de formación en pista, formation_lineup (#272)
La competición exige al menos **2 jugadoras de formación en pista en todo momento**; si no, la alineación es indebida. Quién lo es sale de la plantilla de FEB del paquete (`tables.roster`, #271; `RuleContext.roster`).
- **Regla** `formation_lineup` (`live_core/rules_lineup.py`, en `RULE_IDS`): alerta **crítica**, categoría `alineacion` (etiqueta «Alineación», icono `Users`, color `--cat-alineacion`; la fase del partido no la cambia).
  - Solo con **5 en pista** (una sustitución son dos líneas del feed: con menos de 5 el cambio no ha terminado) y **solo con la jugada en marcha** (#481: espera, como las demás reglas de quién está en pista, a la primera acción de juego tras una parada con cambios —`lineup_settle.LINEUP_RULES`—, para no avisar en mitad de un bloque de sustituciones: un formación que entra por un formación llega después del no formación que entra por otro) y tras **`formation_confirm_polls` (2) evaluaciones seguidas** con la misma alineación.
  - Clave `formation:<ids en pista>`: una alineación indebida distinta es una alerta nueva y la misma, si el staff no la corrige, se repite a los 180 s como `…#2`.
- **El mínimo depende de la fase de la competición (#481, confirmado con las bases)**: Copa de España aplica el criterio de **2ª FEB** (≥ 2 de formación en pista) en la **fase de grupos** y el de **1ª FEB** (sin límite) en las **eliminatorias**; Primera FEB no tiene límite.
  - Se configura en el catálogo de competiciones `config/competitions.json` (#724): `rule_config` de la competición y `group_rules` (`{"group": "FASE DE GRUPOS", "rule_config": {…}}`: las reglas del grupo cuya etiqueta contiene ese texto se suman a las de la competición); en la Copa, `formation_min_on_court: 0` por defecto y 2 en «FASE DE GRUPOS», así cada ronda nueva (1/8, 1/4…) es sin límite sin tocar nada.
- **Configuración**: `RuleConfig.formation_min_on_court` (2; **0 = la competición no tiene esa regla**, la regla y el aviso de la app se apagan) y `formation_confirm_polls`; viajan en `rule_config` del paquete y se apaga con `rules_off: ["formation_lineup"]`. Sin la plantilla de nuestro equipo (`roster` ausente o de otro equipo) la regla está **apagada**, y la app lo dice.
- **Confirmación genérica** (`Advice.confirm`): cualquier alerta puede pedir N evaluaciones consecutivas antes de salir; si en una evaluación no aparece, la cuenta vuelve a empezar. El campo viaja ahora en cada alerta serializada (la app lo ignora; los vectores se regeneraron por esto).
- **La duda se resuelve en sentidos opuestos**: la alerta salta solo si la alineación es **seguro** indebida (una jugadora que la plantilla no resuelve cuenta como de formación); el recomendador **nunca propone un cambio que pueda romper el mínimo** (una jugadora sin dato no cuenta).
- **Tipos de propuesta** (`live_core/proposals.py`, #240): además de `sub` (relevo, del recomendador), una regla puede proponer `timeout` (`timeout_proposal(left)`: «Tiempo muerto · quedan N»; si la regla no dice cuántos, `AdviceEngine._with_timeout_count` rellena `left` con `timeouts_left` del equipo propio) y `tactic` (`tactic_proposal(mensaje, player_id?, player_name?)`: instrucción táctica, con jugadora objetivo opcional).
  - `_with_proposal` **añade** los relevos a lo que la regla ya trae, no lo sustituye.
  - En la app (`Proposal` en `engine/types.ts`, `formatProposal` en `AlertCard.tsx`) cada tipo tiene su icono; un tipo desconocido muestra su mensaje.
  - Ninguna regla los emite todavía: los usan #241, #245 y las demás reglas de la épica #260.
- **Recomendador**: `suggest_swaps` y `suggest_for_lever` descartan los cambios que dejarían menos del mínimo (con una alineación que ya es indebida solo permiten que mejore o se quede igual) y cada propuesta lleva `formation_after`, `formation_ok` y, si quedan justo las mínimas, «Quedan N de formación en pista (mínimo M)».
  - Los avisos de **faltas y fatiga** de una jugadora de formación con la alineación en el mínimo añaden «Ojo: X es de formación y sin ella solo quedarían N…: el cambio debe ser por otra de formación» (`departure_note`);
  - **si el roster no resuelve a alguna de las cinco en pista** (sin marca o fuera de la plantilla de FEB), no afirma «solo quedarían N» (#1056, partido 2524505: lo decía de un equipo con solo 2 jugadoras de no formación): dice cuántas **constan** y de cuántas no consta el dato, «comprobar su formación antes de cambiar».
- **Análisis y app**: `analysis.formation = {min, known, on_court, unknown, players}` (tipo `FormationStatus`).
  - `ui/FormationStatus` ya **no muestra una tarjeta fija** (#322): solo una nota bajo el marcador cuando **un equipo no se vigila** por no estar su plantilla en el paquete («Sin plantilla de FEB: no se vigila la alineación de formación de X ni de Y»); la alineación indebida es siempre una **alerta crítica**.
  - La regla vigila **a los dos equipos** (para saber si el rival incurre en alineación indebida y para usar la app fuera del contexto de un club):
  - la alerta crítica dice «Alineación indebida **de <nombre del equipo>**: solo N de formación en pista (mínimo M)» y añade «Corregirlo con el próximo cambio» si es el nuestro o «Valorar avisar a la mesa» si es el rival (el nombre sale del snapshot; sin él, «tu equipo» / «el rival») (id `rival_formation_lineup`, clave `rival_formation:<ids>`, se muestra aunque el partido esté decidido);
  - el rival solo se vigila si el paquete trae su plantilla (`tables.roster` ya lleva los dos equipos) y la duda se resuelve igual (una jugadora sin dato cuenta como de formación);
  - `analysis.formation.rival = {known, on_court, unknown, players}`.
- **Qué es «de formación» y por qué no se deduce (decisión del 23/11/2026, #1055-#1056)**: la norma exige tres condiciones que hay que poder garantizar —nacionalidad de la UE o de un país con acuerdo que incluya cláusula de no discriminación laboral; haber estado inscrita en un club afiliado a la FEB al menos 3 temporadas (consecutivas o no); y haber permanecido al menos 6 meses en cada una—.
  - La ficha de FEB solo trae el resultado (SÍ/NO), y solo de la plantilla actual: una jugadora que juega sin estar en ella (del filial o la cantera con ficha del primer equipo; caso real 2524505, B.F. León: 2 de las 11 que jugaron) queda **sin dato** y **no se deduce** ni por edad ni por nacionalidad.
  - El aviso de cambio lo dice (cuántas constan y de cuántas no consta el dato) y la **alerta de alineación indebida se deja como está**, a propósito: solo salta cuando es seguro (`confirmadas + sin dato < mínimo`), dando el beneficio de la duda a las jugadoras sin dato; hacerla saltar también con la duda se descartó el 23/11/2026.
- **Límites**: es una **red de seguridad, no prevención**: el feed llega ~40 s tarde y la confirmación añade otros ~20 s; la prevención son el recomendador y el aviso de salida. La plantilla es la de FEB **en el momento de construir el paquete**. Si la norma cuenta las jugadoras del acta y no las de toda la plantilla, hay que confirmarlo con el staff (hoy cuenta las que están en pista). Sin soporte de FBCYL. El evaluador (#238) todavía no pide la plantilla, así que la regla queda apagada en sus paquetes.
- **Comprobado con el Zamora–León**: con las marcas reales de la plantilla de León (solo Boquete y Castro no son de formación) no hay ninguna alerta con el mínimo real; con un mínimo de 4 salta solo cuando las dos coinciden en pista.

## Probabilidad de victoria (épica #261): win_prob.py, prior, palancas, calibración

### Modelo (#254): win_prob.py, analysis.win_prob
- **Modelo (#254)** (`src/live_core/win_prob.py`, `analysis.win_prob` = `{p, projected_margin, sd, poss_remaining, mu_per_100, reliable}`): el margen final ~ Normal(margen actual + μ·posesiones que quedan/100, σ²·fracción de partido que queda); P(victoria) = Φ(media/sd).
  - **μ** (rating neto esperado por 100 posesiones en lo que queda) mezcla el **prior previo** (`baselines.net_rtg_prior` + ventaja de campo si `snapshot.home_id` es uno de los dos) con el `expected_net_rtg` de los Four Factors, este último con peso `posesiones jugadas/(posesiones + wp_n0)`.
  - Sin Four Factors responde solo con el prior y el ritmo esperado, con `reliable=false`.
  - Las posesiones que quedan salen de la proyección de los Four Factors o, si no hay, del `pace_per_40` del paquete (70 por defecto).
  - **Previa (#1298)**: antes del primer documento (FBCYL solo lo tiene con el primer movimiento; FEB, unos minutos antes del saque) la tarjeta enseña la probabilidad del prior: `LiveSession.meta["preview_win_prob"]` (calculada al arrancar la sesión sobre un partido vacío, con el local primero según `competition_meta.match.home`, con un motor y unas reglas aparte, sin tocar los de la sesión; `null` si no sale). La app la muestra mientras `out` es nulo («Antes del partido: solo el valor previo…») y la sustituye por la del motor con el primer documento.
  - **Lo que queda** (`clock.seconds_to_play`, el mismo para la probabilidad, la proyección de los Four Factors y la del ritmo; #1122, #1444): el resto de los 40 minutos o, en una prórroga, el resto de **ese** periodo; con el reloj a cero, una prórroga entera si hay empate y nada si alguien ha ganado (100 % o 0 %). Por eso en una prórroga empatada siguen contando el prior y la pista, y las palancas siguen saliendo: en 199 prórrogas del archivo el local ganó el 37 % de las que se esperaba que perdiera por más de 5 puntos y el 59 % de las que se esperaba que ganara de 5 a 10.
  - Antes de que llegue, la prórroga no se cuenta: los últimos segundos de un partido empatado son casi el 50 %.

### Prior en el paquete (#567) y arrastre de la temporada anterior (#825, #862)
- **Prior en el paquete** (#567, estudio del 26/10/2026):
  - `baselines.net_rtg_prior` = diferencia de los **ratings bayesianos (Kalman)** de los dos equipos (`src/live_prep/team_rating.py`: cada resultado de liga mueve a los dos equipos según lo inseguro que se estuviera de cada uno, descontando la fuerza de sus rivales y la ventaja de campo aprendida; la varianza crece un poco tras cada partido) en puntos por partido, pasada a 100 posesiones con el ritmo del emparejamiento (`pace_per_40`).
  - **Ritmo del paquete** (`pace_per_40`, `pace_own_per_40`, `pace_rival_per_40`; #1174): la media de `pbp.game_possessions.game_pace` de cada partido (posesiones de `DERIVED` por 40 minutos jugados, prórroga incluida), la misma definición que la web lee de las filas y que el informe de scouting; antes era la estimación de la caja entre el tiempo transcurrido.
  - `SeasonAccumulator` puntúa a **todos** los equipos aunque solo siga a los de la jornada (el rating depende de a quién ganaron) y no usa los partidos de otras competiciones (#456).
  - Mejoró el log loss de 0,4105 a 0,4070 en 2.886 partidos frente a la media del rating neto de la temporada que se usaba antes; 0 sin partidos.
  - Esquema **aditivo**: un paquete sin la clave se comporta como prior 0.
  - **Arrastre de la temporada anterior (#825)**:
    - `season_carry.carry_ratings` calcula, con la cabecera (marcador final) de las ligas regulares de la misma competición un año antes, el rating final de cada equipo **por `teamCode`** (los ids cambian cada temporada), y `SeasonAccumulator(carry=…)` arranca con él a los equipos enlazados (varianza `CARRY_VARIANCE` = 50, k = 1;
    - medido en 4 transiciones, 1.106 partidos: log loss 0,5486 → 0,5366;
    - en los 3 primeros partidos del equipo 61,7 % → 72,2 % de acierto).
    - **Siembra de los que cambian de categoría (#1168, #1169; criterio del 02/12/2026, `season_seed`)**: los ascendidos, descendidos y recién llegados (sin enlace en su competición) arrancan con la **media de su tipo** (familia, categoría y tipo) en las temporadas anteriores, con al menos 3 casos y la varianza de un equipo nunca visto (`P0`); `season_carry.carry_for` da `Carry.seeds` (`history_for` lee las ligas de la escalera del catálogo, `level` y `gender`, de antes de la temporada) y `SeasonAccumulator(seeds=)` los siembra por `teamCode` al primer partido (`CompetitionSeeds.offset_seed`). Sin recentrar, sin encoger y sin pendiente sobre el rating anterior: [medido](evaluaciones/2026-12-02_siembra-de-ratings.md). Un equipo que aún no ha jugado no se enlaza por club si no estaba en su competición el año anterior: empieza en 0 hasta su primer partido.
    - Los equipos sin tipo con media (menos de 3 casos) y FBCYL (sin `teamCode`) siguen empezando en 0. **Antes del primer partido (#862)**: el `teamCode` solo viene en los partidos (ni el calendario ni la página de equipo lo traen; el BoxScore da 404 hasta que el partido existe en el feed) y el id de equipo cambia cada temporada (0 de 18 iguales en Primera FEB 2026-27). Lo estable es el **club**:
    - la página `/equipo/<id>` muestra en `div.box-club` el nombre del club (`club_fetcher.py`), distinto del título con patrocinador, y coincidió en 13 de 13 equipos que conservaron `teamCode` entre 2025-26 y 2026-27. Los equipos del calendario que aún no han jugado se enlazan con el club de un equipo de la temporada anterior (`season_carry.ClubLinker` + `SeasonAccumulator.link_clubs`, solo en los paquetes de jornada):
    - un `teamCode` se siembra **una sola vez** (un segundo equipo del club en otro grupo no hereda el rating) y `carry_for` centra cada grupo en su escala y promedia el código que está en varios (#1130).
    - las páginas del año anterior se leen **una vez y solo si algún equipo no ha jugado** (en plena temporada, nadie paga esas peticiones).
    - Un club compartido por dos equipos del año anterior es ambiguo y no enlaza; sin página legible, el equipo empieza en 0 hasta su primer partido, cuando lo enlaza el `teamCode` de la cabecera.
    - El paquete de un solo par (`build_package_from_db`) solo usa el `teamCode`.
    - FBCYL no lo usa; el port de la web siembra desde la sección `seeds` de `web-data` (#1168).

### Port en el navegador (#846, épica #841)
- **Port en el navegador (#846, épica #841)**: la previa del partido y la simulación de la liga de la web usan los mismos modelos, portados a TypeScript en `frontend/src/forecast/` (`teamRatings.ts` = `TeamRatings`, `winProb.ts` = la probabilidad al inicio del partido con `WP_BY_GENDER`, `factors.ts` = los cuatro factores y `shrunk_team_level`, `normal.ts` = la `erf` de fdlibm).
  - **Cambiar `team_rating.py`, `WP_BY_GENDER`, `four_factors.py` o `shrunk_team_level` obliga a regenerar `tests/local_vectors/forecast.json` (`python tests/local_vectors/generate.py`)**: `test_forecast_vectors.py` falla si el fichero no es la referencia actual y los tests de vitest de `forecast/` fallan hasta que el port lo siga.

### Parámetros calibrados por familia de competiciones (#567)
- **Parámetros** (`RuleConfig`): `wp_sigma` (puntos de dispersión del margen de un partido), `wp_n0` (posesiones de peso del prior), `wp_home_adv` (puntos por 100 posesiones de la pista local).
  - **Calibrados por familia de competiciones** (#567, `WP_BY_GENDER`, estudio del 26/10/2026 con 2.886 partidos): un paquete que dice su género (`rule_config.gender`, del catálogo del publicador) toma los de su familia salvo que el paquete fije alguno; las masculinas tienen más dispersión y más ventaja de campo, y en las dos el prior pesa más que los cuatro factores del partido (`wp_n0` alto).
  - Sin género, los valores por defecto (12, 120, 4) de antes.

### Palancas (#256), sin ganancia prometida (#585), ataque o defensa (#586)
- **Palancas (#256)** (`WinProbabilityModel.levers`, `analysis.win_levers` = lista ordenada por ganancia de `{id, gain, gain_pts[, direction][, proposal]}`):
  - por cada factor de los Four Factors, la **ganancia de probabilidad** si en lo que queda el diferencial vuelve de lo que el modelo espera ahora (`shrunk`) al **nivel habitual** del equipo (`baselines.four_factors_prior`), valorado con `points_per_unit` y las posesiones que quedan; solo si el partido es fiable.
  - **Ritmo** (`id: "pace"`): quien va perdiendo gana con más posesiones y más varianza (`direction: "up"`), quien va ganando con menos (`"down"`), probando un cambio de `wp_pace_change` (10 %).
  - Se descartan las ganancias menores de `wp_lever_min_gain` (1 pt de probabilidad, ruido).
  - Cada palanca de factor lleva el `proposal` de `Recommender.suggest_for_lever`, y la alerta `four_factors_lever` añade `evidence.win_gain` (la app compone «Entra X por Y: +6 % de probabilidad»).
  - **Sin ganancia prometida (#585, 0.4.1)**: el estudio de #567 no encontró que lo que un factor muestra en el partido prediga los 5 minutos siguientes, así que ni las alertas (`win_flip`, `pace_control`, `four_factors_lever`: se quitó `evidence.win_gain`) ni la tarjeta («Dónde se pierden puntos») dicen «+N % de victoria»: la palanca es el **diagnóstico** de lo ocurrido y su orden por ganancia;
  - `gain` sigue en `analysis.win_levers` solo para ordenar.
  - La guarda de lenguaje (`test_live_core_staff_language`) prohíbe «% de victoria» y «si vuelve a su nivel habitual».
  - **Ataque o defensa (#586, 0.4.1)**: el paquete trae `baselines.team_levels` (`SeasonAccumulator._team_levels`: cómo ataca y defiende cada equipo y la liga en los cuatro factores, encogido a la liga con `juegos/(juegos+PRIOR_SHRINK_GAMES)`; ausente sin partidos de liga, esquema aditivo).
  - `four_factors.lever_sides` compara cada factor del partido con lo esperable del **emparejamiento** (lo que hacemos habitualmente más lo que el rival suele conceder, y viceversa) y reparte el coste en `ataque` y `defensa`; `side_of` dice `attack`/`defence`/`both` (si ninguno pesa más de `SIDE_SHARE` = 70 %) o `None` sin niveles.
  - La alerta `four_factors_lever` añade « Es sobre todo la defensa: el rival acierta el 62 % y lo habitual contra nosotros es el 51 %.» (o el ataque / «Pesa en el ataque y en la defensa.») y `evidence.side`; `analysis.win_levers[*].side` lo lleva a la tarjeta («Acierto de tiro (defensa)»).
  - Es un diagnóstico de lo visto, no una previsión; sin `team_levels` no hay `side` ni frase.
  - **La defensa pide defensa (feedback de la 0.5.2)**: con el lado `defence`: la acción es la de la defensa (`rules_four_factors.lever_words`: tiro → «Defender mejor el tiro: puntear y cerrar el aro.», balón → «Presionar para forzar pérdidas del rival.», rebote ofensivo → «Cerrar el rebote defensivo…», tiros libres → «Defender sin faltas…»; con `both`, las dos acciones),
  - `win_flip` dice «Palanca principal: presión.» y lleva `evidence.lever_side`, y las sustituciones (`recommender.lever_for`: alerta `four_factors_lever`, `win_flip`, filas de la tarjeta y el relevo de una cansada o cargada de faltas) buscan el perfil del defensor: `def_efg` (media de los z de tapones y robos por 40),
  - `def_tov` (robos) y `def_reb` (rebote defensivo);
  - los tiros libres del rival no tienen métrica individual (quién hace menos faltas defendiendo) y no proponen cambio.
  - Con `attack`, `both` o sin diagnóstico, lo de siempre.

### Calibración y criterio para mostrarla en la app (#255)
- **Calibración (#255)** (`live_prep/wp_eval.py`, `wp_metrics.py`, `wp_cli.py`):
  - `python -m src.live_prep.wp_cli --collection <colección> [--min-prior-games 3] [--out informe.md]` reproduce cada partido desde los dos lados con el paquete que cada equipo habría tenido (solo partidos anteriores),
  - guarda el snapshot en cortes de 5 min y recalcula la probabilidad sin repetir la reproducción para tres variantes (**completo**, **solo valor previo**, **solo marcador y tiempo**) y una rejilla de `wp_sigma`, `wp_n0`, `wp_home_adv` y `ff_beta`.
  - Mide Brier, log loss, curva de fiabilidad por deciles y MAE del margen.
  - **Criterio para mostrarla en la app** (acordado el 14/10/2026; `wp_eval.app_criterion`): mejor que «solo marcador y tiempo», no peor que «solo valor previo» en más de 0,005 de log loss y desvío ≤ 5 pts en los deciles con ≥ 400 cortes.
  - Informe definitivo: [2026-10-14_probabilidad-de-victoria.md](evaluaciones/2026-10-14_probabilidad-de-victoria.md).
  - Con **LF Endesa, LF2 y LF Challenge** (1.529 partidos de 2024/25 y 2025/26, bajados con #301) **cumple el criterio**: en los deciles de 10 % a 90 % el desvío es de ±2 puntos porcentuales y todos los intervalos de confianza (remuestreo por partido) caben en ±5; log loss 0,391 frente a 0,389 del valor previo y 0,435 de marcador y tiempo.
  - **En LF Challenge sola** (454 partidos) el decil 30-40 % se desvía +7,4 pp (IC 95 % [+1,7, +12,8]): no puede afirmarse que supere los 5 pp. Los Four Factors del partido no añaden nada al valor previo.
  - La tarjeta de la app (#257) se mantiene **experimental**; sin cambios en el motor ni en los parámetros.
  - Reevaluaciones con partidos de 2026/27 (20/10 y 22/10/2026): [historia](evaluaciones/2026-11-27_historia-live.md#calibración-de-la-probabilidad-de-victoria-255); con 235 partidos de 2026/27 **cumple el criterio** y la tarjeta sigue experimental hasta ≈ 250 partidos con valor previo real.
  - (*pp* = puntos porcentuales de probabilidad; el MAE del margen, ~7,3, es en puntos de marcador.) `--games-dir` se puede repetir (una carpeta por temporada, cada una con su prior) y `--validate-dir` puntúa los parámetros ajustados en una temporada (o competición) aparte y le aplica el mismo criterio;
  - `--bootstrap N` añade el desvío por decil con su intervalo del 95 % (N remuestreos de partidos enteros: los cortes y los dos lados de un partido comparten resultado) y `--no-grid` salta la rejilla (más rápido; incompatible con `--validate-dir`).
  - Se omiten los partidos en que el motor lee 0-0 (el play-by-play de 2023/24 escribe los puntos como `(13 Pts)`).

## Interfaz de la app live (épica #222): transporte, pestañas, boxscore, tema, marca
- **Barra de transporte de la demo (#231)** (`ui/DemoControls.tsx`): el partido en su propia fila con los escudos de los dos equipos (local primero) y un `select`;
  - ▶/⏸ y ↻ como botones de icono con nombre accesible («Reproducir», «Pausa», «Reiniciar»);
  - la **velocidad** como control segmentado (`radiogroup` «Velocidad»: 1× 10× 30× 60× 300×) y una **línea de tiempo** con deslizador (`Línea de tiempo`, mm:ss / total) para saltar a un momento del partido, con el estado de la fuente debajo.
  - **Buscar hacia delante** salta directamente (`replay` / `playRecording` a ese segundo); **hacia atrás reconstruye el motor desde el inicio** y salta a ese segundo, así que **las alertas intermedias no se reproducen** (solo salen las que correspondan a ese instante). Buscar pausa la reproducción.
  - A 390 px no hay scroll horizontal y los controles miden 44 px (lo comprueba el e2e).
- **Acta básica (#1440)**: con `analysis.scoresheet = "basic"`, una nota en la pestaña Partido (`ui/ScoresheetNotice`) dice lo que ese acta no apunta, el boxscore quita las columnas que serían ceros y las que se calculan con ellas (`model.columnsOf`), y el PDF del informe solo lleva los dos factores que se conocen.
- **Pestaña Boxscore (#593, 0.4.2)** (`ui/boxscore/BoxscoreTab.tsx`, `model.ts`; datos de `analysis.boxscore` y del snapshot, ver *Boxscore* arriba):
  - el boxscore de **un equipo cada vez** —control segmentado local/visitante, el local primero— en **Normal** (plantilla del PDF de FEB: Min, Pts, T2, T3, TC, TL, RO/RD/RT, As, Rec, Tap, Per, FC, FR, +/-, Val, y las filas *Equipo* —rebotes y pérdidas que no son de ningún jugador— y *Totales*) o **Avanzada** (las 15 columnas de la web + Min y Val), recalculada con cada actualización.
  - La tabla se desplaza en horizontal dentro de su caja y **el nombre del jugador queda fijo** (`position: sticky`, fondo opaco);
  - el nombre lleva el **dorsal como `#<dorsal>`** cuando se conoce (#597: `#7 A. PRIMERA`; sin dorsal, solo el nombre; en las demos de FEB, las jugadoras que no están en la plantilla actual del paquete salen sin él), el que está en pista lleva un punto con texto accesible, y los que están en pista van primero (orden alfabético dentro de cada grupo, para que las filas no salten con los minutos).
  - **Color**: cada casilla con promedio comparable (`dev`) se tiñe de verde (por encima de su media esperada por los minutos jugados) a rojo (por debajo) pasando por el color de la tabla (blanco en claro, oscuro en oscuro: `color-mix` entre `--card` y `--ok`/`--dev-bad`, hasta el 34 %), con `title`, texto oculto y ▲/▼ cuando está lejos (≥ 0,75), más una leyenda al pie; las columnas sin promedio no se tiñen.
  - **Última acción** (`snapshot.last_stat`): se resaltan la fila (borde de acento) y las casillas de las columnas que cambiaron con el mismo efecto que el marcador (`bump`, respeta `prefers-reduced-motion`); lo que ya estaba al abrir la pestaña no parpadea y un punto en el selector avisa de una novedad en el otro equipo. Sin partido, un aviso.
  - **Descartado (#480, 27/10/2026)**: colorear también contra el equipo rival y llevar la tabla al PDF posterior; el color contra el rival no se interpreta con claridad y no hay forma fácil de ajustarlo a la realidad.
  - `TabBar` pasa a cuatro pestañas; `.bx-scroll` es `position: relative` para que los textos ocultos no ensanchen la página (lo comprueba el e2e).
- **Pestañas (#224)** (`ui/TabBar.tsx`, `ui/useTab.ts`, `ui/PackagesTab.tsx`): barra inferior fija con **Partido** (marcador, ritmo, formación, controles o conexión en directo, alertas y feedback), **Boxscore** (#593, abajo), **Paquetes** (próximos partidos descargables, importar un fichero y el paquete cargado con su resumen) y **Acerca de**.
  - La app siempre abre en **Partidos** (no recuerda la pestaña).
  - El partido **sigue su curso y conserva sus alertas** mientras se mira otra pestaña (el estado vive en `App`).
  - **Sin paquete cargado**, la pestaña Partido avisa de que es una demostración y enlaza a Paquetes («Ir a Paquetes»).
  - La barra y sus 56 px de alto respetan el área segura inferior del móvil.
  - El aviso de versión nueva queda sobre las pestañas.

## Versión y actualización de la app (#226, #830, #1043, #1283)
- **Distribución (#1283, 04/12/2026)**: la app se distribuye **solo por Google Play** (el `.aab` se sube a mano a *Pruebas internas*); no hay APK, ni enlace fijo, ni `latest.json`, ni comprobador propio ni botón «Actualizar» por enlace. La actualización la hace Play.
- **Versión instalada** (`apps/live-android/src/about/appInfo.ts`, `about/useInstalledVersion.ts`): en el dispositivo sale de la app instalada (`versionName` y `versionCode` con `@capacitor/app`); el workflow compila además los mismos números en la web (`VITE_APP_VERSION`, `VITE_APP_BUILD`, `VITE_BUILT_AT`) para el navegador y como reserva si el plugin falla. Sin dato es «dev» y sin número de build. En CI el `versionCode` es el número de ejecución del workflow y solo crece.
- **Qué build se actualiza**: la compilación para Play (`VITE_DISTRIBUTION=play`; `appInfo` la expone como `AppVersion.distribution`) es la única que habla con Play; un build de depuración o un navegador (distribución ausente) **no hace ninguna petición ni enseña aviso ni botón** (`App.noApk.test.tsx`).
- **Aviso de versión nueva con la API de actualizaciones de Play (#1043)**: `about/playUpdate.ts` (lógica pura y texto de cada estado), `about/usePlayUpdate.ts` (el hook) y el plugin `@capawesome/capacitor-app-update`, **que solo entra en el build de Play** (`loadPlugin` compila fuera su `import()` si `VITE_DISTRIBUTION` no es `play`).
  - Se pregunta a Play **al abrir y al volver a primer plano (como mucho una vez cada 10 min)** y con *Buscar actualización*.
  - Estados: disponible (aviso superior y *Acerca de*, botón «Descargar»: actualización **flexible**, el sistema pide confirmar y baja en segundo plano con el porcentaje), descargada («Reiniciar e instalar», `completeFlexibleUpdate`), cancelada (vuelve a disponible), fallida («Reintentar») y no permitida (Play no deja actualizar sin salir de la app).
  - Un Play que no responde solo se dice en *Acerca de* (nunca el aviso superior); al día no dice nada arriba. **Tiempo límite de 15 s** (`PLAY_TIMEOUT_MS`, #1382): la llamada al plugin puede quedarse colgada sin responder ni fallar, y pasado ese tiempo cuenta como «No se pudo consultar Google Play» y el botón vuelve a «Buscar actualización».
  - Para diagnosticar una release que Play no ofrece (#1382): *Acerca de* dice la build que ofrece Play («Build en Google Play: N», junto a la instalada en la cabecera) y *Copiar diagnóstico* lleva la línea `Google Play: …` con lo que respondió (`playDiagnostic`). Si Play tarda en ofrecer una versión recién subida, el aviso aparece cuando Play la ofrezca (no se compara con ningún otro canal).
  - **Nunca durante un partido**: con el directo conectado el aviso superior se oculta y los botones de *Acerca de* quedan desactivados («Disponible cuando acabe el partido»: ni el diálogo del sistema ni el reinicio interrumpen).
  - No se puede probar sin Play (ver OPERATIONS).
  - **Firmas distintas (11/11/2026)**: Google gestiona la clave de firma de la app de Play y el keystore del repositorio es solo la clave de subida, así que un APK antiguo **no se instala encima** de la app de Play (desinstalar antes; ver OPERATIONS).
  - La maquetación de *Acerca de* se revisa con el build web (`e2e/layout.spec.ts`); el estado de Play es un párrafo `detail` como los de al lado.
- **Probabilidad de victoria, experimental (#257)** (`ui/WinProbCard.tsx`, `ui/useWinProbHistory.ts`, `ui/useExperimental.ts`):
  - en la pestaña Partido, bajo el ritmo, el % del equipo propio con la insignia «Experimental» y, **plegados bajo «Ver detalle»** (#405; igual que el detalle del ritmo: proyección y comparación con los habituales), el margen proyectado, la evolución en el partido (SVG; se reinicia con un partido nuevo o al volver atrás en la línea de tiempo) y las 3 mejores palancas de `analysis.win_levers` con su «+X %» y la primera propuesta del recomendador.
  - Sin partido fiable avisa de que se basa en el valor previo y el marcador.
  - Se muestra **aunque no cumple el criterio de calibración** (decisión del usuario del 14/10/2026: una aproximación es mejor que nada), con la nota «entre el 30 % y el 70 % puede desviarse unos ±7 puntos».
  - El staff la apaga en *Acerca de → Funciones experimentales* sin release (`localStorage` `basketlab-live-experimental:win_prob`).
  - La alerta de vuelco (#258) ya existe: regla `win_flip` (ver la tabla de reglas).
- **Movimiento y relieve (#312, primera pasada)**: la app se veía estática.
  - Ahora (todo corto, solo dice qué ha cambiado):
  - la **alerta nueva entra con un resalte** (`alert-new`, solo las que llegan con el último cambio de la lista: al abrir una pestaña o la app no se anima todo),
  - el **marcador parpadea al cambiar** (`.pts.bump`, no en el primer pintado),
  - el **panel de cada pestaña aparece suavemente** (`tab-fade`, con `key` por pestaña),
  - los **botones responden al toque** (`:active` a 0,96) y las tarjetas tienen una **sombra suave** y el marcador un borde de acento con un degradado leve.
  - Con `prefers-reduced-motion` no hay animaciones.
  - Es una primera pasada pensada para revisarla con capturas (la paleta no se toca); lo que falte (tipografía, jerarquía, color más allá de la severidad) se decide con el usuario en #312.
- **Modo claro / oscuro (#322)** (`ui/useTheme.ts`): los tokens ya tenían los dos temas (`design/tokens.css`: oscuro por defecto, claro por `prefers-color-scheme`, `data-theme` en `<html>` fuerza uno) pero no había forma de elegir.
  - Ahora hay un **botón sol/luna en la cabecera** (cambia al contrario de lo que se ve) y la elección **Sistema / Claro / Oscuro** en *Acerca de → Apariencia*; comparten un mismo estado (`useSyncExternalStore`), se recuerda en el dispositivo (`basketlab-live-theme`; con el almacenamiento bloqueado dura la sesión), se aplica antes del primer pintado (`applyStoredTheme` en `main.tsx`, sin parpadeo) y ajusta el `theme-color`.
  - «Sistema» no pone el atributo y sigue al dispositivo, también si cambia con la app abierta.
- **Marca de la app (#311)**: el logo es el balón con el **pulso del directo** (costuras de baloncesto reales: una vertical y dos curvas laterales, en negro (#111111), #322; `design/brand/live-mark.svg`, `live-icon.svg`, `live-foreground.svg`; naranja y azul marino de los tokens).
  - Se ve en el **icono del lanzador** (icono, redondo y primer plano adaptable a los cinco densities;
  - el fondo adaptable es `#1A2744`), en el **splash nativo** de Android (el balón centrado sobre el azul marino, en las 11 variantes de densidad y orientación), en la **cabecera** de todas las pestañas (`ui/BrandHeader`: logo y «BasketLab **Live**»), en *Acerca de* (`about-logo`) y en la pantalla de **«Cargando motor…»** (`ui/Splash`: logo que respira y barra de progreso indeterminada;
  - sin animaciones con `prefers-reduced-motion`).
  - Los PNG se generan con `node apps/live-android/scripts/make-icons.mjs` (`sharp`, desde las SVG; `apps/live-android/scripts/lib/brand.mjs` define tamaños y densidades) y **se guardan en el repositorio**: el build no depende del script, hay que ejecutarlo si cambia la marca.
- **Contra reinicios involuntarios (#309)**: la barra de transporte queda donde se desplaza el pulgar, así que lo irreversible **pregunta antes** (`DemoControls`, bloque «Confirmar» en línea):
  - **Reiniciar** con el partido empezado («Se perderán las alertas que hay en pantalla»; el feedback del staff no se borra, ver #314), y un salto en la **línea de tiempo** hacia atrás (reconstruye el motor y borra las alertas) o de más de 120 s hacia delante (se saltan las alertas del tramo).
  - La línea de tiempo **solo salta al soltar** (pointer/tecla/foco, no mientras se arrastra) y lleva `touch-action: pan-y` para que un deslizamiento vertical desplace la página en vez de mover el control.
  - Los saltos pequeños hacia delante siguen siendo directos.
- **Registro de la sesión (#309)** (`ui/sessionLog.ts`, `useSessionLog.ts`): hasta 30 eventos en `localStorage` (`basketlab-live-session-log`) con su hora — arranque de la app, reinicio, salto, cambio de partido de la demostración, paquete cargado o quitado — y un latido cada 5 s (`basketlab-live-beat`): un arranque a menos de 120 s del último latido se anota como **«reinicio no pedido»** (el sistema reinició la app).
  - Se ve en *Acerca de → Registro de la sesión* (los 8 últimos) y va en el diagnóstico copiado («Registro reciente»).
  - Sirve para distinguir un toque del usuario de un reinicio del sistema; reanudar el partido tras un reinicio queda a la espera de ese dato (#309).
- **Ayudas y errores (#225)** (`ui/HelpHint.tsx`): un icono «?» desplegable (cerrado por defecto, `aria-expanded`, `role="note"`) junto al paquete de preparación (qué contiene, para qué sirve, se actualiza 3 veces al día, cómo quitarlo) y el código del partido en directo. Los errores dicen la causa y qué hacer (sin acceso → pegar una invitación; formato antiguo → esperar la publicación; sin conexión → revisar la conexión; HTTP → actualizar la lista en unos minutos).
- **Acerca de** (`ui/AboutPanel`): nombre, versión y build, fecha de compilación, estado de la actualización y **«Copiar diagnóstico»** (versión, build, dispositivo, paquete y su esquema y estado de la conexión; nada secreto) para adjuntar a un issue. Es la pestaña **Acerca de** (#224).
  - **#226**: muestra también la **versión del motor** (`src/live_core/version.py`: 8 primeros hex del sha256 de los `.py` de `live_core`, con CRLF normalizado, así que es igual en la tablet, en el CI y en local; `LiveSession.meta` la expone como `engine_version`) y el esquema de paquete, sin enlaces al repositorio ni a las notas de la versión (#408). El diagnóstico añade «Motor».
  - Un **pie** discreto en la pestaña Partido (`VersionFooter`) enseña «BasketLab Live X · motor Y».
- **Publicación**: **automática cada viernes por la mañana** (`live-android-release.yml`, #279; ver [OPERATIONS.md](OPERATIONS.md)): sube la versión, genera las notas con los PR integrados y publica la release con el `.aab`, que se sube a mano a Play Console.

## Plantilla de FEB en el paquete: roster_fetcher, tables.roster (#271)
`src/live_prep/roster_fetcher.py` lee la página de plantilla del equipo propio y del rival (formato en [DATA_FORMATS.md](DATA_FORMATS.md)) y el paquete lleva `tables.roster = {idPlayer: {team_id, name, formacion, birth, nationality, position, dorsal, height}}`.
- **Parseo**: `parse_roster(html, team_id)`. Las columnas se localizan por su **clase o texto de cabecera**, no por posición (una columna nueva o en otro orden no rompe nada); el código de jugadora sale del enlace `c=`; una fila sin enlace se salta. `formacion` es `True` (`SI`/`SÍ`), `False` (`NO`) o **`None` si no se sabe** (columna ausente, `-`, texto raro): nunca se adivina un `NO`. `birth` en ISO (`2003-06-25`), `dorsal` y `height` enteros, lo que falta, `None`.
- **Petición**: `fetch_team_roster(team_id)` con `User-Agent` y 15 s de límite, **dos intentos por equipo y por paquete** (un fallo puntual de la web de FEB no debe dejar al rival fuera: el paquete se monta con las plantillas de los dos equipos salvo que FEB no las dé, #322); devuelve `None` si hay error de red, HTTP o no hay plantilla en la página. `fetch_rosters(ids)` junta los equipos que respondan y devuelve `None` si ninguno.
- **Dónde se pide**: `build_package_from_db(..., roster_source=fetch_rosters)` lo usa la publicación programada (`publisher.publish_all`, workflow `live-packages.yml`). Sin `roster_source` no se hace ninguna petición. Si FEB no responde o falla, **el paquete se construye igualmente sin `tables.roster`** (nunca falla por esto) y es idéntico byte a byte al de antes.
- **En el motor**: `AdviceEngine.from_package` → `RuleContext.roster` (vacío sin plantilla). Las reglas que lo usen (alineación indebida, #272) se apagan con aviso si no hay plantilla de su equipo.
- **Separado de `tables.players`** (líneas base de quien tiene minutos): un fichaje sin partidos previos también tiene su marca. Bonus: puesto, edad y nacionalidad cierran el límite «rol inferido sin posición» (aún sin usar).
- **Privacidad**: la plantilla incluye la fecha de nacimiento (de menores, en ocasiones); es pública en FEB y viaja cifrada dentro del paquete, como los nombres que ya llevaba. Si se prefiere, basta con guardar solo el año.
- **Pruebas**: HTML **sintético** con la misma estructura (no se guardan nombres reales de menores en el repositorio público), más una comprobación manual contra las páginas reales.

## Evaluador de reglas: rule_evaluation, eval_* (#238, #278, #301)
- **Partidos de temporadas anteriores en local (#301)**:
  - `PYTHONPATH=".;src" python -m src.live_prep.download_games --season 2025 --season 2024 --season 2023 --out data/historical_games/lf_challenge` baja de la web de FEB cada partido con play-by-play (el mismo documento que guarda el scraper en MongoDB) a `<out>/<temporada>/<código>.json.gz` (`--url` elige la competición, por defecto LF Challenge; `--groups regular` filtra fases; la temporada es el año en que empieza: 2025 = 2025/26).
  - Se puede repetir o interrumpir: no vuelve a bajar lo que ya está; sin play-by-play no se guarda.
  - Una temporada de 240 partidos son ~6 MB y ~4 min.
  - La carpeta `data/historical_games/` está en `.gitignore`; los evaluadores la leen con `--games-dir` (`rule_evaluation`, `wp_cli`) sin MongoDB.

`python -m src.live_prep.rule_evaluation` mide las reglas de alerta con los partidos de la competición; sustituye a los scripts provisionales de `docs/evaluaciones/scripts/` (borrados). Cómo ejecutarlo y leer el resultado: [LIVE_RULES_CANDIDATES.md](LIVE_RULES_CANDIDATES.md).
- **Partidos** (`eval_source`): de MongoDB (`games_from_mongo`: primero se piden solo ids y fechas ordenadas en el servidor, porque `HEADER.starttime` es texto, y luego cada partido con la proyección de la reproducción, de uno en uno; solo FEB) o de una carpeta (`games_from_dir`: `*.json` / `*.json.gz`), siempre **por fecha**. Los partidos que empiezan a la vez se evalúan antes de aprenderse ninguno (`same_start_groups`): un paquete solo usa partidos **anteriores**, sin fuga de datos. `merge_recordings` mete en su sitio de fecha las grabaciones cuyo partido aún no está en la fuente.
- **Paquetes** (`SeasonAccumulator` en `package_builder`): una pasada por la temporada y `to_package(equipo, rival)` da el paquete que ese equipo habría tenido antes de cada partido, **desde los dos lados**. `build_package` sigue siendo la envoltura de una pareja y da el mismo paquete byte a byte (lo comprueban los vectores). La fecha de creación es fija: dos ejecuciones dan lo mismo.
- **Reproducción «como en directo»** (`eval_feed`): cada línea del PBP es visible `--latency` (40 s) después de que FEB la registrara (`LogTimeUtc`, tomando el máximo corrido para que no retroceda) y la app sondea cada `--poll` (10 s); un sondeo sin novedades no se entrega.
  - Los partidos sin `LogTimeUtc` usan el reloj de juego, una aproximación más conservadora (el informe cuenta cuántos son de cada tipo).
  - Los documentos comparten los diccionarios de las líneas, sin copias profundas, porque `LiveEngine` nunca modifica su entrada (un test lo vigila): un partido cuesta menos de un segundo.
  - `Poll.shown_elapsed` es el segundo de juego que se veía al llegar el sondeo, lo ya registrado.
  - Una **grabación** (`recording_polls`) se reproduce tal cual la sirvió FEB, con sus 404.
- **Etiquetas** (`eval_labels`): para cada alerta, `E` es el segundo en que el motor la generó y `S` el segundo en que se mostró.
  - La acción esperada depende de la regla (`ACTION_FOR`): `foul_trouble` y `fatigue_high` → sale el jugador nombrado (una salida forzada por la 5.ª falta no cuenta); `rival_run`, `turnover_streak`, `own_drought` y `long_run` → tiempo muerto propio; `four_factors_lever` y `rest_starters` → entra uno de los propuestos; el resto solo se juzga por su efecto.
  - Una acción cuenta desde `E − 40 s` y es **anticipada** (hasta `S`: el entrenador ya lo había decidido), **seguida** (hasta 120 s después de `S`), **tarde** (hasta 300 s) o **no**.
  - Efecto: puntos netos y la medida que la regla quería mover (pérdidas, tiros libres, eFG%, puntos del rival) en los 5 min posteriores a `S` frente a los 5 min previos.
- **Métricas** (`eval_metrics`) por regla y configuración: alertas por equipo-partido y por 10 min, severidades, emitidas frente a **visibles** (claves distintas), duplicados (misma regla, sujeto y severidad en 10 min), seguimiento a 60/120/180 s, **cobertura** de los tiempos muertos propios, **racimos** (en `all`: alertas de reglas distintas de un equipo mostradas a ≤ 60 s de la primera del racimo, #1177) y, en las reglas que sacan a una jugadora (`fatigue_high`, `foul_trouble`), **quién entra** (`relief`: con la salida, entró una de las propuestas, ±10 s), y efecto por etiqueta (sin respuesta del staff: no se mide, #1178).
  - **Comportamiento de los entrenadores** (`eval_coach`): tiempos muertos y su contexto, relevos voluntarios (mediana, p75, p90), retirada tras la 2.ª-4.ª falta por cuarto, sequías de 4:00 y la **simulación del parcial rival** con otros umbrales.
- **Configuraciones**: la de serie («base») es siempre la línea base y cada `--config` se compara con ella sobre los mismos partidos (`rules_off` y cualquier umbral de `RuleConfig`; se rechazan ids de regla y ajustes desconocidos antes de reproducir nada). `--min-prior-games` (3) deja fuera los lados con poca historia, cuyas líneas base son ruido; `--team` evalúa un solo equipo (todos alimentan la temporada).
- **Plantilla de FEB (#278)**: sin ella la regla de alineación indebida (#272) no actúa en los paquetes del evaluador.
  - `--roster` pide a FEB la plantilla de cada equipo **una vez** (la *actual*: una aproximación válida para la temporada en curso; un equipo que falla se queda sin ella) y `--roster-file` lee un JSON con la tabla `{id de jugadora: {team_id, formacion, ...}}` (la de `tables.roster` de un paquete) sin red; juntos, FEB solo se pregunta por los equipos que el fichero no cubre.
  - Cada lado recibe solo las jugadoras de su partido.
  - El informe lleva la sección *Alineación indebida*: por configuración, el mínimo en pista, las alertas `formation_lineup` y los equipo-partidos que tuvieron alguna; con `--config` y `formation_min_on_court` se ve qué pasaría con otros mínimos (`evaluation.json` → `formation`). Sin plantilla el informe lo dice.
  - El workflow `rule-evaluation.yml` tiene las entradas `roster` y `roster_file`.
- **Límites**: sin desglose por fase del partido (llega con #239) ni por muestra previa (cada fila de `alerts.jsonl` lleva `prior`). Sin credenciales de Atlas no se puede ejecutar en local: workflow `rule-evaluation.yml`, a mano y con lectura de Atlas. Un único partido grabado todavía no permite validar reglas (criterios de LIVE_RULES_CANDIDATES.md).

## Informe de scouting del rival: scouting_report, PDF, API (#299, #638, #358, #495)
Informe en PDF, **solo en la web** (trabajo previo semanal, no en el partido), de **cualquier equipo** de una colección FEB: el equipo (y la colección) son parámetros, nada del código ni de los tests conoce un equipo. Se ejecuta en local; el trabajo pesado va como tarea en segundo plano.
- **Por alcance (#638)**: `scout_team_scopes(games, team_id, extra=…, levels=…)` devuelve el scouting de `liga`, de `copa` (los partidos del equipo en las copas de la temporada, `live_prep/scouting_scopes.py`) y de `todo` (ambos): cada partido se reproduce **una vez** desde el lado del equipo y se cuenta en su alcance y en `todo`;
  - lo que aprende la temporada (priors del motor, zonas y orígenes de la liga) sale **solo de la liga**, así que un partido de copa contra un equipo de otra división no mueve el contexto;
  - cada partido dice su `competition` y, si se conocen las categorías (`level` del catálogo), `level_gap`/`other_level`;
  - `todo` solo existe si hay dos alcances con partidos, y la copa no tiene contexto de liga ni informe por reglas propios. `scout_team` es su alcance `liga`.
  - **Recolector** (`live_prep/scouting_collect.py`, `scout_team(games, team_id)`):
  - reproduce «como en directo» cada partido del equipo desde SU lado, con el paquete que habría tenido antes de ese partido (`SeasonAccumulator`, solo partidos anteriores; los que empiezan a la vez no se ven), por el mismo motor de la app (`LiveEngine` + `AdviceEngine`, paso de 30 s: tres veces más barato que los 10 s de la app) y reúne:
  - resultados, Four Factors y ritmo, jugadoras (puntos, minutos, clutch), quintetos más usados con su net por 40', zonas propias y concedidas frente a la liga, puntos por cuarto y en los 3 primeros y 3 últimos minutos de cada cuarto, tiempos muertos y lo que pasa en los 2 minutos siguientes y las **alertas del motor sobre ese equipo** (cuántas por partido y hacia qué minuto;
  - las `rival_*`, que hablan de los rivales del equipo, y `period_summary` se descartan, `rival_run` se queda porque es un parcial en contra).
  - Un partido a la vez (memoria), solo tipos de Python; sin partidos del equipo → `ValueError`. 34 partidos de una temporada tardan ~11 s.
- **Origen de los puntos (#358)**: `scout_team` suma además, de los partidos fiables, los puntos del equipo tras pérdida rival, de 2.ª oportunidad, en la pintura y del banquillo, lo que anotan sus rivales y la media de la liga por partido (`origin`; lee el `DERIVED` guardado de cada partido —`GAME_PROJECTION` lo incluye—, o lo calcula si el documento es completo).
  - `build_scouting_report` lo convierte en las filas `origin` (propio, concede y liga con la diferencia en %), que salen en el PDF y en la vista previa; las claves del informe por reglas en modo rival incluyen ahora ese grupo y la comparativa propio-rival también.
  - Los ATO, la primera posesión, los bordes de 2:00 frente al resto y el efecto de los tiempos muertos no se clasifican (fiabilidad por mitades 0,04-0,35: ruido; solo descriptivos en la web).
- **Informe** (`live_prep/scouting_report.py`, `build_scouting_report(datos, team_report=None, comparison=None, gender="")`):
  - funciones puras que convierten esos datos en claves tácticas en español (máx. 8; umbrales en `ScoutingConfig`):
  - dependencia de una anotadora, quién lleva los finales ajustados, el cuarto peor y los inicios/cierres de cuarto malos, qué pasa tras sus tiempos muertos, zonas que defiende mal o desde las que es peligroso (con intentos suficientes y por encima del tercer cuartil de los equipos de la liga, #1158: `scouting_collect` le pasa las zonas de cada equipo, propias y concedidas, y `zone_rating.rate_zone` las valora como en Analytics; antes, 8 puntos sobre la liga) y las alertas que le saltan con frecuencia.
  - Además: récord, jugadoras, quintetos con su rendimiento, zonas, alertas en palabras y un **plan de partido** (neutralizar/explotar) que usa el `training` del informe de equipo en modo rival (`report_engine`) si se le da y las claves del motor.
  - **Una muestra pequeña (< 5 partidos) se dice siempre** y las claves exigen un mínimo de intentos/partidos.
- **Comparativa propio frente a rival** (`live_prep/scouting_compare.py`, `compare_teams(own, rival)`, lo que aportaba #143): estadística a estadística con las filas de equipo del informe de equipo (`report_engine.catalog`): ventaja de un lado según la dirección de cada estadística y un umbral del 5 % (ritmo y mezcla de tiro, sin ventaja).
- **Servicio** (`services/scouting_rival_service.py`, que corre en la publicación de `scouting/` y en los generadores; el router y el trabajo en segundo plano se retiraron con la API, #1199): `ScoutingRivalService(db).build(colección, equipo, equipo_propio=None, progress)` lee los partidos de uno en uno (`games_from_mongo`), reúne los datos del motor, añade el informe por reglas en modo rival (`TeamReportService`, enriquecimiento: si falla se avisa y se sigue), la comparativa si se da el equipo propio y devuelve el informe;
  - **FEB y FBCYL** (#635: en FBCYL sin copas, con el aviso de que su jugada a jugada es experimental).
  - La publicación lo calcula por equipo y alcance (`scouting_export`), sellado, y la web lo lee; ya no hay endpoint (`POST /api/v1/scouting-rival` y su job se eliminaron).
- **Web** (`frontend/src/pages/ScoutingRivalPage.tsx`, ruta `/:collection/scouting-rival`, entrada en la barra lateral y en el hub; `api/scoutingRival.ts`): se elige **el equipo a analizar entre todos los de la competición** y, opcionalmente, nuestro equipo para la comparativa;
  - «Generar informe» lee el informe **publicado** (no hay trabajo ni progreso) y muestra la **vista previa en pantalla** (récord, perfil, claves, plan, jugadoras, alertas y comparativa; el aviso de muestra pequeña) y **Descargar PDF** (repetible).
  - FEB y FBCYL (#635; la web lo lee de los ficheros publicados, con el aviso del jugada a jugada experimental de FBCYL).
- **Género (#495)**: las etiquetas de `ALERTS` son plantillas (`{jugadores}`, `{Jugadores}`, `{los_titulares}`) y `alert_label` las formatea con `live_core.lexicon` según el género de la competición (`F`/`M`; vacío = masculino neutro). `ScoutingRivalService` lo saca del catálogo del publicador (`competition_infos`, `gender_of` inyectable; un fallo lo deja en neutro) y el informe lo devuelve en `gender`; el PDF y la página de scouting titulan «Jugadores/Jugadoras clave» y la etiqueta del área según él.
- **PDF** (`services/scouting_pdf.py`, `scouting_pdf_parts.py`, `render_scouting_pdf(informe, subtitle, own_name)`): fpdf2 con las fuentes base (Helvetica, Latin-1: los signos tipográficos se simplifican y lo que no cabe, como emojis o flechas, sale como `?`) y el gráfico de zonas con matplotlib (API de objetos, sin `pyplot`: seguro en un hilo).
  - Secciones: perfil, claves tácticas, plan de partido, jugadoras clave, quintetos, zonas (gráfico + tabla), cuartos y tiempos muertos, alertas del motor sobre el equipo, comparativa propio frente a rival y partidos analizados; las que no tienen datos se omiten y una muestra pequeña se avisa en la primera página.
  - Cada alerta del motor tiene su rótulo en `scouting_report.ALERTS` (indexado por el **id que emite el motor**, que no es el de la regla); un test falla si aparece una regla nueva sin rótulo.

## Ritmo del partido: pace.py, PaceModel (#209)
- `live_core/pace.py` (`PaceModel`, expuesto en `analysis.pace` junto a `four_factors`): **ritmo** = posesiones medias de ambos equipos (`FGA − ORB + TOV + 0,44·FTA`) por 40 min de juego;
  - **habitual** = media de temporada de cada equipo por separado (`baselines.pace_own_per_40`/`pace_rival_per_40`, calculada al generar el paquete sobre los partidos de cada equipo; `sample_games` da el tamaño de la muestra);
  - FBCYL (#1302): el partido se lee de Mongo con proyección y el documento adaptado no trae totales de caja; `game_sources._fbcyl_adapt` calcula `game_pace` sobre el documento guardado (la proyección incluye los totales de equipo que usa) y lo deja en `PACE_KEY`, que el constructor lee antes de `game_pace`. Un ritmo ilegible (0) no entra en la media.
  - **+/-** (`delta_own`, `delta_rival`) = ritmo actual − habitual;
  - **proyección** (`projected_possessions`, por equipo) = **extrapolación pura**: posesiones vistas + ritmo actual × tiempo de juego restante (sin mezclar con los habituales; en tiempo reglamentario equivale al ritmo actual por 40 min; en una prórroga queda lo que falta de ella, #1444).
  - No es fiable hasta `RuleConfig.pace_min_elapsed_s` (300 s): en Zamora–León (real: 69,1 posesiones por equipo) la proyección daba 44,9 a los 3 min, 63,3 a los 5, 65,0 a los 10, 67,2 a los 15 y 69,1 a los 30. Paquetes anteriores sin los habituales dan `null` en ellos (la app muestra «—»).
  - App: `ui/PaceCard` bajo el marcador (ritmo actual, «Proyección final: ≈ N posesiones por equipo» y dos filas con +/- en color y «más rápido / más lento / como siempre» con margen de 1 posesión; «Calculando…» hasta ser fiable). Solo ritmo: no proyecta puntos totales.

## Posesiones: possessions.py, tracker único (#350)
- `live_core/possessions.py` (biblioteca estándar; tipos y umbrales en `possession_types.py`; FBCYL entra con `events_fbcyl.parse_moves`, cuyo reloj `min:sec` es tiempo restante) convierte los eventos normalizados en posesiones: `track(events, team_ids)` para un partido y `PossessionTracker.feed(event)` / `finish()` de forma incremental.
  - Es la **única** máquina de estados de posesiones (sustituyó a la de `src/pbp`, eliminada junto con sus heurísticas de rebotes y tiros libres); `src/pbp/possession_core` la usa para las filas de posesiones (con las columnas de calidad `Posesion_contada`, `Posesion_reparada`, `Hueco_previo` y `Puntos_segunda_oportunidad`) y `possession_quality` aplica la misma regla de rebotes para auditar el pbp contra el boxscore.
  - `PossessionQuality` lleva también los puntos de los tiros libres de técnicas por equipo (`technical_points`) y por jugador (`technical_by_player`, #352: no son posesión pero cuentan para el banquillo).
  - Por partido, `src/pbp/game_possessions.team_game_possessions` combina el tracker con la validación de rebotes y pérdidas contra el boxscore y `game_derived` lo guarda en el documento (`DERIVED`, ver [DATA_FORMATS.md](DATA_FORMATS.md)); los pipelines de temporada lo leen.
- **Reglas**: una posesión acaba con canasta (el and-1 acaba con su tiro libre), último tiro libre de la serie, pérdida, o tiro fallado cuyo rebote coge el rival; el rebote ofensivo la mantiene.
  - **Ofensivo = rebota el mismo equipo que falló** (incluidos los rebotes de equipo; es el sentido real del juego, aunque el PDF oficial de 2026-27 etiquete algunos al revés, ver `docs/evaluaciones/2026-10-16_pdf-ground-truth.md`).
  - Los **tiros libres de una técnica no son posesión** y no cambian quién tiene el balón; (con una serie de tiros libres esperando, la técnica debe **un** TL y la serie conserva su tipo, #1118; «Flagrante» cuenta como antideportiva) una **antideportiva** es una serie (posesión) tras la cual el balón sigue siendo del que tira (posesión consecutiva del mismo equipo, sin contar como rotura). Los mates puntúan como tiros de 2 (#365).
- **`Possession`**: equipo, periodo, inicio y fin (segundos de juego y nº de línea),
  - `origin` (`period_start`, `made_basket`, `turnover`, `steal`, `def_rebound`, `team_def_rebound`, `trip`, `unknown`),
  - `outcome` (`made_fg`, `ft_made`, `missed_shot`, `turnover`, `trip`, `period_end`, `inferred`), puntos, puntos de segunda oportunidad, `orebs`, `points_by_player`, `timeouts` (los pedidos antes o durante), `steal`, y las marcas de calidad `counted`, `repaired` y `gap_before`.
  - Algunas decisiones necesitan el evento siguiente (and-1, último tiro libre, rebote reparado): la posesión se cierra cuando llega o en `finish`.
- **El feed tiene errores de anotación** y la calidad de lo que se calcula depende de la de los datos de origen. Si un equipo actúa sin tener el balón, la posesión del rival se cierra como `inferred` (no cuenta) y se marca el hueco (`gap_before`). Si el rebote consta como del rival pero actúa a continuación el equipo que falló sin nada del rival en medio, se reinterpreta como rebote ofensivo **solo para la posesión** (`repaired`, `repaired_orebs`): el ORB% se calcula siempre con los rebotes tal como constan. Con tiros libres técnicos entre medias no se repara.
- **Calidad del partido** (`PossessionQuality`): `breaks_raw` son las **roturas de alternancia** (dos posesiones contadas seguidas del mismo equipo dentro de un periodo, antes de reparar; `breaks` después de reparar), y `level` = `ok` (≤ 4), `doubtful` (5-7) o `unreliable` (≥ 8) (umbrales de `possession_types`, acordados el 16/10/2026: 85,2 % / 11,2 % / 3,6 % de los 1.709 partidos históricos).
  - Es informativo: qué partidos se dejan fuera de las cifras lo decide su impacto (`reliable` de `DERIVED`, #390: más del 10 % de los puntos en posesiones de origen desconocido, o un recuento más de un 10 % distinto de la estimación), no el número de roturas.
  - `difference` = |posesiones de un equipo - las del otro|: 0-1 si el feed está completo (media 1,4 en el histórico; el pbp se desvía menos de la alternancia que la fórmula en todos los tramos de calidad).
- **Pruebas**: `tests/test_live_core_possessions.py` (escenarios) y `tests/test_possession_tracker_real_games.py` sobre `tests/fixtures/pbp_possessions.json.gz` (40 partidos reales: los puntos de las posesiones + tiros libres técnicos suman el marcador oficial en todos).

## Canario de formato FEB: canary.py (#136)
- `src/live_prep/canary.py` (`python -m src.live_prep.canary [--match CODE] [--reference FILE]`) descarga un partido **finalizado** (por defecto 2477341, el de `src/JSON_samples/feb_game.json`) con el scraper y comprueba: (1) **esquema**: toda ruta de HEADER/BOXSCORE/PLAYBYPLAY/SHOTCHART del documento de referencia sigue presente y con los mismos tipos (los campos nuevos solo avisan);
  - (2) **invariantes**: el motor reproduce marcador final, faltas por jugador y anotados por equipo del box score oficial y `LiveSession` reproduce el partido.
  - Código de salida 0 = OK, 1 = deriva/invariante roto, 2 = FEB inaccesible (no concluyente).
  - Workflow `feb-canary.yml`: a diario (05:30 UTC), manual y en PRs que toquen el canario/`live_core`; 3 intentos si FEB no responde; una deriva abre **un** issue con etiqueta `canary` (o comenta en el abierto).
  - Límite: solo ve partidos terminados; el feed en directo (status, refresco, JWT) exige un partido real (#118).
  - Si cambia el formato a propósito, actualizar `src/JSON_samples/feb_game.json` (y los vectores).

## Datos: snapshot, paquete, alertas (Advice), severidades (#357, #234, #236, #229)
- **Posesiones del directo (#357)** (`live_core/live_possessions.py`, `PossessionCounters`): `LiveGame` pasa cada evento aplicado al tracker y el snapshot lleva `possessions` = `{counted{tid}, origins{tid:{origen:{n, pts}}}, quality{level, breaks_raw, breaks, inferred, difference}}` sobre las posesiones **ya cerradas** (la que está en juego no cuenta hasta que llega el evento que la cierra);
  - los tiros libres de técnicas son el origen `technical`, así que los puntos de un equipo suman su marcador cuando se cierra su última posesión. Un partido sin dos equipos da `null`.
  - Solo infraestructura: **ninguna alerta las usa todavía**;
  - las reglas previstas en #357 (salida fría, ATO rival tras tiempo muerto, tiempo muerto propio sin efecto) se descartaron porque su cifra es ruido de un partido a otro (fiabilidad 0,04-0,35, ver «Origen de los puntos» del scouting, #358) y, dentro de un partido, hay muy pocas posesiones para disparar nada fiable;
  - «puntos tras pérdida del rival» queda para cuando haya datos reales del staff (#235).
  - Cambia el digest del snapshot de los vectores (regenerados); la actualización del motor sigue por debajo de 100 ms.
- **Snapshot** (`LiveEngine.update`): `period, remaining, elapsed, last_num, score{tid}, teams{tid:{name, fouls_game, fouls_by_period, timeouts, stats{fg2m…pts, tov, tov_team, orb, drb…}}}, players{pid:{name, team_id, on_court, minutes, stint, pf, pts, stats, stints_done, stint_sum}}, log, scoreboard{tid}, possessions, zones{tid:{zona:{a,m,pts}}}`. `score` = lo que suma el play-by-play; `scoreboard` = lo que dice la cabecera (null si no lo dice o a 0-0). `log` = entradas `[elapsed, team_id, kind, value, player_id, period]` (ver *Registro de eventos y ventanas*).
- **Paquete**: `team, rival, `tables{players, rival_players (cada jugadora con `ft_pct`, `fta`, `clutch` y, desde la 0.5.2, su temporada para el Boxscore: `fd_per40`, `pm_per40`, `val_per40`, `val_gross_per40`, `fg2_pct`, `fg_pct`, `min_share`, `adv`), zones{rival,league,own,rival_conceded}, lineups[] (quintetos más jugados de ambos equipos), roles[], roster (opcional)}, baselines{four_factors_prior/sd, pace_per_40 (mezcla de ambos equipos;
  - se mantiene), pace_own_per_40, pace_rival_per_40, league_rates, impact_league, sample_games, ft_league_pct}, rule_config, competition_meta`. Cifrado para subirlo a una carpeta de Drive compartida por enlace.
- **Alertas** (`Advice`: `key, id, severity, category, message (es), evidence, proposal[], rearm_s`).
  - Cada clave sale una vez; una regla con `rearm_s` puede repetirse tras ese tiempo de juego y la repetición sale como `key#n` (2.ª, 3.ª…), porque la app descarta las claves que ya mostró (#234: en Zamora–León se perdían 6 de 27 alertas). **Interruptor por regla (#236)**:
  - cada regla tiene un id (`config.RULE_IDS`: `foul_trouble`, `rival_foul_trouble`,
  - `team_fouls` —cubre `team_fouls_bonus` y `rival_near_bonus`—, `rival_run`, `turnover_streak`, `fatigue_high`, `four_factors_lever`, `rival_hot_player`, `rival_zone`, `rest_starters`, `cold_shooting`, `rival_hot_shooting`, `free_throw_cold`, `scoring_drought`, `long_run`, `game_flow_windows`, `rival_player_form`, `own_player_form`, `rival_star_bench`, `disqualification`, `timeout_budget`, `first_half_timeouts`, `key_fouls_close`, `rival_foul_pair`, `closing_briefing`, `period_summary`, `advantage_management`, `pace_control`, `lineup_net`, `player_plus_minus`, `own_zones`, `rival_defence_zones`, `rival_zone_player`,
  - `paint_battle`) y el paquete puede apagarla con `rule_config: {"rules_off": ["rival_run"]}` sin generar otro paquete. Por defecto nada está apagado.
  - El motor **ignora** los ids desconocidos (un paquete escrito para un motor más nuevo no debe romper la app); `config.unknown_rule_ids` sirve a las herramientas que escriben la configuración para rechazar erratas.
  - Decisión del 13/10: las reglas nuevas de la épica #260 se integran **activas** (sin esperar a 5 partidos de León); el interruptor es la salida si una resulta ruidosa.
  - Reglas v1: faltas de jugador (aviso `min(periodo+1,3)`, 4 = crítica, nunca la 5ª), bonus de equipo, parcial rival 0-8 en 2:30, 4 pérdidas en 5', fatiga alta, palanca de Four Factors (≥3 pts/100), rival fuera de su ritmo (puntos, ORB, robos, asistencias, triples, TL), zonas del rival (eficiencia y volumen).
  - Umbrales = placeholders **por confirmar** con el staff.
- **Jerarquía de severidades (#229)**: la severidad es la urgencia para el staff.
  - `critical` (actuar ya) = 4.ª falta de un jugador y parcial rival; `warning` (valorar actuar) = 3.ª falta, pérdidas seguidas, bonus propio, jugador rival fuera de ritmo y fatiga con índice ≥ `RuleConfig.fatigue_warning_index` (80); `info` (contexto) = fatiga 60–79, palanca de Four Factors, zonas del rival, faltas y bonus próximo del rival. En la app (`ui/AlertList`, `ui/AlertCard`):
  - contador por nivel en la cabecera y **un único flujo cronológico** (#313, decidido por el usuario el 14/10/2026: antes se agrupaba por severidad, con las informativas colapsadas, que se pasaban por alto, #309):
  - la alerta más reciente arriba, **agrupadas por cuarto** (#406: un grupo plegable «Cuarto N · k alertas» / «Prórroga N», derivado de la etiqueta de reloj de cada alerta; el cuarto en curso va abierto, el anterior se pliega solo a los `AUTO_FOLD_S` = 120 s de juego del siguiente, y lo que el staff abre o pliega a mano se respeta; sustituye al corte de 20 visibles y «Ver las N anteriores»);
  - la severidad (color) y la categoría (icono y etiqueta) son marcas de cada tarjeta y las críticas ya no se fijan encima;
  - **los contadores de la cabecera son el filtro** (#322): pulsar «N críticas / avisos / informativas» oculta o muestra esa severidad (`aria-pressed`, atenuado y tachado mientras está oculta; los contadores siguen contando todo), el filtro se aplica **antes** del corte de 20 visibles y se recuerda en el dispositivo (`basketlab-live-alert-filter`); con todo oculto lo dice;
  - la categoría (faltas, rotación, rival, juego = `four_factors`, ritmo = `gestion`) es una etiqueta con icono (`lucide-react`) y color propios (`--cat-*`), separada de la severidad (`--sev-*`).

## Verificado
Estado, faltas por jugador, totales de equipo (tiros, ORB/DRB, pérdidas, robos, asistencias) y minutos coinciden con el box score oficial de la muestra; `SHOTCHART` = tiros del PBP; zonas idénticas al clasificador con shapely. **Pyodide 314 (Python 3.14) reproduce 320/320 vectores** de CPython 3.11; en un PC bajo Node: carga 1,5 s, importar 52 ms, actualización completa p50 20 ms / p95 26 ms (**no medido en tablet**).

## Pruebas: vectores y CI
`tests/test_live_core_*.py`, `test_live_prep_*.py`; vectores: `tests/live_vectors/generate.py` → `vectors.json` (Python = referencia) y `tests/pyodide/run_vectors.mjs` (mismo ejecutor en Pyodide); CI `live-vectors.yml` regenera y exige `git diff` vacío. Tras cambiar `live_core`: regenerar vectores y revisar el diff.

## Límites y pendientes
- **Reglas nuevas** (épica #260, se integran activas y se miden con el evaluador #238): catálogo y evidencia en [LIVE_RULES_CANDIDATES.md](LIVE_RULES_CANDIDATES.md), con la evaluación del motor sobre Zamora–León en [evaluaciones/](evaluaciones/2026-10-10_zamora-leon_motor-de-reglas.md).
- **Sin verificar con FEB real**: forma de `status/statusText` en directo, refresco de `BoxScore/KeyFacts/ShotChart`, vida del JWT, calendario de partidos futuros (hoy el scraper descarta partidos sin resultado).
- Parámetros placeholder: `ff_beta`, spreads, `n0`, pesos de fatiga. Sin datos de emparejamiento jugador-vs-jugador. El recomendador usa los quintetos del paquete (#132) pero **hay pocos datos del quinteto resultante** (con 10 min juntos, 0 de 115 propuestas en la demo; los umbrales son provisionales y se revisarán con más partidos). Rol inferido sin posición (el puesto de la plantilla de FEB se descartó: a menudo está vacío o no refleja el estilo de juego). 3 triples sobre la línea caen como de 2. Esquinas casi vacías (dato de origen).
- Decidido, **no implementado**: app Android independiente (Capacitor, motor en Web Worker con Pyodide, FEB vía HTTP nativa), modo local. Capas de prueba cloud previstas (Playwright/emulador/Firebase) en [TESTING.md](TESTING.md).

## Pantalla Partido y partidos finalizados: orden, FinishedMatches, REPLAY_COMPAT (#405, #407, #556, #562)
- **Orden de la pantalla Partido (#405)**: marcador · controles de reproducción (solo en revisión o demostración, para reproducir con comodidad) · ritmo · probabilidad de victoria · alertas; después, lo demás (formación, conexión con FEB, feedback). Ritmo y probabilidad muestran solo su valor y pliegan el resto.
- **Partido finalizado, revisable en diferido (#407)** (`feed/finishedStore.ts`, `ui/FinishedMatches.tsx`, `feed/useLiveFeed` → `onFinished`): al terminar el feed en directo (estado final de FEB) la app guarda en IndexedDB (`basketlab-live-finished`) el paquete con el que se siguió y el **último documento fusionado** (lleva toda la jugada a jugada), con un máximo de `MAX_FINISHED` = 5 partidos (≈ 1 MB cada uno; el más antiguo sale).
  - La sección **«Partidos finalizados»** de la pestaña Partido los lista (también los de sesiones anteriores) y «Revisar …» los reproduce por el motor como el partido de ejemplo (`engine.loadReplay` / `replay`: las alertas se regeneran sin el retraso del feed).
  - **Cargar otro partido baja la conexión del anterior (#557)**: todo lo que empieza otro partido (`reset` de `App`: descargar un paquete, importarlo, abrir una demo o un finalizado) desconecta antes el directo en marcha y guarda lo seguido (#556); lo guardado lleva el paquete **con el que se siguió** (`plaintextRef`), no el que haya en el almacén en ese momento.
  - **El primer arranque de una versión que sube `REPLAY_COMPAT` limpia lo guardado antes (#562, 0.4.1)**: `feed/compatMigration.ts` (`purgeStale`) elimina los partidos finalizados y las grabaciones con una compatibilidad menor y lo dice en la pestaña *Partidos* («Se han eliminado N partidos guardados con una versión anterior…»);
  - marca el número en `localStorage` (`basketlab-live-compat`) y no vuelve a borrar nada hasta la siguiente subida (si el almacén no se puede leer no marca nada: reintenta al arrancar de nuevo).
  - La 0.4.1 es la compatibilidad **3** (prior bayesiano de los equipos y probabilidad calibrada por familia, #567): al estar los paquetes de demostración con el prior antiguo, **se regeneran** con `tests/recordings/make_package.py <código> [F|M]` (el género va en el `rule_config`: sin él, la probabilidad usa los valores genéricos) y `demo_builder` para FBCYL.
  - **Lo guardado con un motor anterior se avisa (#562)**: cada partido finalizado y cada grabación llevan `compat` (`REPLAY_COMPAT`); los guardados con un número menor (o sin él, antes de la 0.4.1) muestran «Guardado con una versión anterior de la app: al revisarlo puede mostrar avisos, alineaciones o duraciones incorrectas. Si ves errores, elimínalo» junto al botón *Eliminar*.
  - **Todo partido seguido queda guardado (#556)**: además de al terminar (`complete: true`), se guarda **al desconectar** a mitad y **cada 3 minutos** mientras se sigue (`KEEP_EVERY_MS` en `useLiveFeed`; `complete: false`, que la lista marca como «incompleto»), de modo que cerrar la app o dejar de seguirlo no pierde el partido ni su informe PDF; el final lo sustituye por la versión completa (misma clave: el código del partido).
  - Si no hay paquete cargado y no se puede guardar, queda anotado en el registro de la sesión.
  - No se abre solo la revisión al terminar: el partido queda disponible justo después del aviso «Partido finalizado» sin cortar la lectura del marcador final.

## Análisis post-partido: postmatch.py, informe PDF (#409, #419)
- `live_core/postmatch.py` (+ `postmatch_text.py`, los textos): `build_report(doc, own_team_id, alerts)` convierte el **último documento fusionado** de un partido acabado en un informe JSON que la app pasa a PDF (`LiveSession.report` / `report_json(game_json, alerts_json)`, mismo patrón que el resto de entradas Pyodide).
  - Reproduce el documento una vez con `LiveGame` guardando las cinco propias en pista en cada canasta. Contenido:
  - **cuartos** (marcador, neto y las *claves y ajustes* del resumen de cuarto, `rules_summary.period_keys`),
  - **evolución** (cambios de ventaja, empates, máxima ventaja y desventaja, neto cada 60 s y un resumen en frases),
  - **parciales** (rachas en las que un equipo anota ≥ `RUN_MIN_PTS` = 8 puntos y el otro ≤ `RUN_MAX_AGAINST` = 2: 8-0, 10-2…, de uno y otro equipo, con reloj, marcador antes y después, quinteto propio en pista, quién entró y salió en los 2 min previos, si hubo un tiempo muerto propio antes y la explicación: causas del tramo con `windows.run_causes` si lo perdimos o sus razones —pérdidas del rival, rebotes ofensivos, triples, tiros libres, acierto— si lo ganamos),
  - **quintetos** (3 mejores y 3 peores por +/- con ≥ 120 s) y **jugadoras** (+/- con ≥ 5 min),
  - **Four Factors** y rating por 100 posesiones de los dos equipos,
  - **lo que ha ido bien y lo mejorable** (frases con números: factores con diferencia ≥ 3 puntos, cuartos ganados o perdidos por ≥ 5, parciales, quintetos con ±4, tiros libres, rating y tiempos muertos seguidos de canasta) y las **alertas** del partido (`enrich_alerts`: periodo, reloj, segundo de juego y marcador en ese momento, a partir de la etiqueta de reloj con la que la app las guarda).
  - Determinista, solo biblioteca estándar y con umbrales provisionales.

- **En la app (#409)**: la sección «Partidos finalizados» de la pestaña Partido tiene, por cada partido guardado, el botón **«Informe PDF»**.
  - El partido guardado lleva ahora también el id del equipo propio y **todas las alertas que lanzó el motor con la etiqueta de reloj con la que se mostraron** (`FinishedMatch.ownId`, `alerts`; el registro se vacía al conectar y se llena en `handleOutput`, antes del dosificador de alertas, así que no se pierde ninguna).
  - `EngineApi.report(game, alerts, ownTeamId)` llama a `session.report_json` **sin sesión en marcha** (por eso se puede pedir el informe de otro partido);
  - `postmatch/blocks.ts` convierte el informe en bloques (título, tablas, gráfica del marcador neto, listas; es donde vive el orden y el lenguaje) y `postmatch/pdf.ts` los dibuja con **jsPDF** (carga bajo demanda; A4, tablas que continúan en la página siguiente con su cabecera, pie «Página i de n», texto Latin-1: `safeText` sustituye lo que la fuente no imprime).
  - `postmatch/share.ts` lo entrega: en la tablet lo escribe en la caché (`@capacitor/filesystem`) y abre la hoja de compartir (`@capacitor/share`: WhatsApp, correo, Drive…); en el navegador lo descarga.
  - Secciones del PDF: resumen por cuartos con claves y ajustes, evolución, parciales con su explicación, quintetos, jugadoras, Four Factors, lo que ha ido bien, lo que podemos mejorar y **anexo con todas las alertas** (reloj, marcador, nivel, tipo y mensaje con su propuesta) para que el cuerpo técnico las revise sin la app.
  - Los botones se desactivan con una conexión en marcha (el motor es de un solo hilo).
  - Los plugins nuevos entran en la app con el siguiente release del viernes (`cap sync` en el workflow).
- **El informe por cuartos (#419)**: cada cuarto de `build_report` lleva su `pace` y `pace_text` (la misma línea de ritmo) y sus claves se miden dentro del cuarto, como el resumen.
  - Las faltas de las claves son las de **ese momento**, no las del final del partido (#1212): `rules_summary._foul_trouble` resta del recuento las de los periodos posteriores (`pf_by_period`).

### El paquete debe ser el del partido (#417)
- **El paquete debe ser el del partido (#417)** (`LiveSession.package_match`, `ui/PackageMismatch.tsx`): cada salida de `update`/`replay` lleva `package_match: {ok, expected, found}` con los ids de equipo del paquete (propio y rival) y los de la cabecera del documento de FEB.
  - Si no coinciden, **no hay alertas ni análisis** (solo marcador y reloj, que son del partido) y la app muestra un aviso «Este paquete no corresponde a este partido» con los equipos de FEB y los del paquete y un botón a Paquetes.
  - Los tests que usan una grabación de otro partido tienen que construir el paquete con el rival cambiado (`PreparationPackage.rival` y `dumps()`).

## Grabación local del directo y FBCYL en directo (#416, #444, #446)

### FBCYL en directo (#446): from_streaming, FbcylFeed, update_streaming
- **FBCYL en directo (#446, PR 1: el motor)**: `fbcyl_adapter.from_streaming(cuerpo, finished=False)` convierte la lectura del streaming (`streaming/match-id/{adGameId}`: estadística y movimientos en un solo cuerpo) en el **mismo documento FEB** que el motor ya lee, de modo que la app trata las dos ligas igual (criterio del usuario: el ámbito de la competición es transparente en lo que se ve).
  - Lo que resuelve: (1) los movimientos del streaming vienen **en catalán** («Cistella de 2», «Surt del camp») y siempre, sin importar `Accept-Language`;
  - `idMove` es el mismo número que en `msstats`, así que manda el código (`fbcyl_moves`);
  - un código desconocido se lee por sus palabras: si cuenta una falta («999, 1a falta») es una personal y, si no dice qué es, `other` (el motor lo ignora);
  - (2) la cabecera de un partido en juego no es FINAL: `status 2`, `quarter` = periodo y `time` = `matchTime` (reloj **restante**) y el marcador es el del cuadro; con `finished` es FINAL;
  - (3) los jugadores del streaming traen `id` y no `actorId`, y **el motor las llama por su licencia** (`playerIdExtern`, el mismo número que el `licenseId` de `msstats`, #1306): así el id del directo es el que el paquete guardó en la temporada;
  - (4) **las zonas de tiro** salen de las coordenadas de la estadística de cada jugadora (`shootingOf{Two,Three}{Successful,Failed}Point`, `xnormalize`/`ynormalize`) y se escriben como `SHOTCHART.SHOTS` con `folded: true` (FBCYL pliega los dos equipos a una media pista, así que `zones.classify_shot` usa siempre `team=0`).
  - El reloj `t` del tiro sale del movimiento con el mismo `eventUuid` (34 de 147 puntos del partido real no lo tienen; cuentan para su zona y solo la inferencia de dorsales necesita el reloj).
  - **Medido en el 7/11** ([informe](evaluaciones/2026-11-09_fbcyl-directo-go-no-go.md)): una actualización cada ~1 min y, al final del partido, lecturas que **retroceden** (periodo 1, menos movimientos): el cliente de la app (PR 3) las descarta y cierra con `msstats`, porque el motor las seguiría y haría retroceder el reloj.
  - **PR 2 (paquetes)**: las jornadas de FBCYL se publican como las de FEB (`live-packages`, mismas reglas de «próximas jornadas»: manda el tiempo, no el número de jornada).
  - `scraper/fbcyl_calendar` lee el calendario ESB **una sola vez** para el grabador, el servicio de partidos y la información del índice (`calendar_rows`, `http_rows` con caché de 1 min, `calendar_matches` → `CalendarMatch`, `competition_of`):
  - el **código** del partido en el índice es `fbcyl-<idMatch>` (nunca parece un código FEB, que son dígitos; `adGameId`, la clave del directo, **no existe en los partidos pendientes**: 0 de 121 en el grupo A-1 el 9/11; aparece al acercarse el saque o al jugarse, y el cliente de la app lo resuelve entonces), la hora es `matchDay` (Madrid) y los equipos los ids estables de las partidas.
  - `MatchScheduleService(fbcyl_groups=…).next_rounds` usa el mismo `_next_rounds_of` que FEB.
  - `competition_info.fbcyl_infos` da al índice la categoría, la fase y el grupo («1ª DIVISION FEMENINA · 1ª FASE GRUPO A-1»), la temporada, el género del catálogo y `league: "FBCYL"` (los de FEB dicen `"FEB"`).
  - **PR 3 (la app)**: la app sigue un partido de FBCYL con el mismo panel *Partido en directo* que uno de FEB; la liga solo la decide el código (`feed/feedSource`: FEB son dígitos, FBCYL `fbcyl-<idMatch>`) y la liga **no se nota** en lo que ve el staff salvo el nombre de la fuente en los textos («Conectando con FBCYL…», «FBCYL no responde»; `LiveConnect` enseña el número que muestra la federación, sin el prefijo).
  - **Motor**: `LiveSession.update_streaming(cuerpo, at)` convierte la lectura con `from_streaming` y llama al `update` de siempre;
  - **una lectura con menos que la mejor vista (periodo menor, o el mismo con menos movimientos) es `{stale: true}`** y no toca la sesión (el servicio real, al final del partido, mezcla respuestas que retroceden —periodo 1 con 48 movimientos tras 593 del 4.º, 525 tras 609— y el motor las seguiría y atrasaría el reloj);
  - una igual a la mejor se procesa (el motor es idempotente).
  - `update_fbcyl_final(movimientos, estadística, at)` cierra con lo definitivo de `msstats` (al servicio le faltaron 2 movimientos) y desde ahí no se sigue ninguna lectura del flujo.
  - `last_document()` guarda el documento FEB de la última lectura aceptada (la app lo necesita para guardar el partido y revisarlo después, #407, y el flujo no tiene forma FEB).
  - Puentes: `update_streaming_json`, `update_fbcyl_final_json`, `last_document_json`.
  - **Feeds**: el bucle que repiten todos (estados, espera entre rondas, `stop`, `poke`, rondas tras el final) está **una sola vez** en `feed/feedLoop.ts` (`FeedLoop`); `LiveFeed` (FEB) y `FbcylFeed` lo extienden y cambian solo lo que una ronda pide.
  - `feed/fbcylClient.ts` lee el calendario ESB (Base64 de UTF-8), el flujo y `msstats` (mismas direcciones que el grabador de Python).
  - `FbcylFeed`: **espera el `adGameId`** (solo existe cuando el partido está por empezar: lee el calendario cada minuto y dice «esperando el inicio»), después pide el flujo cada 10 s y lo entrega al motor tal cual, lee el calendario cada `calendarEveryMs` (60 s; es grande) para ver si el partido está jugado, y **cierra con `msstats`** (`onFinal`) cuando la fila dice jugado y trae `universallyid`;
  - si `msstats` aún no contesta (lo publica un poco después) el flujo sigue y el siguiente calendario lo reintenta; tras cerrar no pregunta más.
  - Dónde se encuentra el partido: el paquete lleva `competition_meta.match.fbcyl_group` (el id del grupo en el calendario; lo pone `MatchScheduleService` en las jornadas de FBCYL) y `useLiveFeed.connect(código, {fbcylGroup})`; un paquete anterior que no lo trae dice «vuelve a descargarlo desde Partidos» en vez de buscar a ciegas.
  - **Retraso**: FBCYL no da la edad de la caché ni la hora de cada movimiento, así que el medidor no mide nada y **no se escribe la nota «Retraso de los datos de FEB»** (sería falsa); se asume el retraso que haya (la latencia real contra la pista no es medible, decisión del 9/11).
  - La grabación (`beginRecording`/`recordGap('stream')`) y el guardado del partido terminado funcionan igual, con el documento FEB del motor.
  - **Pendiente**: verificarlo en un partido real (el 15/11, Unileón–Raisan Eloy Villanueva) con el grabador activo en paralelo, y el canal SSE (#805; [lectura de la web de la FBCyl](evaluaciones/2026-11-10_fbcyl-canal-sse.md): un sondeo con la cabecera de la web da 403 igual; solo queda mirar si el REST en directo del 15/11 trae el `pushClientId`, y si no, preguntar a la FBCyl y cerrar).

### FBCYL spike (#444): fbcyl_recorder, GO/NO-GO y RecordingBuilder
- **FBCYL (spike #444)**: `src/live_prep/fbcyl_recorder.py` (calendario ESB en Base64: `state`, `isLive`, `matchDay`, `universallyid`; movimientos y estadísticas de `msstats`) y `fbcyl_recording_report.py` (veredicto: ¿crece el flujo en directo durante el partido?; y, con los cuerpos guardados, el flujo contra el documento final por contenido del movimiento —`eventUuid` falta en ≈ 23 % de los del flujo— y la cadencia con que cambia su contenido, #1176; medido en [la evaluación del 03/12](evaluaciones/2026-12-03_fbcyl-flujo-vs-final.md)); ver OPERATIONS.
  - La grabación del 31/10 no fue concluyente (solo sondeaba `msstats`, que exige el `universallyid`, y ese id aparece al terminar).
  - La web de la FBCyL (`/directos`, `react/dist/main.js`) muestra el marcador en vivo por **otro servicio, sin token**: `https://streaming.optimalwayconsulting.com/fbcyl/streaming/match-id/{adGameId}` (marcador, periodo, minuto, jugadas y estadística; `adGameId` está en la fila del calendario) y un canal SSE `.../register/fbcyl-{adGameId}/{clientId}` que empuja cada jugada.
  - El grabador lo sondea ahora cada intervalo (10 s) mientras el partido está en juego (calendario en directo u hora de inicio) y el informe decide GO/NO-GO con esa lectura; una grabación que no la sondeó dice «no concluyente».
  - **La grabación del 7/11 (Salamanca–UNILEON) dio GO** ([informe](evaluaciones/2026-11-09_fbcyl-directo-go-no-go.md)):
  - el flujo crece durante el partido (97 lecturas distintas, de 10 a 593 movimientos), llega en bloques cada ~1 min (mediana 64 s), las estadísticas de jugadoras y las coordenadas de los tiros son en vivo, y al final del partido el flujo devuelve respuestas que retroceden y le faltan 2 movimientos que sí tiene `msstats` (la fuente definitiva).
  - **Hecho en #446 (PR 3, 9/11/2026) y por verificar en un partido real** (los primeros, el sábado 21/11/2026; UNILEON juega fuera a las 17:00 y el grabador de CI, que sigue a ese equipo, lo graba para comparar con la grabación de la tablet): el cliente de la app sondea por REST (cada 10 s en juego, cada 60 s mientras espera), descarta las lecturas que retroceden y cierra con `msstats`; el canal SSE no se usa.
  - La grabación de CI (`feb-record.yml`) es independiente de la app y puede llegar tarde (la del León–Unibasket arrancó ~19 min después del salto inicial y perdió el Q1); la app, que recibe todos los documentos mientras sigue un partido, **guarda su propia grabación en el mismo formato**.
  - `live_core/recording_builder.py` (`RecordingBuilder`, biblioteca estándar) deduplica de forma incremental como lo hacía `recording_pack`: cada línea y cada tiro se guardan una vez con el fotograma en que aparecieron (`f`), se corrigieron (`fix`) o desaparecieron (`r`), más `frames` (reloj y marcador por documento), `gaps` y `base`; no se guarda un documento por sondeo.
  - **`live_prep/recording_pack.py` usa ahora el mismo constructor** (un test de ida y vuelta y un empaquetado idéntico byte a byte de una grabación real lo comprueban), así que una grabación hecha en la tablet se reproduce igual que una de CI (demo, `recording_report`, `fake_feb`).
  - Entradas Pyodide: `begin_recording_json(match, started)`, `update_json(doc, at)` (`at` = segundos desde el primer sondeo; sin él no se graba: así la demo y las reproducciones no graban nada), `record_gap_json(endpoint, at)` y `recording_json()`.

### Grabación en la app: recordingStore, Compartir grabación (#416)
- En la app (`feed/useLiveFeed`): al conectar, `engine.beginRecording`; cada documento lleva su tiempo;
  - `LiveFeed.onFailure(endpoint)` avisa del endpoint que falla con el partido en marcha (los errores de red cuentan como el boxscore) para que la grabación guarde el hueco;
  - al terminar el partido, o al **desconectar a medias**, `engine.recording()` entrega la grabación y `App` la guarda gzip (`CompressionStream`; sin él, texto plano) en IndexedDB (`basketlab-live-recordings`, `feed/recordingStore.ts`; las últimas 5, con marca de completa o incompleta; `feed/keyedStore.ts` es el almacén genérico que comparten con los partidos finalizados).
  - La sección **«Grabaciones del directo»** (`ui/RecordingsPanel`) lista cada una con **«Compartir grabación»** (`postmatch/share.shareFile`: hoja de compartir en la tablet, descarga en el navegador); el fichero `grabacion-<código>.rec.json.gz` va tal cual a `tests/recordings/`.
  - Lo que ocurrió antes de conectar no se puede recuperar.
  - Subida automática a un servidor: pendiente de que exista un destino (no se lanza el workflow de CI desde la app para no meter un token de GitHub en la app).

## Textos de las alertas: el mensaje es la situación, la propuesta es la acción (#421)
- **Convención** (la app muestra la propuesta bajo el mensaje; el PDF, al lado): el **mensaje** dice qué pasa, con sus números y una lectura corta («Triples fríos: 1/7 seguidos.», «El rival lleva 3:34 sin anotar.», «Pintura: 12-22 (-10).»); lo que hay que hacer va en la **propuesta** (`tactic`, `timeout` o `sub`).
  - Una regla **sin propuesta** conserva su acción en el mensaje (p. ej. `four_factors_lever`, `rival_zone`, `own_run`, `turnover_streak` sin tiempos muertos).
  - Cambió en `rules_flow`, `rules_streaks`, `rules_players`, `rules_zones`, `rules_discipline`, `rules_team`, `rules_timeouts`, `rules_run`, `rules_closing` y `rules_summary` (el resumen de cuarto ya no repite los «Ajustes» en el mensaje).
  - Casos con cambio de comportamiento: **`rival_run` sin tiempos muertos** propone «Sin tiempos muertos: cambio táctico o de defensa» (antes decía «Valorar tiempo muerto» sin tenerlos);
  - tras un tiempo muerto propio reciente (`recent_timeout`) el mensaje acaba con «Ya hubo un tiempo muerto propio hace poco.» y la propuesta de tiempo muerto se sustituye por «Probar un cambio táctico o de rotación»;
  - el cierre igualado dice «las propias que más asumen en el cierre» (dato) y la propuesta «Buscar a…».
  - `tests/test_live_core_alert_texts.py` lo hace cumplir: ninguna propuesta puede repetir una frase de su mensaje, ni en los escenarios de cada regla ni en los dos partidos grabados, y comprueba las frases de acción que se quitaron.

## Quinteto en pista y paradas: lineup_settle.py (#413)
- FEB escribe las sustituciones de una parada **después** de la falta, el tiempo muerto o los tiros libres, con el reloj de la parada (en el León–Unibasket, el tiempo muerto del Q2 a las 19:12:40 y sus cambios a las 19:14:01): un sondeo intermedio ve el quinteto viejo y una alerta sobre quién juega (`fatigue_high`, `player_plus_minus`, `lineup_net`, `rest_starters`) nombra a quien ya salió.
  - `lineup_settle.py` generaliza lo de #400: **mientras el último evento es una parada** (`STOPPAGE_KINDS`: tiempo muerto, falta, tiro libre, sustitución, fin de periodo; el snapshot lo dice en `last_event: {kind, elapsed}`) esas reglas callan en `AdviceEngine.evaluate`.
  - No se pierde nada: la clave solo se guarda al emitir, así que sale con el primer evento de juego si sigue siendo cierto, y si la jugadora ya salió no sale nunca.
  - Un snapshot sin `last_event` (tests, motores antiguos) no se retiene.
  - **`formation_lineup` no espera**: una alineación indebida hay que decirla durante la parada, antes de seguir jugando con ella.
  - Medido sobre los dos partidos grabados (sondeo cada 10 s): 15 de las 47 alertas de quinteto salían con una parada como último evento; con la espera se pierden 4 (las de jugadoras que ya habían salido) y el retraso medio de las demás es de unos 9 s (máximo 60 s).
**Límite conocido**: un retraso simple de las líneas (un rebote y los cambios del mismo reloj escritos 30 s después, sin ninguna parada registrada entre medias) no se puede ver. Se probó retener cuando el reloj del encabezado va por delante de la última línea y cuando el reloj está parado, y se descartó: las líneas llegan 10-50 s tarde **siempre** (retenía la mitad de las alertas durante minutos) y el primer sondeo de una pelota muerta aún ve el reloj corriendo.

## Retraso del feed y frecuencia de sondeo (#411)
- Medido con las dos grabaciones reales ([evaluación](evaluaciones/2026-10-20_retraso-del-feed.md)): una línea del play-by-play tarda **42 s de mediana, 60 s p90 y hasta ~100 s** en llegar desde que la mesa la anota (`LogTimeUtc`); FEB responde con `cache-control: public,max-age=15` y la cabecera `age` marca **11 s de mediana (p90 22 s)** de caché; el sondeo de 10 s añade 5 s de media y solo el 28 % de los sondeos trae novedades.
  - **Conclusión: el intervalo se queda en 10 s** (5 s ganaría ~2,5 s duplicando las peticiones; la caché devolvería la misma copia).
  - La app lo mide ahora en cada conexión: `feed/febClient` lee la cabecera `age` (`FebResult.age`; solo en la app nativa), `LiveFeed.onDocument(json, info)` entrega con cada documento `{receivedAt, ageS, lines: [{num, logUtc}]}` y `feed/feedLag.ts` (`FeedLagMeter`) calcula por línea nueva (la primera tanda, la puesta al día, no cuenta) el retraso, la mediana de la edad de la caché y la proporción de sondeos con novedades.
  - El panel «Partido en directo» muestra «Datos de FEB con unos N s de retraso (el 90 % llega en menos de M s)» con ≥ 5 líneas, o avisa de que el reloj de la tablet no está en hora si los retrasos salen negativos; al terminar o desconectar, el registro de sesión (y con él el diagnóstico) lleva la nota `lagNote`.