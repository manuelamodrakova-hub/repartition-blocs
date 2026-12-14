from datetime import datetime

import openpyxl
import pytest

from repartition.config import Config, Group
from repartition.validation import DUPLICATE_CHOICE, validate, write_template, choice_number, is_id_header, norm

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
HID = ["Numéro d'étudiant", "Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"]


def test_valid_file_identified_by_name_when_no_student_number(tmp_path):
    p = make_xlsx(tmp_path, H, [["Dupont", "Marie", "Chirurgie", "ORL", "Pédiatrie"],
                                ["Martin", "Luc", "ORL", "Chirurgie", "Médecine interne"]])
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 2 and not r.errors
    assert len(r.warnings) == 1 and "homonymes" in r.warnings[0].message      # identification par le nom : avertie
    s = r.students[0]
    assert s.id == "Dupont Marie" and s.name == "Dupont Marie" and s.label == "Dupont Marie"
    assert s.prefs == ["Chirurgie", "ORL", "Pédiatrie"]
    assert s.info == {"Nom": "Dupont", "Prénom": "Marie"}


def test_student_number_is_the_identity_and_name_the_label(tmp_path):
    p = make_xlsx(tmp_path, HID, [["12345678", "Dupont", "Marie", "Chirurgie", "ORL", "Pédiatrie"],
                                  ["87654321", "Dupont", "Marie", "ORL", "Chirurgie", "Pédiatrie"]])   # homonymes
    r = validate(p, CFG)
    assert r.ok and not r.issues and [s.id for s in r.students] == ["12345678", "87654321"]
    assert r.students[0].label == "Dupont Marie (12345678)"
    assert len(r.id_strategies) == 2 and r.id_strategy.startswith("Colonne « Numéro")


@pytest.mark.parametrize("header", ["Numéro d'étudiant", "N° étudiant", "No etudiant", "ID étudiant", "Student ID",
                                    "Student number", "ID", "Code", "Matricule", "Identifiant",
                                    "numéro d'immatriculation", "Numéro étudiant (8 chiffres)"])
def test_student_number_headers_recognised(header):
    assert is_id_header(header)


@pytest.mark.parametrize("header", ["Nom", "Prénom", "Adresse e-mail", "Horodateur", "Choix 1", "Identité",
                                    "Commentaire"])
def test_other_headers_are_not_student_numbers(header):
    assert not is_id_header(header)


def test_email_never_identifies_students(tmp_path):
    p = make_xlsx(tmp_path, ["Adresse e-mail", "Choix 1", "Choix 2", "Choix 3"],
                  [["a@x.ch", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "identification" in r.errors[0].message and "Numéro d'étudiant" in r.errors[0].message
    p2 = make_xlsx(tmp_path, ["Adresse e-mail"] + HID, [["a@x.ch", "1", "A", "B", "ORL", "Chirurgie", "Pédiatrie"]])
    r2 = validate(p2, CFG)
    assert r2.ok and r2.students[0].id == "1" and r2.students[0].info["Adresse e-mail"] == "a@x.ch"
    assert all("e-mail" not in s for s in r2.id_strategies)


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
    assert not r.ok and "Doublon" in r.errors[0].message and r.errors[0].code == DUPLICATE_CHOICE
    r2 = validate(p, CFG, tolerate_duplicates=True)
    assert r2.ok
    assert r2.students[0].prefs == ["ORL", "", "Pédiatrie"]
    assert any("sera ignoré" in w.message and w.code == DUPLICATE_CHOICE for w in r2.warnings)


def test_duplicate_student_without_timestamp_is_error(tmp_path):
    p = make_xlsx(tmp_path, H, [["A", "B", "ORL", "Chirurgie", "Pédiatrie"],
                                ["A", "B", "Chirurgie", "ORL", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "présent 2 fois" in r.errors[0].message


def test_duplicate_student_with_invalid_timestamp_is_error(tmp_path):
    hdr = ["Horodateur", "Nom", "Prénom", "Choix 1", "Choix 2", "Choix 3"]
    p = make_xlsx(tmp_path, hdr, [
        ["hier", "A", "B", "ORL", "Chirurgie", "Pédiatrie"],
        [datetime(2026, 10, 5), "A", "B", "Chirurgie", "ORL", "Pédiatrie"],
        ["", "C", "D", "ORL", "Chirurgie", "Pédiatrie"],                 # seul : pas besoin d'horodatage
    ])
    r = validate(p, CFG)
    assert not r.ok and len(r.errors) == 1
    assert "illisible à la ligne 2" in r.errors[0].message and r.errors[0].column == "Horodateur"


def test_two_columns_for_the_same_choice_are_rejected(tmp_path):
    p = make_xlsx(tmp_path, ["Nom", "Prénom", "Choix 1", "Choix 1", "Choix 2", "Choix 3"],
                  [["A", "B", "ORL", "Chirurgie", "Pédiatrie", "ORL"]])
    r = validate(p, CFG)
    assert not r.ok and "Plusieurs colonnes désignent le choix 1" in r.errors[0].message
    assert not r.students                                                # les lignes ne sont pas lues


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


def test_only_a_name_column_is_not_enough(tmp_path):
    p = make_xlsx(tmp_path, ["Nom", "Choix 1", "Choix 2", "Choix 3"], [["Dupont", "ORL", "Chirurgie", "Pédiatrie"]])
    assert not validate(p, CFG).ok


def test_id_column_has_priority_and_strategy_choice(tmp_path):
    p = make_xlsx(tmp_path, ["Code", "Nom", "Prénom"] + H[2:],
                  [["E1", "A", "B", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert r.students[0].id == "E1" and len(r.id_strategies) == 2
    r2 = validate(p, CFG, id_strategy=r.id_strategies[1])
    assert r2.students[0].id == "A B"


def test_missing_student_number_is_an_error_naming_the_student(tmp_path):
    p = make_xlsx(tmp_path, HID, [[None, "Dupont", "Marie", "ORL", "Chirurgie", "Pédiatrie"]])
    r = validate(p, CFG)
    assert not r.ok and "manquant" in r.errors[0].message and "Dupont Marie" in r.errors[0].message


def test_capacity_too_small(tmp_path):
    small = Config(n_blocs=1, n_prefs=3, groups=[Group("Chirurgie", 1), Group("Pédiatrie", 1),
                                                 Group("Médecine interne", 1), Group("ORL", 0)])
    p = make_xlsx(tmp_path, H, [[f"N{i}", "P", "ORL", "Chirurgie", "Pédiatrie"] for i in range(5)])
    r = validate(p, small)
    assert not r.ok and any("Capacité totale insuffisante" in e.message for e in r.errors)


def test_blank_rows_are_ignored(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(H)
    ws.append(["A", "B", "ORL", "Chirurgie", "Pédiatrie"])
    ws.append([None] * 5)
    ws.append(["C", "D", "ORL", "Chirurgie", "Pédiatrie"])
    p = tmp_path / "x.xlsx"
    wb.save(p)
    r = validate(p, CFG)
    assert r.ok and [s.id for s in r.students] == ["A B", "C D"]


def test_header_must_be_on_the_first_row(tmp_path):
    # un titre au-dessus des en-têtes : le fichier est refusé avec le motif, pas deviné
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Réponses du formulaire"])
    ws.append(H)
    ws.append(["A", "B", "ORL", "Chirurgie", "Pédiatrie"])
    p = tmp_path / "x.xlsx"
    wb.save(p)
    r = validate(p, CFG)
    assert not r.ok and "première ligne" in r.errors[0].message and r.errors[0].row == 1


def test_only_the_first_sheet_is_read(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Préférences"
    ws.append(H)
    ws.append(["A", "B", "ORL", "Chirurgie", "Pédiatrie"])
    other = wb.create_sheet("Groupes autorisés")
    other.append(["Groupe", "Capacité"])
    p = tmp_path / "x.xlsx"
    wb.save(p)
    r = validate(p, CFG)
    assert r.ok and r.sheet == "Préférences"


def test_numeric_answers_and_numeric_student_numbers(tmp_path):
    # export de formulaire : les choix sont des numéros de groupe (entiers), un numéro de téléphone est présent
    cfg = Config(n_blocs=1, n_prefs=3, groups=[Group(str(i), 10) for i in range(1, 6)])
    hdr = ["Horodateur", "Numéro d'étudiant", "Nom", "Prénom ", "Numéro de téléphone", "Choix 1", "Choix 2", "Choix 3"]
    rows = [[datetime(2026, 11, 16, 12, 11), 20000001, "A", "B", "0790000000", 2, 5, 1],
            [datetime(2026, 11, 16, 12, 12), 20000002, "C", "D", "0791111111", 3, 1, 4]]
    r = validate(make_xlsx(tmp_path, hdr, rows), cfg)
    assert r.ok and r.choice_columns == ["Choix 1", "Choix 2", "Choix 3"]
    assert [s.id for s in r.students] == ["20000001", "20000002"] and r.students[0].prefs == ["2", "5", "1"]


def test_csv_input(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("Nom;Prénom;Choix 1;Choix 2;Choix 3\nA;B;ORL;Chirurgie;Pédiatrie\n", encoding="utf-8")
    r = validate(p, CFG)
    assert r.ok and r.students[0].prefs[0] == "ORL"


def test_normalised_csv_from_an_archive_is_readable(tmp_path):
    # le CSV « preferences_normalisees.csv » de l'archive : colonnes id, info_*, choix_k
    p = tmp_path / "preferences_normalisees.csv"
    p.write_text("id,info_Nom,info_Prénom,choix_1,choix_2,choix_3\n7,Dupont,Marie,ORL,Chirurgie,Pédiatrie\n",
                 encoding="utf-8")
    r = validate(p, CFG)
    assert r.ok and r.students[0].id == "7" and r.students[0].prefs == ["ORL", "Chirurgie", "Pédiatrie"]


def test_control_characters_are_removed_from_cells(tmp_path):
    p = tmp_path / "in.csv"
    p.write_text("Nom;Prénom;Choix 1;Choix 2;Choix 3\nDup\x01ont;Ma\x07rie;ORL;Chirurgie;Pédiatrie\n", encoding="utf-8")
    r = validate(p, CFG)
    assert r.ok and r.students[0].id == "Dupont Marie"


def test_unreadable_file(tmp_path):
    p = tmp_path / "bad.xlsx"
    p.write_text("not an excel file")
    r = validate(p, CFG)
    assert not r.ok and "Impossible de lire" in r.errors[0].message


def test_template_roundtrip(tmp_path):
    p = tmp_path / "tpl.xlsx"
    write_template(p, CFG)
    r = validate(p, CFG)
    assert r.ok and len(r.students) == 1 and r.students[0].id == "12345678"
    assert [c.value for c in openpyxl.load_workbook(p).active[1]][:3] == ["Numéro d'étudiant", "Nom", "Prénom"]


@pytest.mark.parametrize("h,n", [("Choix 1", 1), ("Choix par ordre de préférences [Choix 7]", 7),
                                 ("1er choix", 1), ("Préférence 3", 3), ("2", 2), ("Nom", None),
                                 ("Adresse e-mail", None), ("choix_4", 4)])
def test_choice_number(h, n):
    assert choice_number(h) == n


def test_norm():
    assert norm("  Médecine   Interne ") == "medecine interne"
