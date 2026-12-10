import json
import random
import shutil
import subprocess

import pytest

from repartition import validation
from repartition.config import Config, Group
from repartition.forms_gen import build_apps_script, build_guide, save_form_kit

WEIRD = 'L\'équipe "X" \\ Y'


def make_cfg(n=3, names=("Alpha", "Bêta", "Gamma", "Delta")):
    return Config(n_blocs=1, n_prefs=n, groups=[Group(x, 10) for x in names])


def balanced(src):
    stack, in_str, esc = [], None, False
    pairs = {")": "(", "}": "{", "]": "["}
    for ch in src:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in "\"'":
            in_str = ch
        elif ch in "({[":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return False
    return not stack and in_str is None


def test_key_calls_rows_groups():
    cfg = make_cfg()
    s = build_apps_script(cfg)
    for k in ("FormApp.create", "setCollectEmail(true)", "requireLimitOneResponsePerColumn",
              "setRequired(true)", "getPublishedUrl", "getEditUrl", "setRequireLogin(true)",
              "function creerFormulaire"):
        assert k in s
    for k in range(1, 4):
        assert json.dumps(f"Choix {k}") in s
    for g in cfg.group_names:
        assert json.dumps(g, ensure_ascii=False) in s
    assert "setRequireLogin" not in build_apps_script(cfg, require_login=False)


def test_escaping_and_balance():
    cfg = make_cfg(2, ("Alpha", WEIRD, "Z"))
    s = build_apps_script(cfg, form_title=WEIRD, description='a "b" \\ c\nd')
    assert json.dumps(WEIRD, ensure_ascii=False) in s
    assert balanced(s)


def test_differs():
    assert build_apps_script(make_cfg(2)) != build_apps_script(make_cfg(3))
    assert build_apps_script(make_cfg(2)) != build_apps_script(make_cfg(2, ("A", "B", "C")))


def test_guide_and_save(tmp_path):
    cfg = make_cfg(3)
    assert "3" in build_guide(cfg)
    paths = save_form_kit(tmp_path / "kit", cfg)
    assert [p.name for p in paths] == ["formulaire_google.gs", "guide_formulaire_google.md"]
    assert all(p.exists() for p in paths)
    assert "creerFormulaire" in paths[0].read_text(encoding="utf-8")


def test_roundtrip_validation(tmp_path):
    from openpyxl import Workbook
    cfg = make_cfg(3, ("Alpha", "Bêta", "Gamma", "Delta", "Eps"))
    rnd = random.Random(1)
    wb = Workbook()
    ws = wb.active
    ws.append(["Horodateur", "Adresse e-mail", "Numéro d'étudiant", "Nom", "Prénom"] +
              [f"Choix par ordre de préférences [Choix {k}]" for k in range(1, 4)])
    for i in range(5):
        ws.append([f"01/12/2026 10:0{i}:00", f"s{i}@x.ch", 2000 + i, f"Nom{i}", f"Pre{i}"] +
                  rnd.sample(cfg.group_names, 3))
    p = tmp_path / "rep.xlsx"
    wb.save(p)
    res = validation.validate(p, cfg)
    assert res.ok, res.issues
    assert len(res.students) == 5


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_node_syntax(tmp_path):
    f = tmp_path / "f.js"
    f.write_text(build_apps_script(make_cfg(2, ("Alpha", WEIRD, "Z"))), encoding="utf-8")
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
