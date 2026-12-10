"""Staff overrides of the Talent bio (#1027, phase 1, no accounts): ``decisions/bio.json`` of the external archive says, per person and field, the value, the reason and the source.

Case that raised it: a FEB roster says «Escolta», 176 cm for a centre. The decision of the staff beats EVERY source (FEB, linked external players, any season), is labelled in
``bio_from`` as ``staff`` and the file is sorted and has no timestamp, so repeating the run changes no byte.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.market.bio_decisions import dump_decisions, read_bio_decisions  # noqa: E402
from src.market.season_rows import attach_bio  # noqa: E402


def _row(person, team="10", league="feb"):
    return {"person_id": person, "team_id": team, "league": league, "name": "F. DEMBELE"}


def _roster(person, team="10", season="2026", **over):
    return {"person_id": person, "season": season, "team_id": team, "name": "FATOUMATA DEMBELE", "birth": "2004-05-06", "height": 176, "position": "Escolta",
            "nationality": "ESPAÑA", "formacion": True, "dorsal": 7, **over}


def _decision(person="feb:1", field="position", value="Pívot", reason="Es pívot (vídeo)", source="staff"):
    return {"person_id": person, "field": field, "value": value, "reason": reason, "source": source}


def _decided(*entries):
    return {"format": 1, "decisions": list(entries)}


def _write(tmp_path, document):
    (tmp_path / "decisions").mkdir(exist_ok=True)
    (tmp_path / "decisions" / "bio.json").write_text(json.dumps(document), encoding="utf-8")
    return tmp_path


class TestApply:
    def test_the_decision_beats_the_roster_and_says_so(self, tmp_path):
        decisions = read_bio_decisions(_write(tmp_path, _decided(_decision(), _decision(field="height", value=203))))
        (row,) = attach_bio([_row("feb:1")], [_roster("feb:1")], "2026", decisions=decisions)
        assert (row["position"], row["position_group"], row["height"]) == ("Pívot", "C", 203)
        assert row["bio_from"]["position"] == "staff" and row["bio_from"]["height"] == "staff"
        assert row["birth"] == "2004-05-06"                                   # what nobody decided keeps its source

    def test_the_decision_beats_a_taller_height_of_another_source(self, tmp_path):
        """The height rule is «the highest any source says»; a decision may LOWER it (a minibasket height that was wrong)."""
        decisions = read_bio_decisions(_write(tmp_path, _decided(_decision(field="height", value=190))))
        roster = [_roster("feb:1", season="2025", height=210), _roster("feb:1")]
        (row,) = attach_bio([_row("feb:1")], roster, "2026", decisions=decisions)
        assert row["height"] == 190

    def test_a_decision_on_a_feb_person_reaches_the_linked_fbcyl_row(self, tmp_path):
        decisions = read_bio_decisions(_write(tmp_path, _decided(_decision(person="feb:1"))))
        (row,) = attach_bio([_row("fbcyl:abc", league="fbcyl")], [_roster("feb:1")], "2026", linked={"fbcyl:abc": "feb:1"}, decisions=decisions)
        assert row["position"] == "Pívot" and row["bio_from"]["position"] == "staff"

    def test_birth_nationality_and_name_are_overridable_and_the_nationality_leads_the_list(self, tmp_path):
        document = _decided(_decision(field="birth", value="2003-01-02"), _decision(field="nationality", value="FRANCIA"), _decision(field="full_name", value="FATOUMATA DEMBELÉ"))
        (row,) = attach_bio([_row("feb:1")], [_roster("feb:1")], "2026", decisions=read_bio_decisions(_write(tmp_path, document)))
        assert (row["birth"], row["nationality"], row["full_name"]) == ("2003-01-02", "FRANCIA", "FATOUMATA DEMBELÉ")
        assert row["nationalities"][0] == "FRANCIA" and row["bio_conflict"] == []

    def test_no_decisions_changes_nothing(self):
        plain = attach_bio([_row("feb:1")], [_roster("feb:1")], "2026")
        assert attach_bio([_row("feb:1")], [_roster("feb:1")], "2026", decisions={}) == plain
        assert plain[0]["position"] == "Escolta" and "staff" not in plain[0]["bio_from"].values()

    def test_another_person_is_untouched(self, tmp_path):
        decisions = read_bio_decisions(_write(tmp_path, _decided(_decision(person="feb:2"))))
        (row,) = attach_bio([_row("feb:1")], [_roster("feb:1")], "2026", decisions=decisions)
        assert row["position"] == "Escolta"


class TestFile:
    def test_no_file_means_no_decisions(self, tmp_path):
        assert read_bio_decisions(tmp_path) == {} and read_bio_decisions(None) == {}

    @pytest.mark.parametrize("bad", [
        _decision(field="shoe_size"),                       # unknown field
        _decision(value=None),                              # no value
        _decision(reason=""),                               # the reason is mandatory: nobody remembers why in six months
        _decision(field="position", value="Banquillo"),     # not a canonical position
        _decision(field="height", value=20),                # out of the plausible range
        _decision(field="birth", value="06/05/2004"),       # not ISO
    ])
    def test_an_invalid_decision_fails_loudly_instead_of_being_skipped(self, tmp_path, bad):
        with pytest.raises(ValueError):
            read_bio_decisions(_write(tmp_path, _decided(bad)))

    def test_two_decisions_for_the_same_person_and_field_fail(self, tmp_path):
        with pytest.raises(ValueError):
            read_bio_decisions(_write(tmp_path, _decided(_decision(), _decision(value="Alero"))))

    def test_the_dump_is_sorted_without_timestamps_and_repeating_it_changes_no_byte(self, tmp_path):
        entries = [_decision(person="feb:2", field="height", value=190), _decision(person="feb:1", field="position"), _decision(person="feb:1", field="height", value=203)]
        first, second = dump_decisions(entries), dump_decisions(list(reversed(entries)))
        assert first == second
        assert [(d["person_id"], d["field"]) for d in json.loads(first)["decisions"]] == [("feb:1", "height"), ("feb:1", "position"), ("feb:2", "height")]
        assert first.endswith("\n") and "time" not in first


class TestStrictFile:
    @pytest.mark.parametrize("birth,valid", [("2004-02-29", True), ("2003-02-29", False), ("2004-02-31", False), ("2004-13-01", False), ("2004-04-30", True)])
    def test_the_birth_must_be_a_real_calendar_date(self, tmp_path, birth, valid):
        document = _decided(_decision(field="birth", value=birth))
        if valid:
            assert read_bio_decisions(_write(tmp_path, document))["feb:1"]["birth"]["value"] == birth
        else:
            with pytest.raises(ValueError):
                read_bio_decisions(_write(tmp_path, document))

    @pytest.mark.parametrize("document", [[], {"format": 1, "decisions": None}, {"format": 1, "decisions": {"a": 1}}, {"format": 1, "decisions": ["text"]}, "text"])
    def test_a_file_with_the_wrong_shape_is_a_value_error_not_a_traceback(self, tmp_path, document):
        with pytest.raises(ValueError):
            read_bio_decisions(_write(tmp_path, document))
