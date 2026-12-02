# Dispersión del pronóstico y pista local del rating: medidos antes de cambiar (#1171, #1220)

Fecha: 02/12/2026. Épica #1114. Ni el cambio de #1171 ni el de #1220 mejoran el pronóstico de forma que se distinga del ruido, así que **no se adoptan**; sí se enseña la confianza en la Simulación (parte de #1171).

## Datos y método

- La publicación real de `web-data` (`scripts/web_data_dump.py --source origin/web-data`): 17 ligas regulares de la 2025/26 con ≥ 100 partidos (13 masculinas, 2.429 partidos; 4 femeninas, 844).
- Walk-forward de `forecast/study/variants.ts`: cada partido se pronostica con los anteriores y nada más (`variants.study.ts`, a mano: `FORECAST_STUDY_DIR=DIR npx vitest run --config vitest.study.config.ts variants`). Pérdida logarítmica media; la diferencia con su intervalo del 95 % de un bootstrap pareado de 2.000 remuestreos con semilla.
- Un cambio solo se adopta si su intervalo no cruza el cero (el criterio de #1171: «solo si mejora el log loss»).

## #1171: σ_pred = √(σ0² + vL + vV) frente a la σ fija de la familia

`σ0 = 12` (el ruido de un partido, sin ajustar). Mejora = pérdida actual menos pérdida de la variante (positivo: mejor).

| Partidos jugados | Masculina | Femenina |
|---|---|---|
| todos | +0,0009 [−0,0016, +0,0033] | +0,0013 [−0,0008, +0,0033] |
| < 5 | +0,0003 [−0,0016, +0,0019] | −0,0010 [−0,0042, +0,0025] |
| 5–9 | +0,0007 [−0,0040, +0,0052] | +0,0009 [−0,0015, +0,0030] |
| 10–19 | −0,0004 [−0,0053, +0,0044] | **+0,0049 [+0,0014, +0,0078]** |
| 20 o más | +0,0035 [−0,0018, +0,0088] | −0,0015 [−0,0074, +0,0037] |

- La pérdida de la σ actual es 0,5463 (M) y 0,5455 (F); la mejor σ fija de la rejilla (14 y 12) y la mejor σ0 ajustada (13 y 11) difieren de ella en ≤ 0,0025: no hay una σ mucho mejor, y la que crece con la incertidumbre tampoco.
- Los intervalos de «todos» cruzan el cero en las dos familias. El único tramo que no lo cruza (femenina, 10–19 partidos) es uno de diez comparaciones: no se sostiene.
- La hipótesis de la auditoría (sobreconfianza al principio) **no aparece**: con < 5 partidos la variante no mejora (M +0,0003, F −0,0010). La pérdida de ese tramo es 0,638 (M) y 0,616 (F), con las dos σ.
- Lo que sí tiene el partido: la previa y la simulación usan reglas distintas de dispersión (σ fija en la previa; en la simulación, `gameSpread` = √max(σ² − vL − vV, 144) más la fuerza sorteada por temporada). No se unifican porque la diferencia no se mide en el pronóstico.

**Decisión:** la σ de la previa sigue siendo fija por familia. Lo que se hace es **decir la confianza** en la Simulación, con la insignia y los motivos de la previa (`leagueConfidence`: cuántos equipos han jugado menos de 5 partidos y si hay pocos partidos con que comparar).

## #1220: pista local aprendida del residuo

Aprender la ventaja de campo de `margen − (rating local − rating visitante)` en vez del margen bruto. Mejora = pérdida actual menos la del residuo.

| Partidos jugados | Masculina | Femenina |
|---|---|---|
| todos | −0,0002 [−0,0003, −0,0000] | −0,0001 [−0,0003, +0,0002] |
| < 5 | −0,0000 [−0,0004, +0,0004] | −0,0006 [−0,0010, −0,0001] |
| 5–9 | −0,0008 [−0,0013, −0,0003] | −0,0009 [−0,0017, −0,0001] |
| 10–19 | −0,0000 [−0,0003, +0,0002] | +0,0001 [−0,0003, +0,0006] |
| 20 o más | −0,0001 [−0,0003, +0,0001] | +0,0004 [+0,0001, +0,0008] |

Nunca mejora de forma sostenida: es igual o algo peor (−0,0002 en la masculina, con el intervalo apenas bajo cero). La ventaja de campo que pesa en el pronóstico es la de la familia (5 y 7 puntos); la que aprende el rating solo entra en la sorpresa de cada partido, y ahí aprender del margen o del residuo da lo mismo.

**Decisión:** el rating (`team_rating.py`, `teamRatings.ts` y sus vectores) no cambia.

## Límites

- Una temporada (2025/26), 17 competiciones; ligas de 12 a 24 equipos. Si hay más temporadas publicadas, repetir el estudio: el comando es el de arriba.
- Se mide la pérdida de la probabilidad de ganar, no la calibración de los cortes (#1173).
