# El aviso de parcial rival y el del quinteto (#1450)

Dos avisos revisados con 4.909 partidos FEB sénior con play-by-play (9.818 equipo-partidos, 2025-26 y 2026-27).

**Resultado:** el parcial rival avisa con **0-7 sin respuesta** en 2:30 y es crítico con **0-9**. El del quinteto que va perdiendo se queda en dato: no hay nada que apoye pedir un cambio.

## Parcial rival
Antes contaban los puntos netos de los últimos 2:30, con tres niveles (6, 8 y «0-8 sin que anotemos en 2:30»). Se compara cuántas veces el entrenador pide tiempo muerto justo después: es lo más parecido a saber si también lo vio como un problema. En un momento cualquiera lo pide en el minuto siguiente el 8 % de las veces, y en los dos siguientes el 15 %.

| Condición, en 2:30 | Avisos por equipo y partido | Tiempo muerto en ≤ 1 min | en ≤ 2 min |
|---|---|---|---|
| 6 netos (el nivel bajo de antes) | 2,22 | 23 % | 31 % |
| 8 netos | 0,90 | 25 % | 32 % |
| 0-8 sin anotar en 2:30 (el crítico de antes) | 0,36 | 28 % | 36 % |
| 0-6 sin respuesta | 2,39 | 27 % | 36 % |
| **0-7 sin respuesta (aviso)** | **1,39** | **29 %** | **38 %** |
| 0-8 sin respuesta | 0,78 | 30 % | 38 % |
| **0-9 sin respuesta (crítico)** | **0,42** | **30 %** | **37 %** |

- **«Sin respuesta» se cuenta desde nuestro último punto del cuarto.** Un 0-9 en 1:00 justo después de una canasta nuestra era antes un simple «+7 neto».
- **Subir de 7 no mejora el acierto** y quita avisos. Sin el límite de 2:30, el 0-7 baja al 28 % y el 36 %.
- **Cada racha se dice una vez por nivel.** Contarla de nuevo tras cada tiempo muerto da casi los mismos avisos y no acierta más.
- **Con el motor real** (498 equipo-partidos FEB y 272 FBCYL), los avisos de parcial pasan de 3,1 a 1,5 por equipo y partido en FEB, y de 2,8 a 1,5 en FBCYL.
- **La revisión del tiempo muerto dice lo mismo que el aviso.** Contaba los 2:30 enteros, así que un 0-7 que venía después de 4 puntos nuestros salía «sin motivo claro». De los tiempos muertos pedidos en el minuto siguiente a un aviso, los que nombran el parcial pasan del 74 al 93 %.

## Quinteto que va perdiendo
El aviso decía «El quinteto en pista lleva −6 en 3:00. Valorar cambio». Lo que hace el equipo en los 2:30 siguientes:

| Tras un −6 con 3:00 o más juntas | Casos | Diferencia en los 2:30 siguientes |
|---|---|---|
| Siguen las mismas cinco | 251 | +1,17 ± 0,47 |
| Hay algún cambio | 2.776 | +0,02 ± 0,14 |

No es un experimento: quien entrena no cambia cuando ve que la cosa se arregla. Pero si cambiar ayudara, algo se vería, y va al revés. El aviso queda como información, sin consejo, sin relevos propuestos y sin contradecir a «no romper el quinteto».

## Los avisos vecinos
Medidos igual. La diferencia del marcador en los 2:30 siguientes:

| Aviso | Casos | Si se sigue el consejo antes de 1 min | Si no |
|---|---|---|---|
| «Valorar relevo» (una jugadora con −8 en su tramo) | 22.333 | −0,08 ± 0,12 | +0,13 ± 0,05 |
| «No romper el quinteto» (parcial nuestro de +8) | 6.946 | −0,16 ± 0,12 | −0,37 ± 0,13 |

«No romper el quinteto» va en la buena dirección, aunque por muy poco, y se queda como está. «Valorar relevo» tenía el mismo defecto que el del quinteto: desde el 29/12/2026 también es solo un dato (#1456).

Los márgenes (±) son del 95 %.
