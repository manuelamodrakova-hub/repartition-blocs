import json
import random
import subprocess
import sys
import zipfile

import openpyxl

from repartition import pipeline
from repartition.config import Config, Group, Priorities
from repartition.export_excel import build_excel
from repartition.repro_zip import build_zip
from repartition.validation import Student


def make_run(n=30, n_blocs=2, n_prefs=4, prio=("S0", "S1"), source=None):
    groups = [Group(f"Groupe {i}", 10) for i in range(5)]
    cfg = Config(n_blocs=n_blocs, n_prefs=n_prefs, groups=groups, cost_function="Rang au carré",
                 bloc_labels=["Rotation 1", ""], bloc_starts=["2027-02-22", ""], bloc_ends=["2027-03-19", ""])
    rnd = random.Random(7)
    studs = [Student(f"Nom{i} Prénom{i}", {"Nom": f"Nom{i}", "Prénom": f"Prénom{i}"},
                     rnd.sample(cfg.group_names, n_prefs)) for i in range(n)]
    studs[0] = Student("S0", {"Nom": "Nom0", "Prénom": "Prénom0"}, studs[0].prefs)
    studs[1] = Student("S1", {"Nom": "Nom1", "Prénom": "Prénom1"}, studs[1].prefs)
    run = pipeline.run(cfg, studs, Priorities(weights={k: 3.0 for k in prio}), source_file=source or "")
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
    assert len(seen) == 28 * 2 - 0 or len(seen) >= 28 * 2   # S0 et S1 sont nommés « S… »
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
        assert meta["priorities"]["weights"] == {"S0": 3.0, "S1": 3.0}
        import hashlib
        for line in zf.read("checksums.sha256").decode().splitlines():
            h, n = line.split("  ", 1)
            assert hashlib.sha256(zf.read(n)).hexdigest() == h


def test_reproduce_script_runs_and_matches(tmp_path):
    run = make_run()
    z = tmp_path / "repro.zip"
    build_zip(run, z)
    out = tmp_path / "unz"
    with zipfile.ZipFile(z) as zf:
        zf.extractall(out)
    proc = subprocess.run([sys.executable, str(out / "code" / "reproduce.py")], capture_output=True,
                          text=True, encoding="utf-8", cwd=str(out))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK : même valeur optimale" in proc.stdout
    assert (out / "output" / "affectations_reproduites.csv").exists()


def test_reproduce_detects_tampering(tmp_path):
    run = make_run()
    z = tmp_path / "repro.zip"
    build_zip(run, z)
    out = tmp_path / "unz"
    with zipfile.ZipFile(z) as zf:
        zf.extractall(out)
    cfgp = out / "config.json"
    meta = json.loads(cfgp.read_text(encoding="utf-8"))
    meta["result"]["objective"] += 5
    cfgp.write_text(json.dumps(meta), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(out / "code" / "reproduce.py")], capture_output=True,
                          text=True, encoding="utf-8", cwd=str(out))
    assert proc.returncode == 1 and "DIFFÉRENCE" in proc.stdout


def test_excel_never_contains_formulas(tmp_path):
    # un identifiant, une colonne d'identité ou un nom de groupe commençant par « = » reste du texte
    groups = [Group('=HYPERLINK("http://x","clic")', 5), Group("B", 5)]
    cfg = Config(n_blocs=1, n_prefs=2, groups=groups)
    studs = [Student("=1+1", {"Nom": "=cmd|' /C calc'!A0"}, cfg.group_names),
             Student("Normal", {"Nom": "Dupont"}, cfg.group_names[::-1])]
    run = pipeline.run(cfg, studs, Priorities(weights={"=1+1": 3.0}))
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
