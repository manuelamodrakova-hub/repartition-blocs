from datetime import datetime

import openpyxl
import pytest

from repartition.config import Config, Group
from repartition.validation import validate, write_template, choice_number, norm, student_id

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


H = ["Adresse e-mail", "Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"]


def test_valid_file(tmp_path):
    p = make_xlsx(tmp_path, H, [["marie.dupont@x.ch", "Dupont", "Marie", "Chirurgie", "ORL", "Pédiatrie"],
                                ["luc.martin@x.ch", "Martin", "Luc", "ORL", "Chirurgie", "Médecine interne"]])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2 and not r.issues
    s = r.students[0]
    assert s.email == "marie.dupont@x.ch" and s.name == s.label == "Dupont Marie" and r.id_column == H[0]
    assert len(s.id) == 8 and s.id.isdigit() and s.id != r.students[1].id       # identifiant interne tiré de l'e-mail
    assert [x.id for x in validate(p, CFG).students] == [x.id for x in r.students]     # stable d'un chargement à l'autre
    assert r.students[0].prefs == ["Chirurgie", "ORL", "Pédiatrie"]
    assert r.students[0].info == {"Nom": "Dupont", "Prénom": "Marie", "Adresse e-mail": "marie.dupont@x.ch"}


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


def test_same_email_without_timestamp_keeps_last_line_with_warning(tmp_path):
    p = make_xlsx(tmp_path, H, [["a@x.ch", "A", "B", "ORL", "Chirurgie", "Pédiatrie"],
                                ["c@x.ch", "C", "D", "ORL", "Chirurgie", "Pédiatrie"],
                                [" A@X.ch", "A", "B", "Chirurgie", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert r.ok and [s.email for s in r.students] == [" A@X.ch".strip(), "c@x.ch"]
    assert r.students[0].prefs[0] == "Chirurgie"                       # la dernière ligne
    assert len(r.warnings) == 1 and r.warnings[0].row == 4
    assert "a répondu 2 fois (lignes 2, 4)" in r.warnings[0].message and "la dernière du fichier" in r.warnings[0].message


def test_same_email_keeps_latest_with_timestamp_even_if_name_changed(tmp_path):
    hdr = ["Horodateur", "Adresse e-mail", "Nom", "Prénom",
           "Choix par ordre de préférences [Choix 1]", "Choix par ordre de préférences [Choix 2]",
           "Choix par ordre de préférences [Choix 3]"]
    p = make_xlsx(tmp_path, hdr, [
        [datetime(2026, 10, 5), "a@x.ch", "A", "B", "Chirurgie", "ORL", "Pédiatrie"],     # nom corrigé, plus récent
        [datetime(2026, 10, 1), "a@x.ch", "A", "Bb", "ORL", "Chirurgie", "Pédiatrie"],
        [datetime(2026, 10, 3), "c@x.ch", "C", "D", "ORL", "Chirurgie", "Pédiatrie"],
    ])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2
    a = next(s for s in r.students if s.email == "a@x.ch")
    assert a.prefs[0] == "Chirurgie" and a.name == "A B"               # la plus récente, pas la dernière ligne
    assert len(r.warnings) == 1 and "la plus récente selon « Horodateur »" in r.warnings[0].message


def test_homonyms_are_two_students_without_any_notice(tmp_path):
    p = make_xlsx(tmp_path, H, [["julie.martin@x.ch", "Martin", "Julie", "ORL", "Chirurgie", "Pédiatrie"],
                                ["j.martin2@x.ch", "Martin", "Julie", "Chirurgie", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2 and not r.issues
    assert [s.label for s in r.students] == ["Martin Julie", "Martin Julie"]
    assert r.students[0].id != r.students[1].id


def test_missing_email_column(tmp_path):
    p = make_xlsx(tmp_path, ["Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"], [["A", "B", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "adresse e-mail introuvable" in r.errors[0].message


def test_missing_email_in_a_row(tmp_path):
    p = make_xlsx(tmp_path, H, [[None, "A", "B", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and r.errors[0].row == 2 and "Adresse e-mail manquante (A B)" in r.errors[0].message


def test_student_id_is_stable_unique_and_ignores_case():
    taken = {}
    a = student_id("Marie.Dupont@x.ch", taken)
    assert a == student_id(" marie.dupont@X.CH ", taken) == student_id("marie.dupont@x.ch", {})
    assert len(a) == 8 and a.isdigit() and a[0] != "0"
    assert student_id("marie.dupont@x.ch", {"autre": a}) != a          # collision : un autre identifiant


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
    assert r.students[0].email == "7"


def test_csv_input(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("E-mail;Nom;Prénom;Choix 1;Choix 2;Choix 3\na@x.ch;A;B;ORL;Chirurgie;Pédiatrie\n", encoding="utf-8")
    r = validate(p, CFG)
    assert r.ok and r.students[0].prefs[0] == "ORL" and r.students[0].email == "a@x.ch"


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
