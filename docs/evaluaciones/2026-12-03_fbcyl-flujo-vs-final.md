# FBCYL: el flujo en directo contra el documento final (#1176)

Medido con `python -m src.live_prep.fbcyl_recording_report` sobre las dos grabaciones completas que conserva el CI (artefactos del workflow *FBCYL live recorder*, 90 días): 25/11 (7298-39704-40098) y 28/11 (7298-39704-40285). Los movimientos se comparan **por contenido** (periodo, reloj, tipo, equipo, actor): `eventUuid` falta en ≈ 23 % de los movimientos del flujo (5.161 de 22.784 en la del 25/11).

| | 25/11 | 28/11 |
|---|---|---|
| Movimientos en el documento final | 541 | 485 |
| Del documento final que el flujo nunca mostró | **0** | **0** |
| Del flujo que el documento final no tiene | 0 | 2 (periodo 2, 1:16, dos movimientos de un mismo actor: corrección de la mesa) |
| Lecturas que retroceden (obsoletas, el motor las descarta) | 1 de 69 | 1 de 71 |
| Cambios de contenido del flujo | 70 | 71 |
| Entre cambios: mediana / p90 / máximo | 65 s / 120 s / 664 s | 56 s / 121 s / 599 s |

## Qué dice
- El flujo no pierde nada: al final del partido contiene todos los movimientos del documento final. Las diferencias son correcciones de la mesa que el documento final ya no recoge; el motor cierra con `update_fbcyl_final`, que las absorbe.
- Las lecturas que retroceden existen (una por partido) y el descarte por (periodo, nº de movimientos) las cubre.
- **El contenido del flujo cambia cada ≈ 1 min (mediana), con colas de 10 min**: el sondeo cada 10 s lee casi siempre el mismo cuerpo. Es la base de #1175: la edad honesta del dato es la del último cambio de contenido, no la del último sondeo correcto.
