# Probabilidades de corte y partidos decisivos de la Simulación, validadas (#1173)

Fecha: 02/12/2026. Épica #1114. **Las columnas de «primeros k» y «últimos k» y las cifras de los partidos decisivos valen tal como están: no se matizan en la página.**

## Datos y método

- La publicación real de `web-data` (`scripts/web_data_dump.py --source origin/web-data`): 17 ligas regulares de la 2025/26 con ≥ 100 partidos (13 masculinas, 184 equipos-corte por línea; 4 femeninas, 60).
- Walk-forward de `forecast/study/cuts.ts` (`cuts.study.ts`, a mano: `FORECAST_STUDY_DIR=DIR npx vitest run --config vitest.study.config.ts cuts`): en cada corte (10, 15, 25, 50 y 75 % de la temporada) se simula el resto de la temporada **solo con los partidos jugados** (2.000 temporadas con semilla) y cada probabilidad se juzga contra la clasificación final.
- Líneas: primeros 1, 2, 4 y 6; últimos 1, 2 y 4. Se compara con la clasificación del día (0 o 1) y con el reparto k / equipos, y se mira la fiabilidad con una tabla (10 tramos) y las colas en pasos finos.
- Los partidos decisivos: los partidos del propio equipo que quedaban por jugar en cada corte; lo que se decía de la línea si ganaba y si perdía, frente a lo que pasó en el partido y al final (137.186 casos con ≥ 100 temporadas simuladas por resultado).

## Resultados

**Brier de «estar dentro de la línea»** (menor es mejor; masculina; la femenina, con 60 casos por fila, es más ruidosa y va en la misma línea):

| Línea | Corte | Simulación | Clasificación del día | Reparto k/T |
|---|---|---|---|---|
| Primeros 1 | 10 % | 0,047 | 0,087 | 0,066 |
| Primeros 1 | 25 % | 0,036 | 0,109 | 0,066 |
| Primeros 4 | 10 % | 0,142 | 0,239 | 0,202 |
| Primeros 4 | 25 % | 0,088 | 0,087 | 0,202 |
| Primeros 4 | 50 % | 0,058 | 0,120 | 0,202 |
| Últimos 1 | 10 % | 0,062 | 0,109 | 0,066 |
| Últimos 4 | 10 % | 0,154 | 0,228 | 0,202 |
| Últimos 4 | 25 % | 0,110 | 0,207 | 0,202 |

- La simulación gana a las dos referencias en 33 de las 35 combinaciones de línea y corte de la masculina; las excepciones, «primeros 4» al 25 % (0,088 frente a 0,087) y «últimos 1» al 75 % (0,025 frente a 0,011, con 2 equipos de 184 en juego). **Antes del 25 % también gana**, con más margen: es donde la clasificación del día vale menos.
- **Fiabilidad** (todos los cortes y líneas, masculina): lo que se dice y lo que pasa coinciden en cada tramo (1 % → 2 %; 14 → 16; 25 → 26; 34 → 32; 45 → 49; 65 → 64; 85 → 83; 97 → 97). Solo el tramo 50–60 % (55 % dicho, 46 % pasó; 188 casos, 2,8 errores típicos, uno de diez tramos) y el 70–80 % de los últimos k (75 → 63; 49 casos) se alejan. Femenina, con la cuarta parte de casos, en la misma línea.
- **Colas**: lo que la simulación dice que es imposible (ninguna de las 2.000 temporadas: 1.724 casos masculinos) **no pasó nunca**, y lo que dice que es seguro (las 2.000: 103 casos) **pasó siempre**; los pasos finos entre el 0 y el 5 % se desvían como mucho 2 puntos (3,3 % dicho, 5,1 % pasó entre el 2 y el 5 %). La página puede seguir diciendo «0 %» y «100 %».
- **Partidos decisivos**: saber el resultado del propio partido mejora la probabilidad de la línea (Brier 0,079 sabiéndolo frente a 0,084 sin saberlo) y esa probabilidad, con el resultado, es fiable en todos los tramos (25 → 26; 45 → 44; 65 → 62; 85 → 82). La diferencia media entre ganar y perder es de 1,9 puntos porcentuales sobre todos los partidos, muchos sin peso: los que se enseñan son los de más efecto.

## Decisión

No se matizan las columnas ni los partidos decisivos de la Simulación (la confianza global ya se dice, #1171). Se vuelve a medir cuando haya más temporadas publicadas.

## Límites

- Una temporada, 17 competiciones; ligas de 12 a 24 equipos; sin ascensos, descensos ni playoffs (decisión tomada). Con 2.000 temporadas la cola más fina es 1 / 2.000.
- Los casos de un mismo equipo en distintas líneas y cortes no son independientes: las tablas dicen la frecuencia, no un intervalo.
