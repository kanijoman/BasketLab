# Novedades de BasketLab Live

Una línea por cada cambio que el staff nota en la app, en español llano y sin números de issue ni jerga de código. La escribe el PR que hace el cambio, al final de «Sin publicar», con el formato `- [Novedad] …`, `- [Mejora] …` o `- [Corrección] …`, de 90 caracteres como máximo (las notas caben así en los 500 de Play Console) y sin acabar en «…» (parecería un título recortado). Un cambio interno (tests, docs, CI, refactor, dependencias) no lleva línea. La release toma las líneas nuevas desde la versión anterior y las agrupa (`scripts/live_android_release.py changelog`); renombrar «Sin publicar» a la versión tras publicar es opcional.

## Sin publicar

- [Corrección] «Buscar actualización» ya no se queda en «Buscando…» si Google Play no responde.
- [Mejora] «Acerca de» y el diagnóstico dicen qué versión ofrece Google Play.
- [Corrección] En FBCYL ya se cuentan todas las faltas, con sus avisos de faltas y bonus.
- [Corrección] Si el acta no apunta rebotes, asistencias ni pérdidas, la app no opina de ello.
- [Corrección] El aviso de descalificación sigue las normas de 2026: flagrantes y técnicas de cat. 1.
- [Corrección] El bonus cuenta todas las faltas de jugadora y sigue en la prórroga.
- [Corrección] Una canasta sobre la bocina cuenta solo en el cuarto que acaba.
- [Corrección] Rachas y resumen de cuarto esperan si al acta le falta una canasta del marcador.
- [Corrección] En una prórroga empatada la probabilidad de ganar ya no es siempre del 50 %.
- [Corrección] Al dejar de estar igualado un final ya no se repiten de golpe sus avisos.
- [Corrección] Una descalificada con menos de 5 faltas ya no se propone como relevo.
- [Corrección] Los avisos de rachas dicen el tramo real si el cuarto acaba de empezar.
- [Corrección] Una sequía que llega a los 6 minutos vuelve a avisar, como crítica.
- [Corrección] Sin tiempos muertos, un parcial largo ya no propone pedir uno.
- [Mejora] En los 2 últimos minutos la probabilidad cuenta el balón y los tiros libres.
- [Corrección] Sin paquete, una canasta en el primer minuto ya no hunde la probabilidad.
- [Mejora] El consejo de subir o bajar el ritmo sale del marcador, no de la última racha.
- [Mejora] El aviso de tiro, balón, rebote o tiros libres dice los puntos que ya ha costado.
- [Corrección] El aviso de una rival que concentra los puntos ya no repite el consejo.
- [Novedad] Avisa si una jugadora clave sigue en el banquillo en un final igualado.
- [Mejora] El parcial en contra avisa con 0-7 sin respuesta y es crítico con 0-9.
- [Mejora] El quinteto que va perdiendo se dice como dato, sin pedir un cambio.
- [Corrección] El análisis de un tiempo muerto nombra el mismo parcial que su aviso.
- [Mejora] Clave es quien más pesa hoy: también en las 4 faltas del cierre y en el rival.
- [Mejora] Una jugadora con más/menos muy malo se dice como dato, sin pedir su relevo.
- [Corrección] Un mal día en el aro ya no aconseja tirar menos desde ahí.
