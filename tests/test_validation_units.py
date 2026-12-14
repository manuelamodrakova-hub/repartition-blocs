"""Tests directs des étapes de la validation (sans fichier)."""
import pandas as pd

from repartition.validation import (Student, _Answer, detect_identity, find_choice_columns, id_strategies,
                                    keep_one_answer_per_student, parse_prefs)

CANON = {"chirurgie": "Chirurgie", "pediatrie": "Pédiatrie", "orl": "ORL"}
COLS = ["Choix 1", "Choix 2", "Choix 3"]


def test_find_choice_columns_missing_and_extra():
    found, issues = find_choice_columns(["Nom", "Choix 1", "2ème choix", "Choix 4"], 3)
    assert found == {1: "Choix 1", 2: "2ème choix", 4: "Choix 4"}
    assert [i.severity for i in issues] == ["Erreur", "Avertissement"]
    assert "Choix 3" in issues[0].message and "Choix 4" in issues[1].message
    assert find_choice_columns(COLS, 3) == ({1: "Choix 1", 2: "Choix 2", 3: "Choix 3"}, [])


def test_find_choice_columns_rejects_two_columns_for_the_same_rank():
    found, issues = find_choice_columns(["Choix 1", "1er choix", "Choix 2", "Choix 3", "Choix 4", "Choix 4"], 3)
    assert found == {1: "Choix 1", 2: "Choix 2", 3: "Choix 3", 4: "Choix 4"}
    assert [i.severity for i in issues] == ["Erreur", "Avertissement"]     # le choix 4 en double n'est qu'en trop
    assert "choix 1" in issues[0].message and "« Choix 1 », « 1er choix »" in issues[0].message


def test_detect_identity_columns():
    ident = detect_identity(["Horodateur", "Adresse e-mail", "Numéro d'étudiant", "Nom", "Prénom", "Choix 1"])
    assert ident == {"id": "Numéro d'étudiant", "nom": "Nom", "prenom": "Prénom", "email": "Adresse e-mail",
                     "time": "Horodateur"}


def test_id_strategies_order_without_email():
    ident = {"id": "Code", "nom": "Nom", "prenom": "Prénom", "email": "E-mail"}
    assert list(id_strategies(ident).values()) == [["Code"], ["Nom", "Prénom"]]
    assert id_strategies({"email": "E-mail"}) == {}
    assert id_strategies({"nom": "Nom"}) == {}                        # Nom sans Prénom : insuffisant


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
    assert issues[0].severity == "Erreur" and "Choix 1" in issues[0].message and issues[0].code == "doublon"
    prefs, issues = parse_prefs(["ORL", "ORL", "Chirurgie"], COLS, CANON, "S1", 3, True)
    assert prefs == ["ORL", "", "Chirurgie"] and issues[0].severity == "Avertissement"


def test_student_label():
    assert Student("12", {}, [], name="Dupont Marie").label == "Dupont Marie (12)"
    assert Student("Dupont Marie", {}, [], name="Dupont Marie").label == "Dupont Marie"
    assert Student("12", {}, []).label == "12"


def _answer(sid, row, stamp=pd.NaT, pref="ORL"):
    return _Answer(Student(sid, {}, [pref]), stamp, row)


def test_duplicate_student_keeps_latest_answer_when_timestamped():
    t1, t2 = pd.Timestamp("2027-01-01"), pd.Timestamp("2027-01-02")
    answers = [_answer("A", 2, t2, "ORL"), _answer("B", 3, t1), _answer("A", 4, t1, "Chirurgie")]
    students, issues = keep_one_answer_per_student(answers, "Horodateur", ["Nom"])
    assert [(s.id, s.prefs) for s in students] == [("A", ["ORL"]), ("B", ["ORL"])]      # la plus récente, pas la dernière ligne
    assert len(issues) == 1 and issues[0].severity == "Avertissement" and "lignes 2, 4" in issues[0].message


def test_duplicate_student_with_unreadable_timestamp_is_an_error():
    t1 = pd.Timestamp("2027-01-01")
    answers = [_answer("A", 2, t1), _answer("A", 3), _answer("B", 4), _answer("B", 5, t1), _answer("C", 6)]
    students, issues = keep_one_answer_per_student(answers, "Horodateur", ["Nom"])
    assert [s.id for s in students] == ["A", "B", "C"]                   # C seul : son horodatage vide n'importe pas
    assert [(i.severity, i.row, i.column) for i in issues] == [("Erreur", 3, "Horodateur"), ("Erreur", 4, "Horodateur")]
    assert "à la ligne 3" in issues[0].message


def test_duplicate_student_without_timestamp_is_an_error_and_keeps_first():
    students, issues = keep_one_answer_per_student([_answer("A", 2, pref="ORL"), _answer("A", 3, pref="Chirurgie")],
                                                   None, ["Nom"])
    assert students[0].prefs == ["ORL"] and issues[0].severity == "Erreur"
