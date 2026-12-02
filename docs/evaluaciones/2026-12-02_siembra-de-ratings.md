# Siembra de los ratings al empezar la temporada (#1168, #1169)

Fecha: 02/12/2026. Épica #1114. Criterio decidido por el usuario el mismo día, con estos datos.

## Datos y método

- El archivo privado de FEB: las ligas regulares de las tres categorías masculinas (Primera, Segunda y Tercera FEB) y de las tres femeninas (LF Endesa, LF Challenge y L.F.-2), temporadas 2022/23 a 2025/26, con el `teamCode` de cada equipo (los ids cambian cada temporada, el código no). 7.193 partidos masculinos y 2.516 femeninos en los tres años que se pronostican (2023/24 a 2025/26).
- Walk-forward **desde el partido 1** de cada temporada con el Kalman de producción (`team_rating`), la σ y la pista de la familia (M 15 y 7; F 14 y 5). Pérdida logarítmica media; la diferencia con su intervalo del 95 % de un bootstrap pareado. Los «descendidos» y los demás tipos usan solo las temporadas anteriores a la que se pronostica (sin fugas).
- Los tipos: los que **siguen** en su categoría, los **ascendidos** (venían de la de abajo), los **descendidos** (de la de arriba) y los **nuevos** (no estaban en la escalera el año anterior).

## Resultados

Diferencia frente a «arrastrar a los que siguen con su rating final, varianza 50» (positivo: mejor):

| Política | M, todos | M, 3 primeros | F, todos | F, 3 primeros |
|---|---|---|---|---|
| no sembrar nada (como la web hasta ahora) | −0,0082 [−0,0108, −0,0053] | −0,0218 [−0,0390, −0,0023] | −0,0116 [−0,0155, −0,0073] | −0,0635 [−0,0964, −0,0266] |
| encoger el rating un 20 % (k = 0,8) | −0,0003 [−0,0009, +0,0002] | +0,0029 [−0,0006, +0,0069] | −0,0010 [−0,0018, −0,0002] | −0,0051 [−0,0113, +0,0020] |
| encoger un 40 % (k = 0,6) | −0,0014 [−0,0024, −0,0002] | +0,0023 [−0,0045, +0,0103] | −0,0027 [−0,0043, −0,0010] | −0,0139 [−0,0263, +0,0004] |
| varianza 30 | −0,0005 [−0,0014, +0,0004] | +0,0011 [−0,0023, +0,0049] | +0,0012 [−0,0004, +0,0026] | −0,0003 [−0,0059, +0,0053] |
| varianza 60 | −0,0002 [−0,0005, +0,0001] | −0,0012 [−0,0028, +0,0002] | −0,0007 [−0,0012, −0,0002] | −0,0004 [−0,0025, +0,0017] |
| **+ media de su tipo para los que cambian de categoría** | **+0,0020 [+0,0013, +0,0029]** | **+0,0111 [+0,0060, +0,0167]** | **+0,0029 [+0,0005, +0,0051]** | +0,0129 [−0,0041, +0,0287] |
| + la media a la mitad | +0,0012 [+0,0008, +0,0016] | +0,0063 [+0,0039, +0,0092] | +0,0019 [+0,0007, +0,0030] | +0,0088 [+0,0003, +0,0170] |
| + recentrar tras cada partido | −0,0007 [−0,0013, −0,0002] | −0,0043 [−0,0087, −0,0009] | −0,0002 [−0,0007, +0,0003] | −0,0019 [−0,0059, +0,0023] |

- **Arrastrar vale mucho** (#825 se confirma sobre 4 temporadas y más partidos): sin sembrar, la pérdida de los tres primeros partidos masculinos sube 0,022 y la de los femeninos 0,064.
- **No se encoge**: k < 1 empeora (significativamente en la femenina y en la masculina con k = 0,6). **La varianza da igual** entre 30 y 60: se queda en 50.
- **La media de su tipo mejora**, sobre todo al principio (+0,011 en los tres primeros partidos masculinos), pero casi todo el efecto sale de los **descendidos y los nuevos**: sembrar solo a los ascendidos mejora +0,0004 (la media de los ascendidos) o +0,0010 (la de los peores del año anterior, la idea de #1169), con el intervalo de las dos tocando el cero.
- **No se recentra**: peor en la masculina, igual en la femenina.
- **La pendiente sobre el rating anterior** (sembrar con la media más lo que valía en la categoría de la que venía) **no aporta** (+0,0000 [−0,0004, +0,0005] en M; −0,0006 [−0,0020, +0,0010] en F).

La media de cada tipo, con las cuatro temporadas (puntos por partido por encima de la media de su grupo; entre paréntesis, los casos):

| Categoría | Ascendidos | Descendidos | Nuevos |
|---|---|---|---|
| Primera FEB | −5,4 (12) | — | +6,9 (8) |
| Segunda FEB | −3,0 (19) | +1,7 (12) | −1,1 (12) |
| Tercera FEB | — | +9,7 (17) | −1,6 (234) |
| LF Endesa | −3,6 (8) | — | (1 caso: no se usa) |
| LF Challenge | −6,9 (13) | +5,3 (5) | (1 caso: no se usa) |
| L.F.-2 | — | +0,8 (8) | −4,5 (30) |

## Criterio

1. Los que siguen en su categoría: su rating final del año anterior, centrado en su grupo, sin encoger, varianza 50 (`CARRY_VARIANCE`).
2. Ascendidos, descendidos y nuevos: la media de su tipo (familia, categoría y tipo) en las temporadas anteriores, con al menos 3 casos (si no, 0), varianza 60 (la de un equipo nunca visto).
3. Sin recentrar la media tras cada actualización.

Lo implementa `live_prep/season_seed.py`; lo usan los paquetes de jornada (`SeasonAccumulator(seeds=)`) y la publicación de `web-data` (`seeds/`, `local_data/seeds_export.py`), que la web lee (`TeamRatings.seed`).

## Límites

- Solo FEB (necesita `teamCode`). Un equipo que aún no ha jugado no tiene código en los partidos: empieza en 0 hasta su primer partido; en los paquetes live, los que siguen se enlazan antes por el club (#862), los demás no.
- Cuatro transiciones; los tipos con pocos casos (nuevos de Primera: 8; descendidos de LF Challenge: 5) se mueven mucho de una temporada a otra. El estudio se repite con `scripts/seed_study.py`.
