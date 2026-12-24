# Revisión del enlace de identidades de Talent (24/12/2026)

Doc solo para Claude. Qué se midió al revisar cómo se decide que un jugador de otra fuente, u otro id de FEB, es una persona de FEB, y qué regla salió de cada medida. Datos: el archivo del 24/12/2026 (26.267 partidos de FEB, 3.281 personas en 1.116 partidos de FBCYL, 19.614 personas en las plantillas de FEB de 2020 a 2026, FIBA y ESPN). Sin nombres reales: en el archivo hay menores. Las reglas vigentes, en [ARCHITECTURE](../ARCHITECTURE.md) («Enlace de identidades»).

## Enlaces falsos (#1404)

Leídos los enlaces automáticos publicados, 7 de 648 de FBCYL y 2 de 171 de la NCAA unían a dos personas: el nombre de pila, escrito entero en las dos partes, era otro (la clave solo lleva la inicial: hermanos del mismo club), o el nombre de ESPN llevaba un apellido que la persona de FEB no tiene. Comparar el nombre de pila **entero** separa bien las dos poblaciones; un parecido aproximado, no (hermanos con nombres casi iguales), así que solo se ignoran las pilas de una o dos letras («Mª»).

## Países (#1405)

FEB escribe algunos países a su manera y ESPN usa códigos propios. `CNI` son las Canarias; de los 11 `CGO` con ciudad de nacimiento, 10 nacieron en Kinsasa o Lubumbashi, así que «Congo» de ESPN vale por los dos países.

## Sexo y edad por la competición jugada (#1406)

- En 9.375 de los 26.267 partidos la etiqueta de la página no es la del catálogo (un nombre antiguo, o lleva la jornada). Por la colección, las personas de FEB sin sexo conocido bajan de 4.050 a 473, las que solo están en una plantilla.
- Las categorías y temporadas que alguien jugó en FEB acotan su nacimiento: aciertan en 19.135 de las 19.141 personas con fecha. Solo se usan para descartar.
- La medida encontró que la Minicopa LF Endesa estaba en el catálogo como minibásket: 748 de sus 917 jugadoras tenían 13 años (#1414).
- Deducir el sexo por el equipo de la plantilla ganaba un solo caso y en las plantillas hay cuerpo técnico: descartado.

## Varios ids de FEB para una persona (#1407)

**Cuántas**: 424 personas con dos ids o más (402 con dos, 21 con tres, una con cuatro), 447 ids de más: la carrera, la ficha y los enlaces de cada una estaban partidos.

**Pruebas**

| Prueba | Ids que une | Qué la avala |
|---|---|---|
| Mismo nombre completo y nacimiento en las plantillas | 51 | — |
| Misma clave de nombre en un mismo equipo y temporada, con el mismo dorsal en alguno o sin saber el de una de las partes | 396 | 304 parejas con el mismo dorsal y 95 sin dorsal en una de las partes; las 40 con dorsales distintos no se unen |

**Frenos**. Dos ids que comparten un partido son dos personas, y dos con ficha propia, también. Control: de las 79 parejas del archivo con el mismo equipo, temporada y clave de nombre y dos fichas distintas (hermanos, casi todas), 77 jugaron juntas algún partido y 2 no. Con los frenos se rechazan 7 grupos, ninguno de más de dos ids.

**Dorsales que dicen las dos cosas**. En 5 parejas el dorsal es el mismo en un equipo y distinto en otro. En 4 son dos personas con ficha que juegan juntas, y siguen aparte. La otra es una sola persona, inscrita con sus dos ids en los dos equipos de esa temporada: por eso un dorsal igual pesa más que uno distinto. Lo que no hace falta en el archivo pero se impide: que un tercer id sin dorsal una a dos que solo tienen dorsales distintos, o a dos que el staff separó.

**Lo que no se une**: la misma clave y el mismo club en temporadas distintas sin más prueba (30 parejas). Ahí el control de hermanos da ≈ 5 % de error: heredan equipo y dorsal. Se quedan como dos personas.

**Efecto en los enlaces**: ninguno cambia de persona y salen solos de la cola los casos que tenían dos candidatas que eran la misma persona: 8 de FBCYL, 2 de FIBA y 1 de la NCAA.

## Prueba por candidata en FBCYL (#1408)

La prueba solo se buscaba cuando había una candidata. Ahora se busca en cada una y se enlaza la única que la tiene.

**Cuánto vale cada prueba.** Jugadoras con una sola candidata por inicial, apellidos, sexo y edad, y con el nombre de pila escrito entero en las dos partes, sin dejar que la regla lo mire: el nombre dice después si era la misma persona.

| Lo que las une, además de la clave | Casos | Era otra persona |
|---|---|---|
| Palabras del club en común | 190 | 3 |
| Sin ellas, clubes con dos personas en común o más | 266 | 0 |
| Sin ellas, clubes con una persona en común | 31 | 2 |
| Nada | 54 | 9 |

Da igual que enseñen los clubes todos los enlaces o solo los que no dependen del club: el resultado es el mismo. También lo es si el tipo de club cuenta (`C.D.` no es `C.B.`), y cuenta.

**Apellidos únicos y corrientes.** Con nombres barajados (300 veces los segundos apellidos de FBCYL, dentro de cada sexo) se cuenta cuántas jugadoras inventadas encuentran una candidata única sin más prueba. «Desconocidas» son las personas de FEB que llevarían esa inicial y esos apellidos por azar.

| Desconocidas esperadas | Enlaces reales solo por los apellidos | Con nombres barajados |
|---|---|---|
| Menos de 0,02 | 41 | 1,0 |
| 0,02 o más | 1 | 1,3 |

Por eso el límite está en 0,02: por encima, los enlaces no se distinguen del azar.

**Lo que queda en la cola**: 33 casos. En 27 hay una sola candidata y nada la prueba (en 21, alguien más lleva esos dos apellidos) y en 6 hay varias.

## Una sola palabra del nombre en FIBA (#1409)

FIBA y FEB dan la fecha de nacimiento. De los 3.505 jugadores de FIBA, 394 comparten la fecha y dos palabras del nombre o más con alguien de FEB. Los otros 3.111 iban a la cola si compartían una, y ahí el azar pesa: la fecha sola ya coincide con alguien muchas veces.

**Control**: la misma regla con todas las fechas de FIBA movidas entre 3 y 150 días, en los dos sentidos (296 veces). Lo que salga así es coincidencia.

| Una palabra en común, y además | Jugadores | Con las fechas movidas | Qué se hace |
|---|---|---|---|
| Mismo país y el resto del nombre parecido | 6 | 0,003 | Se enlaza |
| Mismo país y otro nombre, u otro país y el resto parecido | 9 | 0,4 | A la cola |
| Otro país y otro nombre | 10 | 9,7 | No se propone |

**La inicial no basta.** En las plantillas de FEB hay 160 parejas de gemelos (misma fecha, mismos dos apellidos) y 21 comparten la inicial. Ninguno de los 393 enlaces por dos palabras depende solo de ella, así que ahora se exige el nombre de pila entero o una forma suya, que es su principio (tres letras o más) y no unas letras de dentro. Cuatro jugadores con el mismo apellido y país se quedan en la cola por eso: tres coinciden solo en la inicial y uno tiene en FIBA unas letras de dentro.

**Erratas en la fecha.** Cuatro jugadores tienen en FEB su nombre, su país y una fecha que difiere en una sola parte: no salían en ningún sitio y ahora van a la cola. Los seis homónimos del mismo país con otra fecha cualquiera no se proponen.

## Resultado

| Enlazados / por revisar | Publicado el 24/12 | #1404-#1406 | + #1407 | + #1408 | + #1409 |
|---|---|---|---|---|---|
| FBCYL | 648 / 96 | 655 / 59 | 663 / 51 | 681 / 33 | 681 / 33 |
| FIBA | 391 / 28 | 391 / 28 | 393 / 26 | 393 / 26 | 399 / 14 |
| NCAA | 171 / 27 | 183 / 15 | 184 / 14 | 184 / 14 | 184 / 14 |
