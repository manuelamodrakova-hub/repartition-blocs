from datetime import datetime

import openpyxl
import pytest

from repartition.config import Config, Group
from repartition.validation import validate, write_template, choice_number, norm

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


H = ["Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"]


def test_valid_file(tmp_path):
    p = make_xlsx(tmp_path, H, [["Dupont", "Marie", "Chirurgie", "ORL", "Pédiatrie"],
                                ["Martin", "Luc", "ORL", "Chirurgie", "Médecine interne"]])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2 and not r.issues
    assert r.students[0].id == "Dupont Marie"
    assert r.students[0].prefs == ["Chirurgie", "ORL", "Pédiatrie"]
    assert r.students[0].info == {"Nom": "Dupont", "Prénom": "Marie"}


def test_case_accent_and_space_insensitive_group_names(tmp_path):
    p = make_xlsx(tmp_path, H, [["A", "B", "  chirurgie ", "PEDIATRIE", "medecine   interne"]])
    r = validate(p, CFG)
    assert r.ok
    assert r.students[0].prefs == ["Chirurgie", "Pédiatrie", "Médecine interne"]


def test_missing_choice_column_is_error(tmp_path):
    p = make_xlsx(tmp_path, ["Nom", "Prénom", "Choix 1", "Choix 2"], [["A", "B", "ORL", "Chirurgie"]])
    r = validate(p, CFG)
    assert not r.ok
    assert "Nombre de préférences incorrect" in r.errors[0].message and "Choix 3" in r.errors[0].message


def test_extra_choice_columns_warn_only(tmp_path):
    p = make_xlsx(tmp_path, H + ["Choix 4"], [["A", "B", "ORL", "Chirurgie", "Pédiatrie", "Médecine interne"]])
    r = validate(p, CFG)
    assert r.ok
    assert any("en trop" in w.message for w in r.warnings)
    assert len(r.students[0].prefs) == 3


def test_unknown_group_with_suggestion_and_row_number(tmp_path):
    p = make_xlsx(tmp_path, H, [["A", "B", "ORL", "Chirugie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok
    e = r.errors[0]
    assert e.row == 2 and e.column == "Choix 2"
    assert "Groupe inconnu" in e.message and "Vouliez-vous dire « Chirurgie »" in e.message


def test_empty_choice_is_error(tmp_path):
    p = make_xlsx(tmp_path, H, [["A", "B", "ORL", None, "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "Choix manquant" in r.errors[0].message


def test_duplicate_choice_rejected_by_default_and_tolerated_on_request(tmp_path):
    p = make_xlsx(tmp_path, H, [["A", "B", "ORL", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "Doublon" in r.errors[0].message
    r2 = validate(p, CFG, tolerate_duplicates=True)
    assert r2.ok
    assert r2.students[0].prefs == ["ORL", "", "Pédiatrie"]
    assert any("sera ignoré" in w.message for w in r2.warnings)


def test_duplicate_student_without_timestamp_is_error(tmp_path):
    p = make_xlsx(tmp_path, H, [["A", "B", "ORL", "Chirurgie", "Pédiatrie"],
                                ["A", "B", "Chirurgie", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "présent 2 fois" in r.errors[0].message


def test_duplicate_student_keeps_latest_with_timestamp(tmp_path):
    hdr = ["Horodateur", "Adresse e-mail", "Nom", "Prénom",
           "Choix par ordre de préférences [Choix 1]", "Choix par ordre de préférences [Choix 2]",
           "Choix par ordre de préférences [Choix 3]"]
    p = make_xlsx(tmp_path, hdr, [
        [datetime(2026, 10, 1), "a@x.ch", "A", "B", "ORL", "Chirurgie", "Pédiatrie"],
        [datetime(2026, 10, 5), "a@x.ch", "A", "B", "Chirurgie", "ORL", "Pédiatrie"],
        [datetime(2026, 10, 3), "c@x.ch", "C", "D", "ORL", "Chirurgie", "Pédiatrie"],
    ])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2
    by_id = {s.id: s for s in r.students}
    assert by_id["A B"].prefs[0] == "Chirurgie"                      # la réponse la plus récente
    assert any("conservée" in w.message for w in r.warnings)
    assert by_id["A B"].info["Adresse e-mail"] == "a@x.ch"


def test_missing_id_column(tmp_path):
    p = make_xlsx(tmp_path, ["Choix 1", "Choix 2", "Choix 3"], [["ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "identification" in r.errors[0].message


def test_id_column_has_priority_and_strategy_choice(tmp_path):
    p = make_xlsx(tmp_path, ["Code", "Nom", "Prénom"] + H[2:],
                  [["E1", "A", "B", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert r.students[0].id == "E1" and len(r.id_strategies) == 2
    r2 = validate(p, CFG, id_strategy=r.id_strategies[1])
    assert r2.students[0].id == "A B"


def test_capacity_too_small(tmp_path):
    small = Config(n_blocs=1, n_prefs=3, groups=[Group("Chirurgie", 1), Group("Pédiatrie", 1),
                                                 Group("Médecine interne", 1), Group("ORL", 0)])
    p = make_xlsx(tmp_path, H, [["A", "B", "ORL", "Chirurgie", "Pédiatrie"]] * 0 +
                  [[f"N{i}", "P", "ORL", "Chirurgie", "Pédiatrie"] for i in range(5)])
    r = validate(p, small)
    assert not r.ok and any("Capacité totale insuffisante" in e.message for e in r.errors)


def test_blank_rows_ignored_and_header_not_on_first_row(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Réponses du formulaire"])
    ws.append([])
    ws.append(H)
    ws.append(["A", "B", "ORL", "Chirurgie", "Pédiatrie"])
    ws.append([None] * 5)
    p = tmp_path / "x.xlsx"
    wb.save(p)
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 1
    assert r.students[0].id == "A B"


def test_csv_input(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("Nom;Prénom;Choix 1;Choix 2;Choix 3\nA;B;ORL;Chirurgie;Pédiatrie\n", encoding="utf-8")
    r = validate(p, CFG)
    assert r.ok and r.students[0].prefs[0] == "ORL"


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


def test_homonyms_block_the_import_and_another_identification_fixes_it(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Horodateur", "Nom", "Prénom", "E-mail", "Choix 1", "Choix 2", "Choix 3"])
    ws.append(["2027-01-01 10:00", "Martin", "Julie", "julie.martin@x.ch"] + CFG.group_names[:3])
    ws.append(["2027-01-02 10:00", "Martin", "Julie", "j.martin2@x.ch"] + CFG.group_names[:3][::-1])
    p = tmp_path / "h.xlsx"
    wb.save(p)
    res = validate(p, CFG)                                   # identification par défaut : Nom + Prénom
    assert not res.ok and any("Homonymes" in i.message for i in res.errors)
    by_mail = next(s for s in res.id_strategies if "E-mail" in s)
    res = validate(p, CFG, id_strategy=by_mail)
    assert res.ok and len(res.students) == 2
