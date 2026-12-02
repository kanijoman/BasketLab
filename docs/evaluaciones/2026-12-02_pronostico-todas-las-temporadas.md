# El pronóstico del partido en todas las temporadas del archivo (#1170)

Fecha: 02/12/2026. Épica #1114. **El pronóstico del partido vale en todas las categorías y temporadas, con la ventaja justa sobre «el local gana»; ninguna constante del modelo cambia.**

## Datos y método

- El archivo privado de FEB: **17.547 partidos de 299 ligas, 7 temporadas (2020/21 a la en curso, 2026/27)** de LF Endesa, LF Challenge, L.F.-2, Primera, Segunda y Tercera FEB (la liga regular y las demás fases). `forecast/study/archive.ts` lee solo la cabecera de cada partido; FBCYL no está (no trae este formato) y sigue sin evaluarse aquí.
- Cada liga se camina por su cuenta, como la enseña su página, con **solo los partidos anteriores al que se juzga**. Se reproduce con `npm run study:headline` (`FORECAST_ARCHIVE_DIR`): `forecast/study/headline.study.ts` y `headlineStudy.ts`.
- Log loss frente a «el local gana tantas veces como lleva ganando»; la ganancia (positiva si el modelo lo hace mejor) con el intervalo del 95 % de un bootstrap pareado.
- Sin ritmo (el archivo no trae posesiones) y sin semillas de los ratings (#1168). Medido sobre los partidos publicados de 2025/26, el ritmo no ayuda: −0,0017 [−0,0028; −0,0007] en la masculina y −0,0001 [−0,0007; +0,0005] en la femenina.

## Resultados

| | Partidos | Acierto | Log loss | «Gana el local» | Ganancia [IC 95 %] |
|---|---|---|---|---|---|
| Masculina | 12.078 | 69,3 % | 0,5719 | 0,6900 | +0,1181 [+0,1106; +0,1254] |
| Femenina | 5.469 | 70,8 % | 0,5547 | 0,6976 | +0,1429 [+0,1316; +0,1542] |

- **Por competición y temporada** (35 combinaciones con la temporada completa; la de 2026/27 en curso se muestra aparte en el informe): la ganancia es positiva y su intervalo no toca el cero en 32. Las tres excepciones: Primera FEB 2020/21 (+0,041 [−0,007; +0,089]) y 2021/22 (+0,043 [−0,002; +0,089]) y Segunda FEB 2021/22 (+0,029 [−0,015; +0,073]); los años de la COVID. **Segunda FEB es la categoría donde el modelo aporta menos** (+0,03 a +0,09; Tercera FEB, L.F.-2 y las ligas de arriba de las mujeres, +0,11 a +0,21).
- **Por fase:** la liga regular +0,1203 (M) y +0,1453 (F); las demás fases (eliminatorias, ascensos…) +0,0621 [+0,0203; +0,1051] y +0,0978 [+0,0449; +0,1490] con un acierto del 61 % y el 59 %: valen menos, pero siguen ganando a la referencia. Cada fase se camina sola, así que una eliminatoria no ve la liga regular, como en su página.
- **Fiabilidad por deciles:** la masculina dice de más al local entre el 10 y el 60 % (15,7 % dicho, 11,5 % pasó; 45,2 → 41,4; 55,1 → 51,3: unos 4 puntos) y acierta de 80 % en adelante (84,7 → 85,7; 94,0 → 94,7); la femenina sigue la diagonal (56,7 → 55,9; 94,3 → 97,0). El sesgo masculino **no se arregla con la pista local**: la tabla de abajo.
- **Pista local de la familia** (valor de 7 puntos los hombres y 5 las mujeres, con los mismos partidos): la masculina mejora +0,0010 [+0,0004; +0,0016] con 6 puntos, una ganancia sin peso práctico; la femenina tiene su mínimo en 5 (4: +0,0001 [−0,0009; +0,0011]). **Las constantes son casi las óptimas** en 2022 a 2026.
- **Temporada reservada 2025/26** (la última completa): +0,1426 [+0,1263; +0,1596] en la masculina frente a +0,1121 de las anteriores, y +0,1446 frente a +0,1431 en la femenina. No es peor que las demás: el modelo no está ajustado a ellas.
- **Pronósticos de un mismo día:** sin saber lo que hicieron los demás partidos del día, solo 2 de 17.547 pronósticos cambian y el log loss es igual (+0,0000 [−0,0000; +0,0000]): un partido solo mueve el rating de sus dos equipos, así que solo cambia el de un equipo que juega dos veces el mismo día. Las previas (`walkForwardPreviews`) también pueden bloquearse por día (el conjunto de escenarios no incluye los partidos del mismo día).

## Decisión

El modelo no cambia: ni la σ ni la pista local (decididas el 26/10/2026 y mantenidas en #1171 y #1220). Lo que queda como herramienta: el informe se regenera con `npm run study:headline` cuando se publique otra temporada, y los cortes bloqueados por día están en el estudio (`blockByDay`).

## Límites

- Sin semillas ni ritmo (arriba). FBCYL sin evaluar: sus competiciones están en `web-data`, pero `backtest.study.ts` solo lee las ligas de FEB.
- Los casos de un equipo no son independientes: los intervalos son algo estrechos. 2020/21 y 2021/22 son temporadas atípicas.
