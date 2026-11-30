"""IN/OUT repository mixin."""

from typing import Dict, Iterable, List
from pymongo.errors import PyMongoError

from utils.collection_utils import is_fbcyl as _is_fbcyl
from ._inout_game_lookup import find_fbcyl_player, find_feb_team_id, player_minutes_played, team_participated


class InOutRepositoryMixin:
    """Mixin providing the per-player IN/OUT query."""

    def _find_feb_player_team_id(self, collection_name: str, player_id: str):
        """Team of a FEB player, from ONE game that has play-by-play and the player (iterating the cursor would exhaust it before the main loop)."""
        player_doc = self.connection.get_collection(collection_name).find_one(
            {
                "BOXSCORE.TEAM.PLAYER.id": player_id,
                "PLAYBYPLAY.LINES": {"$exists": True, "$ne": None},
            },
            {"BOXSCORE.TEAM.id": 1, "BOXSCORE.TEAM.PLAYER.id": 1},
        )
        return find_feb_team_id(player_doc, player_id)

    @staticmethod
    def _empty_in_out_totals() -> Dict:
        from src.pbp.onoff_stats import KEYS

        totals = {key: 0 for key in KEYS if key != 'seconds'}           # the counters of the replay (#1215), with minutes instead of seconds
        totals.update({'minutes': 0, 'games': 0})
        return totals

    @staticmethod
    def _add_in_out_game(total: Dict, game_side: Dict) -> None:
        for key in total:
            if key in game_side:
                total[key] += game_side[key]

    @staticmethod
    def _write_in_out_debug(player_id: str, debug_outputs: List[Dict]) -> None:
        """Save the debug outputs to a JSON file in the repository root."""
        try:
            import json, os
            debug_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), f"debug_inout_{player_id}.json")
            with open(debug_file, 'w', encoding='utf-8') as f:
                json.dump(debug_outputs, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def get_player_in_out_stats(self, collection_name: str, player_id: str, date_filter: Dict = None, debug: bool = False, progress_callback=None) -> Dict:
        """IN/OUT statistics of one player: ``{'in', 'out', 'player_id', 'player_team_id', 'games_analyzed'}``, or ``{}`` when the player is not found. The pass for all the
        players with only this one (#1215: one implementation); ``debug`` and ``progress_callback`` are kept for the callers and no longer used."""
        return self.get_players_in_out_stats(collection_name, [player_id], date_filter).get(player_id, {})

    def get_players_in_out_stats(self, collection_name: str, player_ids: Iterable[str], date_filter: Dict = None) -> Dict[str, Dict]:
        """``{player id: what get_player_in_out_stats gives for him}`` for several players in ONE pass over the games.

        The query of one player walks every game of the competition and builds an analyzer for each game of his team; for all the players of a competition that is players x games (23/11/2026: 10 games
        18 s, 30 games 134 s; a conference of 370 games took hours). Here each game is read once and its analyzer is shared by every player that needs it. Each player's result is exactly the one of
        the query for that player (``tests/test_inout_single_pass.py``): the same rules, the games in the same order, so the totals add up the same."""
        ids = list(dict.fromkeys(player_ids))
        if not self.connection.is_connected():
            return {player_id: {} for player_id in ids}
        try:
            from src.pbp.onoff_stats import game_onoff, inout_blocks

            is_fbcyl = _is_fbcyl(collection_name)
            runs: Dict[str, Dict] = {}
            for player_id in ids:
                player_team_id = None
                if not is_fbcyl:
                    player_team_id = self._find_feb_player_team_id(collection_name, player_id)
                    if not player_team_id:
                        continue                                                    # not found: an empty result, as the query of one player gives
                runs[player_id] = {'team': player_team_id, 'in': self._empty_in_out_totals(), 'out': self._empty_in_out_totals(), 'analyzed': 0, 'participated': 0}
            if runs:
                for game in self.get_games_with_playbyplay(collection_name, date_filter):          # lazy cursor: one document in memory at a time
                    onoff, failed = None, False
                    for player_id, run in runs.items():
                        if is_fbcyl:
                            identity = find_fbcyl_player(game, player_id)
                            if identity is None:
                                continue
                            pid_for_game, team_id_for_game = identity
                        else:
                            pid_for_game, team_id_for_game = player_id, run['team']
                        if player_minutes_played(game, pid_for_game, is_fbcyl) > 0.0:
                            run['participated'] += 1
                        if not team_participated(game, team_id_for_game, is_fbcyl):
                            continue
                        try:
                            if onoff is None and not failed:
                                try:
                                    onoff = game_onoff(game, is_fbcyl)              # once per game, shared by its players (#1215: the court model and the possessions of the engine)
                                except Exception:
                                    failed = True                                   # that game adds nothing
                                failed = failed or onoff is None
                            if onoff is None:
                                continue
                            game_stats = inout_blocks(onoff, str(pid_for_game), str(team_id_for_game))
                            self._add_in_out_game(run['in'], game_stats.get('in', {}))
                            self._add_in_out_game(run['out'], game_stats.get('out', {}))
                            run['analyzed'] += 1
                        except Exception:
                            continue
            out: Dict[str, Dict] = {}
            for player_id in ids:
                run = runs.get(player_id)
                if run is None:
                    out[player_id] = {}
                    continue
                run['in']['games'] = run['out']['games'] = run['participated']
                out[player_id] = {'in': run['in'], 'out': run['out'], 'player_id': player_id, 'player_team_id': run['team'], 'games_analyzed': run['analyzed']}
            return out
        except PyMongoError:
            return {player_id: {} for player_id in ids}
