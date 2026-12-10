"""Tests directs des étapes de la validation (sans fichier)."""
import pandas as pd

from repartition.validation import (Student, _Answer, find_choice_columns, id_strategies,
                                    keep_one_answer_per_student, parse_prefs)

CANON = {"chirurgie": "Chirurgie", "pediatrie": "Pédiatrie", "orl": "ORL"}
COLS = ["Choix 1", "Choix 2", "Choix 3"]


def test_find_choice_columns_missing_and_extra():
    found, issues = find_choice_columns(["Nom", "Choix 1", "2ème choix", "Choix 4"], 3)
    assert found == {1: "Choix 1", 2: "2ème choix", 4: "Choix 4"}
    assert [i.severity for i in issues] == ["Erreur", "Avertissement"]
    assert "Choix 3" in issues[0].message and "Choix 4" in issues[1].message
    assert find_choice_columns(COLS, 3) == ({1: "Choix 1", 2: "Choix 2", 3: "Choix 3"}, [])


def test_id_strategies_order_and_fallback():
    ident = {"id": "Code", "nom": "Nom", "prenom": "Prénom", "email": "E-mail"}
    assert [v for v in id_strategies([], ident, []).values()] == [["Code"], ["Nom", "Prénom"], ["E-mail"]]
    assert id_strategies(["Qui", "Choix 1"], {}, ["Choix 1"]) == {"Colonne « Qui »": ["Qui"]}
    assert id_strategies(["Choix 1"], {}, ["Choix 1"]) == {}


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
    students, issues = keep_one_answer_per_student(answers, "Horodateur", ["Nom"])
    assert [(s.id, s.prefs) for s in students] == [("A", ["ORL"]), ("B", ["ORL"])]      # la plus récente, pas la dernière ligne
    assert len(issues) == 1 and issues[0].severity == "Avertissement" and "lignes 2, 4" in issues[0].message


def test_duplicate_student_without_timestamp_is_an_error_and_keeps_first():
    students, issues = keep_one_answer_per_student([_answer("A", 2, pref="ORL"), _answer("A", 3, pref="Chirurgie")],
                                                   None, ["Nom"])
    assert students[0].prefs == ["ORL"] and issues[0].severity == "Erreur"


def _person(sid, row, info, stamp=pd.NaT):
    return _Answer(Student(sid, info, ["ORL"]), stamp, row)


def test_homonyms_are_an_error_even_with_timestamps():
    # même « Nom Prénom », e-mails différents : deux personnes, pas une réponse corrigée
    t1, t2 = pd.Timestamp("2027-01-01"), pd.Timestamp("2027-01-02")
    answers = [_person("Martin Julie", 2, {"Nom": "Martin", "Prénom": "Julie", "E-mail": "julie.martin@x.ch"}, t1),
               _person("Martin Julie", 5, {"Nom": "Martin", "Prénom": "Julie", "E-mail": "j.martin2@x.ch"}, t2)]
    students, issues = keep_one_answer_per_student(answers, "Horodateur", ["Nom", "Prénom"])
    assert len(issues) == 1 and issues[0].severity == "Erreur"
    assert "Homonymes" in issues[0].message and "« E-mail »" in issues[0].message and "lignes 2, 5" in issues[0].message


def test_same_person_answering_twice_is_not_a_homonym():
    # même e-mail (casse et espaces différents) : c'est la même personne -> dernière réponse gardée
    t1, t2 = pd.Timestamp("2027-01-01"), pd.Timestamp("2027-01-02")
    answers = [_person("Martin Julie", 2, {"Nom": "Martin", "E-mail": "Julie.Martin@x.ch "}, t1),
               _person("Martin Julie", 5, {"Nom": "Martin", "E-mail": "julie.martin@x.ch"}, t2)]
    students, issues = keep_one_answer_per_student(answers, "Horodateur", ["Nom", "Prénom"])
    assert [i.severity for i in issues] == ["Avertissement"] and "Homonymes" not in issues[0].message


def test_homonyms_without_other_identity_column_cannot_be_told_apart():
    # aucune autre colonne : impossible de trancher ; le message invite à ajouter un ID ou un e-mail
    answers = [_person("Martin Julie", 2, {"Nom": "Martin", "Prénom": "Julie"}),
               _person("Martin Julie", 5, {"Nom": "Martin", "Prénom": "Julie"})]
    _, issues = keep_one_answer_per_student(answers, None, ["Nom", "Prénom"])
    assert issues[0].severity == "Erreur" and "homonymes" in issues[0].message
