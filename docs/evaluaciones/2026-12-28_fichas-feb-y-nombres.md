# Fichas de FEB y nombres del acta (28/12/2026)

Doc solo para Claude. Qué se midió para leer la ficha de quien no está en ninguna plantilla (#1412), unir los ids de FEB cuyo nombre en el acta no es el completo (#1424) y decidir qué pasa al rechazar un enlace automático (#1418). Sigue a [la revisión del 24/12](2026-12-24_identidades.md). Datos: 26.276 partidos de FEB, las plantillas de 2020 a 2026 y las páginas de 903 jugadores. Sin nombres reales: en el archivo hay menores. Las reglas vigentes, en [ARCHITECTURE](../ARCHITECTURE.md).

## Quién no está en ninguna plantilla (#1412)

3.994 de los 23.135 ids de las actas. Una muestra de 538 fichas:

| Qué contesta FEB | Fichas | Qué es |
|---|---|---|
| 404 | 356 | Un id que FEB retiró al fusionarlo con otro |
| Con nombre | 170 | Nacimiento y nacionalidad en todas; altura en 17 y posición en 15 |
| En blanco | 12 | El equipo por el que se pregunta lo dio de baja |

- **La ficha es la del jugador en un equipo.** De las 12 en blanco, 8 dan el nombre con otro equipo suyo y las otras 4 solo tienen uno. El id de un equipo no se repite entre temporadas (3.741 equipos), así que basta con el equipo.
- **Coste**: 1,6 s por ficha; la primera carga, algo menos de dos horas.

## Nombres del acta (#1424)

La regla unía dos ids de un mismo equipo y temporada con la misma clave de nombre (inicial y todos los apellidos), y el acta calla a menudo parte del nombre.

| Lo que calla el acta | Ids que se unen de más |
|---|---|
| El segundo nombre de pila | 204 |
| El segundo apellido | 15 |
| Nada: escribe el nombre como esa persona lo tiene en otra temporada (una errata, el otro apellido) | 5 |
| Nada: los une un tercer id | 1 |

- **Efecto**: de 447 ids de más a 672, y de 424 personas a 622 (577 con un id de más, 40 con dos y 5 con tres). Ninguna unión se pierde.
- **Qué lo avala**: la persona que queda está siempre en una plantilla y FEB ha retirado los 225 ids que se le unen, todos. En el control, 38 parejas de personas con ficha propia cuyos nombres encajan en un mismo equipo: 34 jugaron algún partido juntas, 2 llevan otro dorsal y a las otras 2 solo las separa tener dos fichas, que basta.
- **Lo que no se relaja**: la inicial. La de otro nombre de pila no aparece nunca en las actas.
- **Con qué nombres**: los más completos de cada id en todas sus temporadas, y uno de ellos tiene que contener a los demás de la persona. Con los de un solo equipo y temporada, un nombre corto podía unir a dos personas de apellidos distintos y se quedaban fuera 7 de los 225. No sirve exigir que encajen todas las parejas de nombres: hay una persona a la que unas actas llaman por el primer apellido y otras por el segundo.

**La regla de antes, comprobada.** De sus 447 ids, 51 están en alguna plantilla con el mismo nombre y nacimiento. De los otros 396, FEB ha retirado 391, 3 tienen la misma ficha que su persona y **2 eran otra persona**: hermanos con la misma inicial, el mismo equipo y el mismo dorsal, que nunca coincidieron en un acta. Con las fichas leídas son dos personas con ficha propia y la regla los separa sola.

**Lo que no se une**: el mismo nombre en equipos distintos. Con ficha en las dos partes, 5 parejas son la misma persona y 160 no. Quedan 161 parejas en las que un id está retirado y el otro existe: se podrán mirar cuando el barrido haya preguntado por todos.

## Al rechazar un enlace automático (#1418)

20 de los 1.265 enlaces automáticos tenían otra persona posible cuando la regla eligió: 5 de 682 en FBCYL, 15 de 399 en FIBA (13 con una sola palabra en común y 2 con otro nombre de pila) y ninguno de 184 en la NCAA. Son tan pocos que la regla no aprende de los rechazos: el enlace guarda a las otras y la cola las enseña si se rechaza. No se guarda a quien tiene el nombre, el país y una errata en la fecha, que la regla solo busca cuando nadie más encaja: 1 de 399.

## Resultado

| Enlazados / por revisar | 24/12 | + #1424 | + 170 fichas |
|---|---|---|---|
| Ids de FEB unidos | 447 | 672 | 677 |
| FBCYL | 681 / 33 | 682 / 32 | 684 / 27 |
| FIBA | 399 / 14 | 399 / 14 | 399 / 14 |
| NCAA | 184 / 14 | 184 / 14 | 187 / 14 |

Ningún enlace se pierde ni cambia de persona, y las fichas no cambian qué id queda. Las 170 fichas salen de preguntar por 538 de los 3.994.
