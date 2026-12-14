import csv
import hashlib
import json
import random
import subprocess
import sys
import zipfile

import openpyxl
import pytest

from repartition import pipeline
from repartition.config import Config, Group, Priorities
from repartition.export_excel import build_excel
from repartition.repro_zip import build_zip, load_zip
from repartition.validation import Student


def make_run(n=30, n_blocs=2, n_prefs=4, prio=("S0", "S1"), source=None, seed=7):
    groups = [Group(f"Groupe {i}", 10) for i in range(5)]
    cfg = Config(n_blocs=n_blocs, n_prefs=n_prefs, groups=groups, cost_function="Rang au carré",
                 bloc_labels=["Rotation 1", ""], bloc_starts=["2027-02-22", ""], bloc_ends=["2027-03-19", ""])
    rnd = random.Random(seed)
    studs = [Student(f"Nom{i} Prénom{i}", {"Nom": f"Nom{i}", "Prénom": f"Prénom{i}"},
                     rnd.sample(cfg.group_names, n_prefs), name=f"Nom{i} Prénom{i}") for i in range(n)]
    studs[0] = Student("S0", {"Nom": "Nom0", "Prénom": "Prénom0"}, studs[0].prefs, name="Nom0 Prénom0")
    studs[1] = Student("S1", {"Nom": "Nom1", "Prénom": "Prénom1"}, studs[1].prefs, name="Nom1 Prénom1")
    run = pipeline.run(cfg, studs, Priorities(students=list(prio), guarantee_rank=2), source_file=source or "")
    assert run.result.ok
    return run


def test_excel_has_exactly_two_sheets_with_expected_content(tmp_path):
    run = make_run()
    p = tmp_path / "r.xlsx"
    build_excel(run, p)
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ["Vue étudiants", "Vue groupes-blocs"]
    ws = wb["Vue étudiants"]
    header = [c.value for c in ws[1]]
    assert header[0] == "Étudiant" and "Prioritaire" in header
    assert "Rotation 1 (22.02.2027 – 19.03.2027)" in header and "Bloc 2" in header
    assert ws.max_row == 1 + 30
    prio_col = header.index("Prioritaire") + 1
    assert ws.cell(2, prio_col).value == "Oui" and ws.cell(4, prio_col).value in (None, "")
    # chaque étudiant a deux groupes différents
    g1 = header.index("Rotation 1 (22.02.2027 – 19.03.2027)") + 1
    for r in range(2, ws.max_row + 1):
        assert ws.cell(r, g1).value != ws.cell(r, g1 + 2).value
    # vue groupes : tous les étudiants apparaissent une fois par bloc
    wg = wb["Vue groupes-blocs"]
    seen = [c.value for row in wg.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("Nom")]
    assert len(seen) >= 28 * 2   # S0 et S1 sont nommés « S… »
    titles = [c.value for row in wg.iter_rows(max_col=1) for c in row if c.value and str(c.value).startswith(("Rotation", "Bloc"))]
    assert titles == ["Rotation 1 (22.02.2027 – 19.03.2027)", "Bloc 2"]


def test_zip_contents_and_checksums(tmp_path):
    src = tmp_path / "preferences.xlsx"
    src.write_bytes(b"fake-excel")
    run = make_run(source=str(src))
    z = tmp_path / "repro.zip"
    names = build_zip(run, z, extra={"output/rapport.pdf": b"%PDF-fake"})
    with zipfile.ZipFile(z) as zf:
        assert sorted(zf.namelist()) == names
        for needed in ("config.json", "input/preferences.xlsx", "input/preferences_normalisees.csv",
                       "input/priorites.csv", "output/repartition.xlsx", "output/affectations.csv",
                       "output/journal_execution.txt", "output/rapport.pdf", "code/solver.py",
                       "code/reproduce.py", "code/requirements.txt", "README_REPRODUCTIBILITE.md",
                       "checksums.sha256"):
            assert needed in names, needed
        meta = json.loads(zf.read("config.json"))
        assert meta["config"]["n_blocs"] == 2 and meta["result"]["status"] == "Optimal"
        assert meta["priorities"] == {"students": ["S0", "S1"], "guarantee_rank": 2}
        assert meta["result"]["tie_break"] == "Optimal"
        assert zf.read("input/priorites.csv").decode().splitlines() == ["id", "S0", "S1"]
        assert zf.read("output/affectations.csv").decode().splitlines()[0] == "id,bloc,groupe,rang,prioritaire"
        assert "Départage déterministe : Optimal" in zf.read("README_REPRODUCTIBILITE.md").decode("utf-8")
        for line in zf.read("checksums.sha256").decode().splitlines():
            h, n = line.split("  ", 1)
            assert hashlib.sha256(zf.read(n)).hexdigest() == h


def _reproduce(tmp_path, run):
    z = tmp_path / "repro.zip"
    build_zip(run, z)
    out = tmp_path / "unz"
    with zipfile.ZipFile(z) as zf:
        zf.extractall(out)
    return out


def _run_script(out):
    return subprocess.run([sys.executable, str(out / "code" / "reproduce.py")], capture_output=True,
                          text=True, encoding="utf-8", cwd=str(out))


def test_reproduce_script_matches_objective_and_assignment(tmp_path):
    out = _reproduce(tmp_path, make_run())
    proc = _run_script(out)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK : même valeur optimale" in proc.stdout and "affectation identique" in proc.stdout
    assert (out / "output" / "affectations_reproduites.csv").exists()


def test_reproduce_detects_tampering(tmp_path):
    out = _reproduce(tmp_path, make_run())
    cfgp = out / "config.json"
    meta = json.loads(cfgp.read_text(encoding="utf-8"))
    meta["result"]["objective"] += 5
    cfgp.write_text(json.dumps(meta), encoding="utf-8")
    proc = _run_script(out)
    assert proc.returncode == 1 and "DIFFÉRENCE" in proc.stdout


def test_reproduce_reports_a_different_assignment_with_same_cost(tmp_path):
    out = _reproduce(tmp_path, make_run())
    aff = out / "output" / "affectations.csv"
    lines = aff.read_text(encoding="utf-8").splitlines()
    # on échange les groupes de deux lignes : même coût annoncé, affectation différente
    a, b = lines[1].split(","), lines[2].split(",")
    a[2], b[2] = b[2], a[2]
    lines[1], lines[2] = ",".join(a), ",".join(b)
    aff.write_text("\n".join(lines) + "\n", encoding="utf-8")
    proc = _run_script(out)
    assert proc.returncode == 3 and "diffèrent" in proc.stdout


def test_load_zip_restores_config_priorities_and_source(tmp_path):
    src = tmp_path / "preferences.xlsx"
    src.write_bytes(b"fake-excel")
    run = make_run(source=str(src))
    z = tmp_path / "repro.zip"
    build_zip(run, z)
    a = load_zip(z)
    assert a.cfg.to_dict() == run.cfg.to_dict() and a.priorities == run.priorities
    assert a.source_name == "preferences.xlsx" and a.source_bytes == b"fake-excel"
    # sans fichier source : le CSV normalisé en tient lieu
    a2 = load_zip(_zip_without_source(tmp_path, make_run()))
    assert a2.source_name == "preferences_normalisees.csv" and b"choix_1" in a2.source_bytes


def _zip_without_source(tmp_path, run):
    z = tmp_path / "nosrc.zip"
    build_zip(run, z)
    return z


def test_load_zip_rejects_invalid_archives(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"nope")
    with pytest.raises(ValueError, match="ZIP"):
        load_zip(bad)
    other = tmp_path / "other.zip"
    with zipfile.ZipFile(other, "w") as zf:
        zf.writestr("hello.txt", "x")
    with pytest.raises(ValueError, match="config.json"):
        load_zip(other)


@pytest.mark.parametrize("name", ["../evasion.csv", "C:/Users/x/evasion.csv", "/tmp/evasion.csv", "..",
                                  "sous/dossier.csv", "sous\\dossier.csv", "CON", "aux.csv", "com1.xlsx",
                                  "x.xlsx:flux"])
def test_load_zip_rejects_source_names_that_leave_the_folder(tmp_path, name):
    # le nom du fichier source vient de l'archive : il est réécrit sous le dossier de l'application, jamais ailleurs
    z = tmp_path / "crafted.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("config.json", json.dumps({"config": Config.example().to_dict(), "source_file": name}))
        zf.writestr(f"input/{name}", "x")
    with pytest.raises(ValueError, match="non autorisé"):
        load_zip(z)


def test_load_zip_rejects_oversized_entries_and_too_many_files(tmp_path):
    meta = {"config": Config.example().to_dict(), "source_file": "p.csv"}
    big = tmp_path / "big.zip"
    with zipfile.ZipFile(big, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("config.json", json.dumps(meta))
        zf.writestr("input/p.csv", b"0" * (51 * 1024 ** 2))             # 51 Mo de zéros : ~50 Ko compressés
    with pytest.raises(ValueError, match="volumineux"):
        load_zip(big)
    many = tmp_path / "many.zip"
    with zipfile.ZipFile(many, "w") as zf:
        zf.writestr("config.json", json.dumps(meta))
        for i in range(1001):
            zf.writestr(f"x/{i}", b"")
    with pytest.raises(ValueError, match="1000"):
        load_zip(many)


def test_zip_csv_neutralise_formulas_and_reproduce_strips_the_prefix(tmp_path):
    # un étudiant tape une formule dans le formulaire : les CSV de l'archive ne doivent pas l'exécuter dans un tableur
    groups = [Group("=HYPERLINK(\"http://x\",\"clic\")", 5), Group("B", 5)]
    cfg = Config(n_blocs=1, n_prefs=2, groups=groups)
    studs = [Student("=cmd|' /C calc'!A0", {"Nom": "+1+1"}, cfg.group_names),
             Student("-Dupont", {"Nom": "@SUM(1;2)"}, cfg.group_names[::-1]),
             Student("Normal", {"Nom": "Martin"}, cfg.group_names)]
    run = pipeline.run(cfg, studs, Priorities(students=["=cmd|' /C calc'!A0"], guarantee_rank=2))
    out = _reproduce(tmp_path, run)
    for name in ("input/preferences_normalisees.csv", "input/priorites.csv", "output/affectations.csv"):
        for line in (out / name).read_text(encoding="utf-8").splitlines()[1:]:
            for field in next(csv.reader([line])):
                assert not field or field[0] not in "=+-@\t\r", (name, field)
    norm_lines = (out / "input/preferences_normalisees.csv").read_text(encoding="utf-8").splitlines()
    assert norm_lines[1].startswith("'=cmd|' /C calc'!A0") or norm_lines[1].startswith("\"'=cmd|")
    proc = _run_script(out)                                                 # les identifiants sont restaurés
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_excel_never_contains_formulas(tmp_path):
    # un identifiant, une colonne d'identité ou un nom de groupe commençant par « = » reste du texte
    groups = [Group('=HYPERLINK("http://x","clic")', 5), Group("B", 5)]
    cfg = Config(n_blocs=1, n_prefs=2, groups=groups)
    studs = [Student("=1+1", {"Nom": "=cmd|' /C calc'!A0"}, cfg.group_names),
             Student("Normal", {"Nom": "Dupont"}, cfg.group_names[::-1])]
    run = pipeline.run(cfg, studs, Priorities(students=["=1+1"], guarantee_rank=2))
    p = tmp_path / "r.xlsx"
    build_excel(run, p)
    wb = openpyxl.load_workbook(p)                       # data_only=False : les formules seraient visibles
    cells = [c for ws in wb for row in ws.iter_rows() for c in row if c.value is not None]
    assert not [c.coordinate for c in cells if c.data_type == "f"]
    values = {c.value for c in cells}
    assert "=1+1" in values and "=cmd|' /C calc'!A0" in values and groups[0].name in values


def test_template_never_contains_formulas(tmp_path):
    from repartition.validation import write_template
    cfg = Config(n_blocs=1, n_prefs=2, groups=[Group("=A1", 5), Group("B", 5)])
    p = tmp_path / "t.xlsx"
    write_template(p, cfg)
    wb = openpyxl.load_workbook(p)
    assert not [c for ws in wb for row in ws.iter_rows() for c in row if c.data_type == "f"]
