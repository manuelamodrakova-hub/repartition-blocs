from datetime import datetime

import openpyxl
import pytest

from repartition.config import Config, Group
from repartition.validation import validate, write_template, choice_number, norm  # noqa: E501
from repartition.validation import is_id_header

CFG = Config(n_blocs=1, n_prefs=3, groups=[Group("Chirurgie", 10), Group("Pédiatrie", 10),
                                          Group("Médecine interne", 10), Group("ORL", 10)])


def make_xlsx(tmp_path, header, rows, name="in.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    p = tmp_path / name
    wb.save(p)
    return p


H = ["Numéro d'étudiant", "Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"]


def test_valid_file(tmp_path):
    p = make_xlsx(tmp_path, H, [["1001", "Dupont", "Marie", "Chirurgie", "ORL", "Pédiatrie"],
                                [1002, "Martin", "Luc", "ORL", "Chirurgie", "Médecine interne"]])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2 and not r.issues
    assert r.students[0].id == "1001" and r.students[0].name == "Dupont Marie" and r.id_column == H[0]
    assert r.students[0].label == "Dupont Marie (1001)" and r.students[1].id == "1002"     # nombre lu comme texte
    assert r.students[0].prefs == ["Chirurgie", "ORL", "Pédiatrie"]
    assert r.students[0].info == {"Nom": "Dupont", "Prénom": "Marie"}


def test_case_accent_and_space_insensitive_group_names(tmp_path):
    p = make_xlsx(tmp_path, H, [["1", "A", "B", "  chirurgie ", "PEDIATRIE", "medecine   interne"]])
    r = validate(p, CFG)
    assert r.ok
    assert r.students[0].prefs == ["Chirurgie", "Pédiatrie", "Médecine interne"]


def test_missing_choice_column_is_error(tmp_path):
    p = make_xlsx(tmp_path, H[:5], [["1", "A", "B", "ORL", "Chirurgie"]])
    r = validate(p, CFG)
    assert not r.ok
    assert "Nombre de préférences incorrect" in r.errors[0].message and "Choix 3" in r.errors[0].message


def test_extra_choice_columns_warn_only(tmp_path):
    p = make_xlsx(tmp_path, H + ["Choix 4"], [["1", "A", "B", "ORL", "Chirurgie", "Pédiatrie", "Médecine interne"]])
    r = validate(p, CFG)
    assert r.ok
    assert any("en trop" in w.message for w in r.warnings)
    assert len(r.students[0].prefs) == 3


def test_unknown_group_with_suggestion_and_row_number(tmp_path):
    p = make_xlsx(tmp_path, H, [["1", "A", "B", "ORL", "Chirugie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok
    e = r.errors[0]
    assert e.row == 2 and e.column == "Choix 2"
    assert "Groupe inconnu" in e.message and "Vouliez-vous dire « Chirurgie »" in e.message


def test_empty_choice_is_error(tmp_path):
    p = make_xlsx(tmp_path, H, [["1", "A", "B", "ORL", None, "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "Choix manquant" in r.errors[0].message


def test_duplicate_choice_rejected_by_default_and_tolerated_on_request(tmp_path):
    p = make_xlsx(tmp_path, H, [["1", "A", "B", "ORL", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "Doublon" in r.errors[0].message
    r2 = validate(p, CFG, tolerate_duplicates=True)
    assert r2.ok
    assert r2.students[0].prefs == ["ORL", "", "Pédiatrie"]
    assert any("sera ignoré" in w.message for w in r2.warnings)


def test_duplicate_student_without_timestamp_is_error(tmp_path):
    p = make_xlsx(tmp_path, H, [["1", "A", "B", "ORL", "Chirurgie", "Pédiatrie"],
                                ["1", "A", "B", "Chirurgie", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "présent 2 fois" in r.errors[0].message


def test_duplicate_student_keeps_latest_with_timestamp(tmp_path):
    hdr = ["Horodateur", "Adresse e-mail", "Numéro d'étudiant", "Nom", "Prénom",
           "Choix par ordre de préférences [Choix 1]", "Choix par ordre de préférences [Choix 2]",
           "Choix par ordre de préférences [Choix 3]"]
    p = make_xlsx(tmp_path, hdr, [
        [datetime(2026, 10, 1), "a@x.ch", 11, "A", "Bb", "ORL", "Chirurgie", "Pédiatrie"],
        [datetime(2026, 10, 5), "a@x.ch", 11, "A", "B", "Chirurgie", "ORL", "Pédiatrie"],     # nom corrigé
        [datetime(2026, 10, 3), "c@x.ch", 12, "C", "D", "ORL", "Chirurgie", "Pédiatrie"],
    ])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2
    by_id = {s.id: s for s in r.students}
    assert by_id["11"].prefs[0] == "Chirurgie" and by_id["11"].name == "A B"   # la réponse la plus récente
    assert any("conservée" in w.message and "A Bb / A B" in w.message for w in r.warnings)
    assert by_id["11"].info["Adresse e-mail"] == "a@x.ch"


def test_missing_id_column(tmp_path):
    p = make_xlsx(tmp_path, ["Choix 1", "Choix 2", "Choix 3"], [["ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "Impossible d'identifier les étudiants" in r.errors[0].message


NH = ["Horodateur", "Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"]
PREFS = ["ORL", "Chirurgie", "Pédiatrie"]


def test_without_number_column_numbers_are_generated(tmp_path):
    p = make_xlsx(tmp_path, NH[1:], [["Dupont", "Marie"] + PREFS, ["Martin", "Luc"] + PREFS, ["Roy", "Anne"] + PREFS])
    r = validate(p, CFG)
    assert r.ok and r.generated_ids and r.id_column == ""
    ids = [s.id for s in r.students]
    assert len(set(ids)) == 3 and all(len(i) == 8 and i.isdigit() and i[0] != "0" for i in ids)
    assert [s.name for s in r.students] == ["Dupont Marie", "Martin Luc", "Roy Anne"]
    assert len(r.warnings) == 1 and "numéro à 8 chiffres a été généré" in r.warnings[0].message
    assert [s.id for s in validate(p, CFG).students] == ids          # stables : les priorités restent valables


def test_generated_numbers_same_name_is_a_duplicate_answer(tmp_path):
    rows = [[datetime(2026, 10, 1), "Dupont", "Marie"] + PREFS, [datetime(2026, 10, 5), "DUPONT", " marie"] + PREFS[::-1]]
    r = validate(make_xlsx(tmp_path, NH, rows), CFG)
    assert r.ok and len(r.students) == 1 and r.students[0].prefs == PREFS[::-1]
    assert any("Étudiant « Dupont Marie » présent 2 fois" in w.message and "conservée" in w.message for w in r.warnings)
    r = validate(make_xlsx(tmp_path, NH[1:], [x[1:] for x in rows], name="nostamp.xlsx"), CFG)
    assert not r.ok and "présent 2 fois" in r.errors[0].message   # sans horodatage : impossible de choisir


def test_generated_numbers_flag_similar_names(tmp_path):
    rows = [["Dupont", "Marie"] + PREFS, ["Dupond", "Marie"] + PREFS, ["Marie", "Dupont-"] + PREFS, ["Roy", "Anne"] + PREFS]
    r = validate(make_xlsx(tmp_path, NH[1:], rows), CFG)
    close = [w.message for w in r.warnings if "Noms très proches" in w.message]
    assert r.ok and len(r.students) == 4 and len(close) == 3 and not any("Roy" in m for m in close)


def test_generated_numbers_still_check_preferences(tmp_path):
    rows = [["Dupont", "Marie", "ORL", None, "Pédiatrie"], ["Roy", "Anne", "ORL", "ORL", "Pédiatrie"],
            [None, None] + PREFS]
    r = validate(make_xlsx(tmp_path, NH[1:], rows), CFG)
    msgs = [e.message for e in r.errors]
    assert not r.ok and "Choix manquant (Dupont Marie)." in msgs and any("Doublon" in m for m in msgs)
    assert "Nom de l'étudiant manquant." in msgs


def test_generated_number_collisions_are_resolved():
    from repartition import validation
    taken = {"x": validation.generated_id("Dupont Marie", {})}       # numéro déjà pris par un autre
    assert validation.generated_id("Dupont Marie", taken) != taken["x"]


def test_missing_student_number_in_a_row(tmp_path):
    p = make_xlsx(tmp_path, H, [[None, "A", "B", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and r.errors[0].row == 2 and "Numéro d'étudiant manquant (A B)" in r.errors[0].message


@pytest.mark.parametrize("h,ok", [("Numéro d'étudiant", True), ("N° étudiant", True), ("ID", True), ("Matricule", True),
                                  ("Student ID", True), ("No étudiant", True), ("Numéro de matricule", True),
                                  ("Nom", False), ("Nom de l'étudiant", False), ("Adresse e-mail", False),
                                  ("Choix 1", False), ("Horodateur", False)])
def test_is_id_header(h, ok):
    assert is_id_header(h) is ok


def test_capacity_too_small(tmp_path):
    small = Config(n_blocs=1, n_prefs=3, groups=[Group("Chirurgie", 1), Group("Pédiatrie", 1),
                                                 Group("Médecine interne", 1), Group("ORL", 0)])
    p = make_xlsx(tmp_path, H, [["1", "A", "B", "ORL", "Chirurgie", "Pédiatrie"]] * 0 +
                  [[i, f"N{i}", "P", "ORL", "Chirurgie", "Pédiatrie"] for i in range(5)])
    r = validate(p, small)
    assert not r.ok and any("Capacité totale insuffisante" in e.message for e in r.errors)


def test_blank_rows_ignored_and_header_not_on_first_row(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Réponses du formulaire"])
    ws.append([])
    ws.append(H)
    ws.append(["7", "A", "B", "ORL", "Chirurgie", "Pédiatrie"])
    ws.append([None] * 6)
    p = tmp_path / "x.xlsx"
    wb.save(p)
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 1
    assert r.students[0].id == "7"


def test_csv_input(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("N° étudiant;Nom;Prénom;Choix 1;Choix 2;Choix 3\n0042;A;B;ORL;Chirurgie;Pédiatrie\n", encoding="utf-8")
    r = validate(p, CFG)
    assert r.ok and r.students[0].prefs[0] == "ORL" and r.students[0].id == "0042"     # zéros conservés


def test_unreadable_file(tmp_path):
    p = tmp_path / "bad.xlsx"
    p.write_text("not an excel file")
    r = validate(p, CFG)
    assert not r.ok and "Impossible de lire" in r.errors[0].message


def test_template_roundtrip(tmp_path):
    p = tmp_path / "tpl.xlsx"
    write_template(p, CFG)
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 1


@pytest.mark.parametrize("h,n", [("Choix 1", 1), ("Choix par ordre de préférences [Choix 7]", 7),
                                 ("1er choix", 1), ("Préférence 3", 3), ("2", 2), ("Nom", None),
                                 ("Adresse e-mail", None)])
def test_choice_number(h, n):
    assert choice_number(h) == n


def test_norm():
    assert norm("  Médecine   Interne ") == "medecine interne"


def test_homonyms_are_two_students_and_are_reported(tmp_path):
    p = make_xlsx(tmp_path, H, [["1001", "Martin", "Julie", "ORL", "Chirurgie", "Pédiatrie"],
                                ["1002", "martin", "JULIE", "Chirurgie", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert r.ok and [s.id for s in r.students] == ["1001", "1002"]
    assert [s.label for s in r.students] == ["Martin Julie (1001)", "martin JULIE (1002)"]
    assert len(r.warnings) == 1 and "Homonymes" in r.warnings[0].message and "1001, 1002" in r.warnings[0].message


def test_student_number_format_rule_is_pluggable(tmp_path, monkeypatch):
    import re
    from repartition import validation
    rows = [["12345678", "A", "B", "ORL", "Chirurgie", "Pédiatrie"], ["12A4", "C", "D", "ORL", "Chirurgie", "Pédiatrie"]]
    p = make_xlsx(tmp_path, H, rows)
    assert validate(p, CFG).ok                                # par défaut : aucun contrôle de format
    monkeypatch.setattr(validation, "check_student_id",
                        lambda sid: None if re.fullmatch(r"\d{8}", sid) else "8 chiffres attendus")
    r = validate(p, CFG)
    assert not r.ok and len(r.errors) == 1 and r.errors[0].row == 3
    assert r.errors[0].message == "Numéro d'étudiant « 12A4 » invalide (C D) : 8 chiffres attendus."
