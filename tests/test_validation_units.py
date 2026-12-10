"""Tests directs des étapes de la validation (sans fichier)."""
import pandas as pd

from repartition.validation import (Student, _Answer, find_choice_columns, keep_one_answer_per_student,
                                    parse_prefs)

CANON = {"chirurgie": "Chirurgie", "pediatrie": "Pédiatrie", "orl": "ORL"}
COLS = ["Choix 1", "Choix 2", "Choix 3"]


def test_find_choice_columns_missing_and_extra():
    found, issues = find_choice_columns(["Nom", "Choix 1", "2ème choix", "Choix 4"], 3)
    assert found == {1: "Choix 1", 2: "2ème choix", 4: "Choix 4"}
    assert [i.severity for i in issues] == ["Erreur", "Avertissement"]
    assert "Choix 3" in issues[0].message and "Choix 4" in issues[1].message
    assert find_choice_columns(COLS, 3) == ({1: "Choix 1", 2: "Choix 2", 3: "Choix 3"}, [])


def test_parse_prefs_normalises_names():
    prefs, issues = parse_prefs(["  CHIRURGIE ", "pédiatrie", "Orl"], COLS, CANON, "S1", 2, False)
    assert prefs == ["Chirurgie", "Pédiatrie", "ORL"] and issues == []


def test_parse_prefs_reports_each_problem_with_its_column():
    prefs, issues = parse_prefs(["", "Pediatri", "ORL"], COLS, CANON, "S1", 7, False)
    assert prefs == ["", "", "ORL"]
    assert [(i.severity, i.row, i.column) for i in issues] == [("Erreur", 7, "Choix 1"), ("Erreur", 7, "Choix 2")]
    assert "Vouliez-vous dire « Pédiatrie »" in issues[1].message


def test_parse_prefs_duplicate_is_error_or_tolerated():
    prefs, issues = parse_prefs(["ORL", "ORL", "Chirurgie"], COLS, CANON, "S1", 3, False)
    assert issues[0].severity == "Erreur" and "Choix 1" in issues[0].message
    prefs, issues = parse_prefs(["ORL", "ORL", "Chirurgie"], COLS, CANON, "S1", 3, True)
    assert prefs == ["ORL", "", "Chirurgie"] and issues[0].severity == "Avertissement"


def _answer(sid, row, stamp=pd.NaT, pref="ORL"):
    return _Answer(Student(sid, {}, [pref]), stamp, row)


def test_duplicate_student_keeps_latest_answer_when_timestamped():
    t1, t2 = pd.Timestamp("2027-01-01"), pd.Timestamp("2027-01-02")
    answers = [_answer("A", 2, t2, "ORL"), _answer("B", 3, t1), _answer("A", 4, t1, "Chirurgie")]
    students, issues = keep_one_answer_per_student(answers, "Horodateur", "E-mail")
    assert [(s.id, s.prefs) for s in students] == [("A", ["ORL"]), ("B", ["ORL"])]      # la plus récente, pas la dernière ligne
    assert len(issues) == 1 and issues[0].severity == "Avertissement" and "lignes 2, 4" in issues[0].message
    assert issues[0].row == 2


def test_duplicate_student_without_timestamp_keeps_last_line_with_warning():
    students, issues = keep_one_answer_per_student([_answer("A", 2, pref="ORL"), _answer("A", 3, pref="Chirurgie")],
                                                   None, "E-mail")
    assert students[0].prefs == ["Chirurgie"] and [i.severity for i in issues] == ["Avertissement"]
    assert "la dernière du fichier" in issues[0].message


def test_unreadable_timestamps_fall_back_to_the_last_line():
    answers = [_answer("A", 2, pref="ORL"), _answer("A", 3, pref="Chirurgie")]       # horodatages illisibles (NaT)
    students, issues = keep_one_answer_per_student(answers, "Horodateur", "E-mail")
    assert students[0].prefs == ["Chirurgie"] and "la dernière du fichier" in issues[0].message
