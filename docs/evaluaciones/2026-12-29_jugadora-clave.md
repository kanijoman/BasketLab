# Quién es la jugadora clave (#1449, #1456)

El aviso «X, jugadora clave, lleva 1:00 en el banquillo» tomaba a las dos con más minutos por partido. El usuario lo encontró débil (29/12/2026): los minutos dicen en quién confía quien entrena, no cuánto aporta la jugadora. Se ha medido qué definición elige mejor.

**Resultado:** clave son las dos con más **peso** en su equipo, la media de su parte de los minutos, los puntos y la valoración. Elige mejor que los minutos y que cualquier estadística suelta. La misma definición sirve para la estrella del rival desde el primer minuto, si lo de hoy cuenta en proporción a lo jugado.

## Cómo se ha medido
4.906 partidos FEB sénior con play-by-play (2025-26 y 2026-27), en orden y usando para cada uno solo los anteriores (al menos 3 por equipo). En los 2.809 casos de un equipo con 6 puntos o menos de diferencia a falta de 5:00 se mira qué hacen desde ahí hasta el final las dos jugadoras que elige cada definición.

- **Puntos** y **aportación**: qué parte de lo de su equipo en ese final hacen entre las dos. La aportación es el numerador del PIE (puntos, rebotes, asistencias, robos y tapones, menos fallos, pérdidas y faltas).
- **Con − sin**: diferencia del marcador por 40 minutos con ella en pista menos sin ella. Tiene mucho ruido (± 1,3) y solo orienta.
- **Se repiten**: de las dos elegidas tras 8 partidos, cuántas siguen siendo las dos primeras el resto de la temporada (260 equipos).

| Definición | Puntos | Aportación | Con − sin | Se repiten |
|---|---|---|---|---|
| **Peso (elegida)** | **40,0 %** | **45,2 %** | **+6,0** | 1,25 |
| Minutos por partido (la anterior) | 36,9 % | 41,5 % | +4,3 | 1,22 |
| Puntos por partido | 39,3 % | 41,3 % | +4,0 | 1,22 |
| Valoración por partido | 37,0 % | 44,3 % | +4,8 | 1,23 |
| PIE | 36,0 % | 42,9 % | +3,4 | 1,16 |
| Valoración por 40 minutos | 34,0 % | 41,7 % | +2,6 | 1,15 |
| Uso en finales igualados | 33,4 % | 31,8 % | +3,5 | 0,93 |
| Puntos en finales igualados | 35,0 % | 35,0 % | +4,3 | 0,88 |
| Más/menos | 25,0 % | 25,2 % | −0,3 | 0,48 |

Frente a los minutos, el peso gana 3,1 ± 0,5 puntos porcentuales de los puntos y 3,8 ± 1,1 de la aportación (± es una desviación estándar, remuestreando partidos). La ventaja en «con − sin», 1,8 ± 1,4, no es concluyente.

El rendimiento en finales igualados suena a lo más directo, pero una jugadora acumula muy pocos minutos así: quien destaca en los primeros partidos no suele repetir, y elige peor que los minutos.

## La fórmula
Para los minutos, los puntos y la valoración:

`(partidos × su parte en un partido suyo + 3 × 0,10 + hoy × su parte de hoy) / (partidos + 3 + hoy)`

El peso es la media de las tres (`live_core/key_players.py`).

- **Hoy cuenta como tres partidos** desde el 35:00, y antes en proporción a lo jugado. Sube los puntos del 38,9 % al 40,0 %, y quien se ha ido lesionada pronto deja su sitio a la siguiente. Contar solo el partido de hoy elige peor que los minutos.
- **Todas parten de tres partidos de reserva** (la décima parte del equipo), para que dos partidos buenos no basten a principio de temporada.
- **Con acta básica (FBCYL) no se usa la valoración**, porque le faltan rebotes, asistencias y robos. En 443 casos con 10 puntos o menos, la valoración sola elige a dos que meten el 26 % de los puntos, los minutos el 37 % y minutos con puntos el 43 %.

El orden que sale es coherente de arriba abajo:

| Puesto | Peso medio | En pista en el final | Puntos por 40 min | Con − sin |
|---|---|---|---|---|
| 1 | 0,169 | 85 % | 20,7 | +4,5 |
| 2 | 0,143 | 79 % | 18,2 | +6,3 |
| 3 | 0,127 | 73 % | 16,7 | +3,9 |
| 4 | 0,115 | 66 % | 15,5 | −0,6 |
| 5 | 0,102 | 58 % | 14,4 | −0,3 |
| 6 | 0,091 | 47 % | 12,4 | −1,1 |

No hace falta un peso mínimo: las dos primeras de un equipo muy repartido (peso menor de 0,13) también tienen un «con − sin» positivo.

## Qué avisos salen
| | Con minutos | Con peso |
|---|---|---|
| Avisos por equipo y final igualado | 0,57 | 0,55 |
| La jugadora ya no vuelve a pista | 29 % | 25 % |
| Lleva 10:00 o más sentada | 6 % | 4 % |

Con el motor real y el paquete que cada equipo habría tenido (238 casos de 9 grupos) salen 0,49 por equipo y final. El 9 % son con 4 faltas, y en tres de cada cuatro propone por quién entraría.

## La estrella del rival, en cualquier momento
«X, su jugadora clave, sale a banquillo» elegía a la de más puntos por partido de toda la plantilla, que en el 12 % de los partidos no jugaba. En 8.348 casos (un equipo en un partido) se mira qué parte de los puntos y de la aportación de su equipo hace la elegida desde cada momento hasta el final:

| Definición | 3:00 | 10:00 | 20:00 | 30:00 | 35:00 |
|---|---|---|---|---|---|
| Más puntos por partido (la anterior) | 15,7 / 16,8 | 15,8 / 16,8 | 16,1 / 17,1 | 15,9 / 16,7 | 16,9 / 17,9 |
| Peso, con hoy como 3 partidos desde el principio | 15,4 / 17,6 | 16,8 / 19,6 | 17,5 / 20,6 | 17,6 / 20,5 | 18,8 / 21,8 |
| **Peso, con hoy en proporción a lo jugado (elegida)** | **16,8 / 19,7** | **17,3 / 20,3** | **17,7 / 20,9** | **17,5 / 20,4** | **18,8 / 21,8** |

En el descanso gana 1,6 ± 0,1 puntos porcentuales de los puntos. Contar hoy como tres partidos desde el salto empeora los primeros minutos: dos canastas pesaban como media temporada.

La clave puede cambiar durante el partido, así que el motor recuerda quién estaba en pista de todo el equipo: una salida se dice cuando ocurre o no se dice.

Con el motor real y el paquete que cada equipo habría tenido (718 casos de 9 grupos):

| | Antes | Con peso |
|---|---|---|
| Salidas de su clave avisadas, por equipo y partido | 2,5 | 3,1 |
| Partidos en que no se nombra a nadie | 14 % | 1 % |
| Partidos en que se nombra a más de una | 0 % | 31 % |
| «Clave con 4 faltas», por equipo y final igualado | 0,83 | 0,35 |

## Lo que no dice
No se ha medido si hacer caso al aviso mejora el resultado. «Con − sin» mezcla las causas: faltas, lesiones y lo que quien entrena veía ese día.
