# Racimos de avisos y quién entra (#1177)

Medido con el evaluador de reglas (`python -m src.live_prep.rule_evaluation --games-dir`, configuración base) sobre **LF Endesa (72 partidos) y Primera FEB (81)** de 2026/27, tomados de la etiqueta `archive-20261201T101130Z-a64927a` del archivo: 15.897 avisos en 824 bloques de 10 minutos de equipo-partido (19,3 por 10 min con las informativas; 9,2 críticas y de aviso). Dos competiciones, no las 14 de la evaluación de tiempos muertos (18–20 críticas y de aviso por 10 min): la cifra de hoy es más baja y no se ha investigado por qué (las reglas han cambiado desde el 10/11).

## Racimos
Racimo = avisos de **reglas distintas** de un mismo equipo y partido mostrados a ≤ 60 s del primero. Medido desde el primero y no encadenado: con ≈ 19 avisos por 10 min una cadena se traga el partido entero.

| | Avisos | En racimos | Racimos | Mayor |
|---|---|---|---|---|
| Todos | 15.897 | **94 %** | 3.651 | 21 |
| Críticos y de aviso | 7.556 | **81 %** | 1.802 | 18 |

Los que más se juntan (críticos y de aviso): `foul_trouble` con `team_fouls_bonus` (82), con `rival_hot_player` (47), con `win_flip` (38) y con `fatigue_high` (36); `rival_foul_pair` con `rival_foul_trouble` (29); `rival_hot_player` con `rival_player_zone` (29).

**Pesan**: 4 de cada 5 avisos que importan llegan acompañados de otro en menos de un minuto. La única agrupación actual es por volumen («+N avisos más» a partir de 6 pendientes). Abierta la issue de agrupar en una tarjeta.

## Quién entra
Al salir la jugadora avisada, ¿entró una de las propuestas (±10 s)?

| Regla | Salidas | Entró una propuesta |
|---|---|---|
| `fatigue_high` | 425 | **63 %** (268) |
| `foul_trouble` | 865 | **62 %** (538) |

Contra el 24 % y el 31 % de `four_factors_lever` y `rest_starters` (la comprobación que ya existía): cuando el staff saca a la jugadora, **el relevo propuesto es el que entra en 6 de cada 10 casos**. Las propuestas de relevo de estas dos reglas casan con lo que hace el staff; no hay nada que corregir en cómo se etiqueta.
