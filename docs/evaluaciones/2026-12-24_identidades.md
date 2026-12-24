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
| Misma clave de nombre en un mismo equipo y temporada, sin un dorsal en contra | 396 | 304 parejas con el mismo dorsal y 95 sin dorsal en una de las partes; las 40 con dorsales distintos no se unen |

**Frenos**. Dos ids que comparten un partido son dos personas, y dos con ficha propia, también. Control: de las 79 parejas del archivo con el mismo equipo, temporada y clave de nombre y dos fichas distintas (hermanos, casi todas), 77 jugaron juntas algún partido y 2 no. Con los frenos se rechazan 7 grupos, ninguno de más de dos ids.

**Lo que no se une**: la misma clave y el mismo club en temporadas distintas sin más prueba (30 parejas). Ahí el control de hermanos da ≈ 5 % de error: heredan equipo y dorsal. Se quedan como dos personas.

**Efecto en los enlaces**: ninguno cambia de persona y salen solos de la cola los casos que tenían dos candidatas que eran la misma persona: 8 de FBCYL, 2 de FIBA y 1 de la NCAA.

## Resultado

| Enlazados / por revisar | Publicado el 24/12 | #1404-#1406 | + #1407 |
|---|---|---|---|
| FBCYL | 648 / 96 | 655 / 59 | 663 / 51 |
| FIBA | 391 / 28 | 391 / 28 | 393 / 26 |
| NCAA | 171 / 27 | 183 / 15 | 184 / 14 |
