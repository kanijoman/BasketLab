"""Four Factors rule: advise on the main lever when it costs enough points per 100 possessions, and say how many it has cost.

The model picks the factor (its value leans towards the season's), the message tells what has happened: the points the factor has cost against the rival so far, at least ``lever_min_cost_pts``
(#1447). A factor the season has against us and this game does not costs nothing and is not said.

It is said when the lever appears and again only if the lever changes or its deficit gets ``lever_step_pts100`` (5) points
per 100 worse than the worst already said, measured on the value without the shrinkage towards the season prior (issue
#241, R6). The rule remembers (``ctx.memory``) the last lever, how many times it has changed and the worst step said, so
nothing repeats by time and getting better and worse again says nothing new.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .advice_types import Advice, RuleContext
from .config import RuleConfig
from .four_factors import side_of

# lever -> (title, what we do in the staff's words, what to do about it); the numbers are OURS against the RIVAL'S in what has been played of the game (#566)
_LABELS = {
    "efg": ("Tiro", "Tiro: acertamos el {own} de nuestros tiros (los triples valen más) frente al {rival} del rival", "Mejorar la selección y la calidad del tiro."),
    "tov": ("Balón", "Balón: perdemos el {own} de nuestras posesiones frente al {rival} del rival", "Pérdidas: asegurar el balón."),
    "orb": ("Rebote ofensivo", "Rebote ofensivo: recuperamos el {own} de nuestros fallos de tiro frente al {rival} del rival", "Reforzar el rebote ofensivo."),
    "ftr": ("Tiros libres", "Tiros libres: lanzamos {own} tiros libres por tiro de campo frente a {rival} del rival", "Atacar el aro y forzar faltas."),
}


# lever -> (title, action) when the game loses its points in OUR DEFENCE (#586): the action is the defence's (feedback 0.5.2: «hay que meter defensa, no ataque»)
_DEFENCE_WORDS = {
    "efg": ("Defensa del tiro", "Defender mejor el tiro: puntear y cerrar el aro."),
    "tov": ("Presión", "Presionar para forzar pérdidas del rival."),
    "orb": ("Rebote defensivo", "Cerrar el rebote defensivo: bloquear antes de saltar."),
    "ftr": ("Faltas en defensa", "Defender sin faltas: sin saltar ni meter la mano."),
}


def lever_words(lever: str, side: Optional[str]) -> Tuple[str, str]:
    """(title, action) of a Four Factors lever for the side that loses its points: our attack (or no diagnosis), our defence, or both (the two actions)."""
    title, _template, action = _LABELS[lever]
    if side == "defence":
        return _DEFENCE_WORDS[lever]
    if side == "both":
        return title, f"{action} {_DEFENCE_WORDS[lever][1]}"
    return title, action


def _own_vs_rival(lever: str, result: Dict[str, Any]) -> Dict[str, str]:
    own, rival = result["factors_own"][lever], result["factors_rival"][lever]
    if lever == "ftr":
        return {"own": f"{own:.2f}", "rival": f"{rival:.2f}"}
    return {"own": f"{own:.0%}", "rival": f"{rival:.0%}"}


def _pct(value: float) -> str:
    return f"{value:.0%}"


def _ratio(value: float) -> str:
    return f"{value:.2f}"


# lever -> side -> (sentence, which numbers it quotes: (our game, expected of ours) or (the rival's game, expected of the rival)) (#586)
_SIDE_TEXT = {
    "efg": {"attack": ("acertamos el {game} de nuestros tiros y lo habitual del emparejamiento es el {expected}", _pct),
            "defence": ("el rival acierta el {game} y lo habitual contra nosotros es el {expected}", _pct)},
    "tov": {"attack": ("perdemos el {game} de nuestras posesiones y lo habitual es el {expected}", _pct),
            "defence": ("el rival pierde el {game} de las suyas y lo habitual contra nosotros es el {expected}", _pct)},
    "orb": {"attack": ("capturamos el {game} de nuestros fallos y lo habitual es el {expected}", _pct),
            "defence": ("el rival captura el {game} de sus fallos y lo habitual contra nosotros es el {expected}", _pct)},
    "ftr": {"attack": ("lanzamos {game} tiros libres por tiro de campo y lo habitual es {expected}", _ratio),
            "defence": ("el rival lanza {game} tiros libres por tiro de campo y lo habitual contra nosotros es {expected}", _ratio)},
}


def _side_sentence(lever: str, side: str, result: Dict[str, Any]) -> str:
    """`` Es sobre todo la defensa: el rival acierta el 75 % y lo habitual contra nosotros es el 50 %.`` (a diagnosis of what the game shows, not a forecast)."""
    if side == "both":
        return " Pesa en el ataque y en la defensa."
    template, fmt = _SIDE_TEXT[lever][side]
    sides = result["sides"][lever]
    game, expected = (result["factors_own"][lever], sides["expected_own"]) if side == "attack" else (result["factors_rival"][lever], sides["expected_rival"])
    return f" Es sobre todo {'el ataque' if side == 'attack' else 'la defensa'}: {template.format(game=fmt(game), expected=fmt(expected))}."


def _costly(result: Dict[str, Any], config: RuleConfig) -> List[str]:
    """The factors that cost points in the model and have cost them in the game, the main one first (never one the scoresheet does not write, #1440)."""
    weight = result["contributions"]
    return sorted((f for f in weight if weight[f] < 0 and result["pts100"][f] <= -config.ff_lever_min_pts100 and result["cost_pts"][f] >= config.lever_min_cost_pts), key=weight.get)


def _stable_lever(result: Dict[str, Any], ctx: RuleContext) -> Optional[str]:
    """The main lever, but the one already said stays while it still costs points and the new one is not clearly worse; None when nothing costs enough.

    Two factors with almost the same deficit swap places all the time; without this every swap would be a "new" lever.
    """
    costly, previous = _costly(result, ctx.config), (ctx.memory.get("lever") or {}).get("name")
    if previous in costly and result["pts100"][costly[0]] > result["pts100"][previous] - ctx.config.lever_step_pts100:
        return previous
    return costly[0] if costly else None


def four_factors_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    if ctx.model is None:
        return []
    result = ctx.model.evaluate(snap)
    lever = _stable_lever(result, ctx) if result and result["reliable"] else None
    if lever is None:
        return []
    template, cost = _LABELS[lever][1], result["cost_pts"][lever]
    raw = result["pts100_raw"][lever]
    step = int(max(0.0, -raw) // ctx.config.lever_step_pts100)
    memory = ctx.memory.setdefault("lever", {"name": None, "changes": 0, "step": -1})
    if memory["name"] == lever and step <= memory["step"]:
        return []        # the same lever, not worse than what was already said
    if "at" in memory and snap["elapsed"] - memory["at"] < ctx.config.ff_lever_gap_s:
        return []        # said too recently: the change waits (nothing is remembered, so it is said later if it still holds)
    if memory["name"] != lever:
        memory["changes"] += 1
    memory["name"], memory["step"], memory["at"] = lever, max(step, memory["step"] if memory["name"] == lever else -1), snap["elapsed"]
    side = side_of(result.get("sides"), lever)
    side_text = _side_sentence(lever, side, result) if side else ""
    action = lever_words(lever, side)[1]
    return [Advice(
        key=f"lever:{lever}:{memory['changes']}:{step}", id="four_factors_lever", severity="info", category="four_factors",
        message=f"{template.format(**_own_vs_rival(lever, result))}: nos ha costado unos {cost:.0f} puntos.{side_text} {action}",
        evidence={"lever": lever, "cost_pts": cost, "pts100": result["pts100"][lever], "pts100_raw": raw, "possessions": result["possessions"],
                  "factors_own": result["factors_own"], "factors_rival": result["factors_rival"],
                  "contributions": result["contributions"], **({"side": side} if side else {})},
    )]
