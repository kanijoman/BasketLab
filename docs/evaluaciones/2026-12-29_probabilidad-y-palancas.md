# Probabilidad de victoria y palancas (#1446, #1447, #1448)

Medido sobre los partidos FEB del archivo con play-by-play (2025-26 y 2026-27, 6 competiciones) cuyos dos equipos llevaban ya 3 partidos: **4.148 partidos, 170 prórrogas**. Cada partido se reproduce con el motor real (`LiveGame`) y se puntúa con el paquete que cada equipo habría tenido ese día. *Error* = log loss del local; los intervalos salen de remuestrear partidos enteros. Los parámetros se eligieron con una temporada y se comprobaron con la otra.

## Los 2 últimos minutos
El modelo solo veía el marcador y el reloj. Ahora, con 2:00 o menos (del partido o de una prórroga), cuenta además:

- **El balón**: ±0,5 puntos para quien lo tiene (`wp_ball_pts`).
- **Los tiros libres pendientes**: 0,72 puntos cada uno (`wp_ft_pct`), y después el balón de quien lo vaya a tener.
- **Una dispersión propia**: 1 punto de desviación más (`wp_end_sd`), porque las últimas posesiones no son como las demás.
- **La prórroga que trae un empate**: P(ganar) = P(ir por delante) + P(empate) · P(ganar la prórroga). Antes, un empate a falta de un segundo era un 50 % aunque hubiera un favorito.

El balón y la dispersión se apagan en los 8 últimos segundos (`wp_end_fade_s`). Con el reloj a cero y tiros por lanzar no hay curva: se suma cada resultado posible.

| Tramo | Partidos | Antes | Ahora | Diferencia [IC 95 %] |
|---|---|---|---|---|
| Últimos 2:00 | 4.148 | 0,1224 | 0,1184 | −0,0040 [−0,0052; −0,0027] |
| … con 6 puntos o menos | 1.766 | 0,3646 | 0,3526 | −0,0120 [−0,0157; −0,0082] |
| 31-60 s, 3 puntos o menos | 1.002 | 0,5013 | 0,4895 | −0,0118 [−0,0185; −0,0053] |
| 11-30 s, 3 puntos o menos | 921 | 0,4690 | 0,4314 | −0,0376 [−0,0529; −0,0207] |
| 6-10 s, 3 puntos o menos | 743 | 0,4400 | 0,3692 | −0,0708 [−0,1105; −0,0370] |
| 4-5 s, 3 puntos o menos | 679 | 0,3970 | 0,3460 | −0,0510 [−0,0889; −0,0149] |
| 1-3 s, 3 puntos o menos | 678 | 0,2800 | 0,2735 | −0,0064 [−0,0218; +0,0061] |
| Justo tras una falta con tiros, 6 puntos o menos | 1.533 | 0,3102 | 0,2647 | −0,0456 [−0,0590; −0,0314] |
| Prórroga, últimos 2:00 | 170 | 0,4062 | 0,3875 | −0,0187 [−0,0290; −0,0095] |

Mejora en las dos temporadas y en las dos familias (femenino −0,0145, masculino −0,0111 con 6 puntos o menos). Fuera de esos 2 minutos la fórmula es la misma.

| Situación (% de victorias) | Real | Antes | Ahora |
|---|---|---|---|
| −1, 11-30 s, con balón · sin balón | 37 · 17 | 23 · 24 | 40 · 21 |
| 0, 11-30 s, con balón · sin balón | 64 · 48 | 51 · 51 | 63 · 40 |
| +1, 11-30 s, con balón · sin balón | 80 · 67 | 77 · 78 | 81 · 63 |
| −2 · −1 · 0, 30 s o menos, va a tirar dos libres | 28 · 55 · 78 | 4 · 18 · 50 | 27 · 50 · 76 |

**Punto flojo.** Quien gana de 1 con el balón y 10 s o menos gana el 96 % y el modelo dice 88 % (antes 92 %).

**Probado y descartado, sin ganancia fuera de la muestra:** recalibrar σ y la ventaja de campo, actualizar la fuerza de los equipos durante el partido, contar el bonus y quitar dispersión cuando quien gana tiene el balón (0,3527 con y sin ello).

## Sin paquete
El modelo tomaba como ritmo del partido el observado: una canasta a los 3 segundos eran 800 posesiones por partido y la probabilidad caía «de 50 % a 9 % en 0:03». Ahora parte de 70 posesiones (`DEFAULT_PACE`) y lo observado va pesando más, como ya hacía con el ritmo del paquete. En la muestra reproducida sin paquete:

| Avisos de `win_flip` | 249 partidos FEB | 136 partidos FBCYL |
|---|---|---|
| Total | 1.542 → 1.418 | 552 → 469 |
| En los 5 primeros minutos | 286 → 180 | 146 → 82 |
| En los 2 últimos del 4.º cuarto | 50 → 51 | 11 → 9 |

Contar el balón no multiplica los avisos del final.

## Quién tiene el balón
Lo sigue `live_core/ball.py` jugada a jugada. Comprobado en el archivo:

- FEB dice cuántos tiros libres trae la falta en 205.724 de 205.782. En las personales, los que se tiran son los anunciados en el 97 %.
- Tras una falta que además da el balón (antideportiva, flagrante, disruptiva) la siguiente jugada es del equipo que tiró en el 98-100 % de los casos. La descalificante con **un** tiro libre es la técnica que echa a quien entrena: el balón vuelve a quien lo tenía.
- En 2025-26, en 816 de 1.666 antideportivas FEB escribe una «PÉRDIDA» de quien la hace entre la falta y sus tiros. No cambia de quién es el balón.
- Primera Nacional Femenina no dice cuántos tiros trae una falta (147 partidos). Tras un tercer tiro del mismo equipo en el mismo segundo, si entra, juega el rival en 23 de 24: era el último. Si quien tira después es el otro equipo, suelen ser dos (24 series frente a 5 de uno).

## Palancas: lo que un factor ha costado y lo que aún se recupera (#1447)
Cuánto de la desviación de la 1.ª parte respecto a lo esperado sigue en la 2.ª (9.818 equipo-partidos, unas 39 posesiones por parte):

| Factor | Dura [IC 95 %] | `n0` equivalente | Antes |
|---|---|---|---|
| Tiro (eFG%) | 5,0 % [3,1; 7,1] | 740 | 40 |
| Pérdidas (TOV%) | 6,7 % [4,5; 8,7] | 550 | 25 |
| Rebote ofensivo (ORB%) | 8,0 % [6,2; 10,2] | 450 | 30 |
| Tiros libres (FTr) | −5,7 % [−8,2; −3,0] | se corrige solo | 40 |

El motor daba por duradera la mitad o más de la desviación. «Nos cuesta unos 17 puntos cada 100 posesiones» no era ni lo ocurrido ni lo esperable, y con los dos equipos al 50 % de acierto podía decir 20 si la temporada venía en contra. Ahora:

- **El aviso cuenta lo ocurrido**: «nos ha costado unos 6 puntos». Con solo tiros, es la diferencia del marcador.
- **Lo que se puede recuperar es solo la parte que dura** (`n0` medido). Los tiros libres dicen dónde se han perdido puntos, pero no son la palanca de un vuelco. La probabilidad en sí no cambia: con `wp_n0` = 960, al descanso ya cuenta un 2 % de esa desviación.
- **Un factor es palanca desde 2 puntos de coste** (`lever_min_cost_pts`; 1,5 en el modo agresivo y 3 en el conservador). Con 2 salen tantos avisos como antes:

| Coste mínimo (126 partidos FEB, los dos banquillos) | Antes | 1,5 | **2** | 3 | 4 |
|---|---|---|---|---|---|
| Avisos `four_factors_lever` | 689 | 702 | **694** | 636 | 553 |
| `win_flip` con un factor · con el ritmo · sin palanca (de 698) | 521 · 6 · 171 | 503 · 8 · 187 | **469 · 15 · 214** | 379 · 38 · 281 | 315 · 60 · 323 |

| Con el mínimo de 2 puntos | 249 partidos FEB | 136 partidos FBCYL |
|---|---|---|
| Avisos `four_factors_lever` | 1.327 → 1.339 | 503 → 499 |
| `win_flip` con los tiros libres como palanca | 219 → 0 (de 1.418) | 68 → 0 (de 469) |
| `win_flip` sin palanca | 334 → 435 | 190 → 238 |

**Límite.** Lo esperado de cada equipo se calculó con el resto de su temporada, partidos posteriores incluidos.

## Ritmo: el consejo sale del marcador (#1448)
Desde #488, si el ritmo de los 5 últimos minutos había cambiado y esos minutos habían dado un resultado, el consejo era seguir con lo que nos favoreció y dejar lo que no. Medido en 24.545 ventanas de 5 minutos:

- Hablaba en 11.243 (46 %), y en el 47 % de ellas contradecía al marcador (por ejemplo, frenar yendo por detrás).
- Seguirlo valía **−0,001 ± 0,091 puntos** por cada 10 posesiones más por 40 minutos en los 5 minutos siguientes.
- El cambio de ritmo casi no dura: su correlación con el de los 5 minutos siguientes es 0,13.

Decide solo el marcador: por detrás, más posesiones; por delante, menos. El resumen de cuarto conserva la línea del ritmo como dato, sin clave ni ajuste.

| Avisos | 249 partidos FEB | 136 partidos FBCYL |
|---|---|---|
| `pace_control` | 301 → 252 | 86 → 76 |
| Resúmenes de cuarto que aconsejaban ritmo | 151 → 0 (de 1.504) | 93 → 0 (de 816) |
| `win_flip` con el ritmo como palanca | 140 → 16 (de 1.418) | 74 → 23 (de 469) |

Con #1447 son 36 y 39: el ritmo es la palanca cuando ningún factor ha costado 2 puntos.
