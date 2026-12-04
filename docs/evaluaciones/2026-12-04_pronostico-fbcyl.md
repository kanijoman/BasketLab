# Pronóstico del partido en FBCYL (#1243)

Medido el 04/12/2026 sobre los **903 partidos de los 58 grupos de FBCYL** que publica `web-data` (la temporada 2026; sénior y formación U12 a U18, hombres y mujeres), cada grupo caminado por su cuenta con solo los partidos anteriores al que se juzga, como hace su página. Se reproduce con `npm run study:fbcyl` sobre un volcado de `web-data` (`python scripts/web_data_dump.py --out DIR --pattern FBCYL --min-games 0`, ahora con la categoría y la edad de cada competición).

## Conclusiones

1. **El pronóstico vale en FBCYL.** Gana a «el local gana tantas veces como lleva ganando» en las diez categorías, con el intervalo del 95 % por encima de cero en todas (la más justa, U12 femenina: el intervalo empieza en +0,0108). Con todas las categorías juntas: +0,2372 [+0,1874; +0,2854] en las mujeres (454 partidos, 70,9 % de acierto) y +0,2776 [+0,2296; +0,3218] en los hombres (448 partidos, 74,1 %).
2. **La σ de la familia (14 y 15) vale.** Aunque la desviación en bruto de los márgenes va de 23 a 38 puntos según la categoría (mucho más que en FEB), una vez restada la diferencia que dicen los ratings la dispersión que queda es la de siempre: la mejor σ de cada categoría está entre 9,5 y 18 y la ganancia sobre la de la familia nunca pasa de +0,015 y su intervalo siempre cruza el cero. Con todas las categorías juntas: +0,0002 [−0,0013; +0,0016] (mujeres) y +0,0022 [−0,0031; +0,0072] (hombres).
3. **La pista local de las mujeres (5) vale; la de los hombres (7) parece algo alta.** En las mujeres, la mejor (3) no mejora a 5 más que ruido (+0,0030 [−0,0037; +0,0097]). En los hombres, con todas las categorías juntas, de 3 a 6 puntos pronostican mejor que 7 con el intervalo por encima de cero (con 5: +0,0104 [+0,0039; +0,0169] de log loss; con 2, la mejor: +0,0163 [0,0000; +0,0326]) y las cinco categorías masculinas tienen su mejor pista por debajo de 7. El efecto es pequeño (≈ 1 % del log loss), de una sola temporada y buscado sobre los mismos partidos que se juzgan: **no se cambia nada**, y queda para repetir con más temporadas (#1289).
4. **Los empates no necesitan tratamiento aparte.** Un empate en 903 partidos (0,1 %, una U18 femenina). Contarlo como medio acierto (`y = 0,5`) es lo correcto y no mueve nada; el pronóstico no puede puntuar bien en un empate, que cuesta al menos ln 2 por partido, pero ocurre demasiado poco para notarse.

Decisión: el pronóstico de FBCYL usa las constantes de la familia sin cambios (σ 14 y 15; pista 5 y 7) y los empates siguen en `y = 0,5`; la pista local masculina queda en observación en #1289 (registrado en DECISIONS).

903 partidos de 58 grupos de FBCYL. Cada pronóstico se hace **solo con los partidos anteriores al que se juzga**. Se reproduce con `fbcyl.study.ts` (`npm run study:fbcyl`).

## Cifras

### Cómo son los partidos

Los grupos de FBCYL de `web-data` (la temporada en curso). El margen es el del equipo local; la desviación del margen es lo que el pronóstico tiene que cubrir, y la σ de la previa (14 las mujeres, 15 los hombres) es la de una liga de adultos de FEB.

| Categoría | Grupos | Partidos | Empates | Margen medio del local | Desviación del margen | Margen absoluto medio |
| --- | --- | --- | --- | --- | --- | --- |
| Sénior · Femenina | 3 | 119 | 0 | +3,0 | 25,1 | 19,7 |
| U18 · Femenina | 8 | 94 | 1 | +5,1 | 23,0 | 18,5 |
| U16 · Femenina | 9 | 128 | 0 | +5,1 | 31,2 | 25,8 |
| U14 · Femenina | 7 | 62 | 0 | +5,5 | 32,0 | 28,5 |
| U12 · Femenina | 4 | 52 | 0 | +2,1 | 36,6 | 32,4 |
| Sénior · Masculina | 2 | 64 | 0 | +1,0 | 22,7 | 16,7 |
| U18 · Masculina | 8 | 105 | 0 | +5,4 | 28,2 | 22,4 |
| U16 · Masculina | 9 | 177 | 0 | +4,0 | 32,6 | 27,4 |
| U14 · Masculina | 4 | 58 | 0 | +3,0 | 34,0 | 29,1 |
| U12 · Masculina | 4 | 44 | 0 | +3,0 | 38,4 | 33,9 |
| Todas las categorías · Femenina | 31 | 455 | 1 | +4,3 | 29,0 | 23,8 |
| Todas las categorías · Masculina | 27 | 448 | 0 | +3,7 | 31,3 | 25,6 |

### Pronóstico por categoría

Log loss (menor es mejor) del pronóstico del partido con solo lo jugado antes de él, cada grupo caminado por su cuenta y los de una categoría juntos, frente a «el local gana tantas veces como lleva ganando». Ganancia positiva si el modelo lo hace mejor, con el intervalo del 95 % de un bootstrap pareado.

| Categoría | Partidos | Acierto | Log loss | Log loss «gana el local» | Ganancia [IC 95 %] |
| --- | --- | --- | --- | --- | --- |
| Sénior · Femenina | 119 | 72,3 % | 0,4960 | 0,7284 | +0,2324 [+0,1476; +0,3141] |
| U18 · Femenina | 93 | 67,7 % | 0,5799 | 0,7555 | +0,1755 [+0,0656; +0,2799] |
| U16 · Femenina | 128 | 75,8 % | 0,4382 | 0,7389 | +0,3007 [+0,2204; +0,3789] |
| U14 · Femenina | 62 | 67,7 % | 0,5370 | 0,7666 | +0,2297 [+0,0647; +0,3877] |
| U12 · Femenina | 52 | 65,4 % | 0,5509 | 0,7616 | +0,2107 [+0,0108; +0,3927] |
| Sénior · Masculina | 64 | 73,4 % | 0,5492 | 0,7410 | +0,1917 [+0,0764; +0,3017] |
| U18 · Masculina | 105 | 72,4 % | 0,4868 | 0,7415 | +0,2547 [+0,1649; +0,3443] |
| U16 · Masculina | 177 | 77,4 % | 0,4298 | 0,7342 | +0,3044 [+0,2249; +0,3829] |
| U14 · Masculina | 58 | 72,4 % | 0,4459 | 0,7670 | +0,3211 [+0,2116; +0,4277] |
| U12 · Masculina | 44 | 68,2 % | 0,4834 | 0,7753 | +0,2919 [+0,1357; +0,4427] |
| Todas las categorías · Femenina | 454 | 70,9 % | 0,5088 | 0,7459 | +0,2372 [+0,1874; +0,2854] |
| Todas las categorías · Masculina | 448 | 74,1 % | 0,4676 | 0,7452 | +0,2776 [+0,2296; +0,3218] |

### Dispersión de los márgenes

La σ del pronóstico (los puntos en que se dispersa el margen final alrededor de lo esperado) de la familia frente a la fija que mejor pronostica estos partidos, con los mismos partidos sin empate. Ganancia de la mejor sobre la de la familia: positiva si la de la familia se queda corta o larga.

| Categoría | Partidos | σ de la familia | Log loss | Mejor σ | Log loss | Ganancia [IC 95 %] |
| --- | --- | --- | --- | --- | --- | --- |
| Sénior · Femenina | 119 | 14 | 0,4948 | 12,5 | 0,4938 | +0,0011 [−0,0082; +0,0093] |
| U18 · Femenina | 93 | 14 | 0,5804 | 15,5 | 0,5796 | +0,0008 [−0,0070; +0,0099] |
| U16 · Femenina | 128 | 14 | 0,4398 | 9,5 | 0,4248 | +0,0150 [−0,0089; +0,0369] |
| U14 · Femenina | 62 | 14 | 0,5364 | 16,5 | 0,5337 | +0,0027 [−0,0141; +0,0216] |
| U12 · Femenina | 52 | 14 | 0,5528 | 18 | 0,5451 | +0,0078 [−0,0243; +0,0494] |
| Sénior · Masculina | 64 | 15 | 0,5430 | 14,5 | 0,5428 | +0,0002 [−0,0035; +0,0033] |
| U18 · Masculina | 105 | 15 | 0,4852 | 11,5 | 0,4784 | +0,0068 [−0,0139; +0,0244] |
| U16 · Masculina | 177 | 15 | 0,4259 | 12,5 | 0,4225 | +0,0034 [−0,0080; +0,0147] |
| U14 · Masculina | 58 | 15 | 0,4400 | 13 | 0,4379 | +0,0021 [−0,0108; +0,0139] |
| U12 · Masculina | 44 | 15 | 0,4913 | 15,5 | 0,4910 | +0,0003 [−0,0036; +0,0046] |
| Todas las categorías · Femenina | 454 | 14 | 0,5092 | 13,5 | 0,5090 | +0,0002 [−0,0013; +0,0016] |
| Todas las categorías · Masculina | 448 | 15 | 0,4648 | 13 | 0,4626 | +0,0022 [−0,0031; +0,0072] |

### Pista local

La ventaja de campo de la previa (5 puntos las mujeres, 7 los hombres) frente a la que mejor pronostica, con la mejor σ de cada categoría (con una σ equivocada la pista se confunde con ella) y los mismos partidos. Ganancia de la mejor sobre la de la familia, con el intervalo del 95 %; el margen observado es el del local en bruto, que mezcla la pista con la fuerza de los equipos.

| Categoría | Pista de la familia | Mejor pista | Ganancia [IC 95 %] | Margen medio observado del local |
| --- | --- | --- | --- | --- |
| Sénior · Femenina | 5 | 3 | +0,0035 [−0,0103; +0,0172] | +3,0 |
| U18 · Femenina | 5 | 4 | +0,0009 [−0,0058; +0,0083] | +5,1 |
| U16 · Femenina | 5 | 4 | +0,0021 [−0,0060; +0,0100] | +5,1 |
| U14 · Femenina | 5 | 2 | +0,0032 [−0,0180; +0,0243] | +5,5 |
| U12 · Femenina | 5 | 0 | +0,0161 [−0,0215; +0,0523] | +2,1 |
| Sénior · Masculina | 7 | 2 | +0,0121 [−0,0288; +0,0520] | +1,0 |
| U18 · Masculina | 7 | 5 | +0,0045 [−0,0108; +0,0210] | +5,4 |
| U16 · Masculina | 7 | 2 | +0,0167 [−0,0080; +0,0419] | +4,0 |
| U14 · Masculina | 7 | 0 | +0,0510 [−0,0069; +0,1095] | +3,0 |
| U12 · Masculina | 7 | 0 | +0,0274 [−0,0348; +0,0895] | +3,0 |
| Todas las categorías · Femenina | 5 | 3 | +0,0030 [−0,0037; +0,0097] | +4,3 |
| Todas las categorías · Masculina | 7 | 2 | +0,0163 [+0,0000; +0,0326] | +3,7 |

### Empates

FBCYL puede acabar un partido empatado (medio punto de victoria para cada equipo). Aquí: 1 empate en 903 partidos. Se compara el log loss sin ellos (como el informe de FEB) con el de contarlos como medio acierto (`y = 0,5`).

| Categoría | Partidos | Empates | % | Log loss sin empates | Log loss con empate = 0,5 |
| --- | --- | --- | --- | --- | --- |
| Sénior · Femenina | 119 | 0 | 0,0 % | 0,4960 | 0,4960 |
| U18 · Femenina | 94 | 1 | 1,1 % | 0,5799 | 0,6067 |
| U16 · Femenina | 128 | 0 | 0,0 % | 0,4382 | 0,4382 |
| U14 · Femenina | 62 | 0 | 0,0 % | 0,5370 | 0,5370 |
| U12 · Femenina | 52 | 0 | 0,0 % | 0,5509 | 0,5509 |
| Sénior · Masculina | 64 | 0 | 0,0 % | 0,5492 | 0,5492 |
| U18 · Masculina | 105 | 0 | 0,0 % | 0,4868 | 0,4868 |
| U16 · Masculina | 177 | 0 | 0,0 % | 0,4298 | 0,4298 |
| U14 · Masculina | 58 | 0 | 0,0 % | 0,4459 | 0,4459 |
| U12 · Masculina | 44 | 0 | 0,0 % | 0,4834 | 0,4834 |
| Todas las categorías · Femenina | 455 | 1 | 0,2 % | 0,5088 | 0,5145 |
| Todas las categorías · Masculina | 448 | 0 | 0,0 % | 0,4676 | 0,4676 |

## Límites

- Solo la temporada en curso: `web-data` publica las dos últimas y FBCYL solo tiene la 2026; el archivo privado no se ha leído. Las cifras se repetirán con más temporadas.
- Grupos pequeños (de 3 a 53 partidos) y de equipos que se cruzan poco: los equipos empiezan desde 0 y se conocen poco, así que el pronóstico de un grupo es sobre todo la pista local y el primer rating. Cada grupo se camina por su cuenta, como su página, y no se comparten ratings entre grupos.
- Sin ritmo: el pronóstico usa el ritmo por defecto (70 posesiones), como el estudio de FEB. Los periodos de FBCYL duran distinto según la categoría (issue 1185) y no se ha medido si cambia algo.
- Los casos de un mismo equipo no son independientes: el intervalo de la ganancia los trata como si lo fueran y es algo estrecho.
- La mejor σ y la mejor pista se buscan sobre los mismos partidos que se juzgan (como en el estudio de FEB): sirven para ver si las constantes de la familia están lejos, no para medir cuánto se ganaría con las nuevas.
