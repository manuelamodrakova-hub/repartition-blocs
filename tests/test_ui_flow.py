"""Tests de l'interface en mode hors écran (Qt « offscreen »)."""
import os
import random
import time
import zipfile

import openpyxl
import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from repartition.config import Config, Group  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.state import AppState  # noqa: E402
from ui.style import QSS  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyleSheet(QSS)
    return app


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("REPARTITION_APPDATA", str(tmp_path / "appdata"))
    w = MainWindow(AppState(cfg=Config.example()))
    w.show()
    qapp.processEvents()
    yield w
    w.close()


def make_prefs_file(path, cfg, n=60, bad=False, seed=1):
    rnd = random.Random(seed)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nom", "Prénom"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
    for i in range(n):
        ws.append([f"Nom{i}", f"Prenom{i}"] + rnd.sample(cfg.group_names, cfg.n_prefs))
    if bad:
        ws.append(["Bad", "Row", "Chirugie"] + cfg.group_names[1:cfg.n_prefs])
    wb.save(path)


def wait_for(qapp, cond, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_config_page_defaults_and_blocking(win):
    p = win.pages["config"]
    assert p.next_btn.isEnabled() and not p.errors.isVisible()
    p.btn_multi.setChecked(True)
    p.spin_blocs.setValue(9)                       # plus de blocs que de préférences : permis (hors liste)
    assert p.next_btn.isEnabled()
    p.spin_blocs.setValue(2)
    assert p.next_btn.isEnabled()
    assert len(p._bloc_widgets) == 2               # les lignes de blocs suivent le nombre de blocs
    p.table.item(0, 0).setText("Locomoteur")       # doublon avec un autre groupe ?
    p.table.item(1, 0).setText("locomoteur")
    assert not p.next_btn.isEnabled() and "double" in p.errors.text()


def test_config_roundtrip_with_dates(win):
    p = win.pages["config"]
    p.btn_multi.setChecked(True)
    p.spin_blocs.setValue(2)
    p._bloc_widgets[0][0].setText("Rotation 1")
    from PySide6.QtCore import QDate
    p._bloc_widgets[0][1].setDate(QDate(2027, 2, 22))
    p._bloc_widgets[0][2].setDate(QDate(2027, 3, 19))
    cfg = p.read_cfg()
    assert cfg.n_blocs == 2 and cfg.bloc_labels[0] == "Rotation 1"
    assert cfg.bloc_starts[0] == "2027-02-22" and cfg.bloc_ends[1] == ""
    p.load_from_cfg(cfg)
    assert p.read_cfg().to_dict() == cfg.to_dict()


def test_navigation_and_branches(win):
    win.go("choice", leave="config")
    assert win.stack.currentWidget() is win.pages["choice"]
    win.pages["choice"].go_form.emit()
    assert win.stack.currentWidget() is win.pages["form"]
    win.pages["form"].back_requested.emit()
    win.pages["choice"].go_data.emit()
    assert win.stack.currentWidget() is win.pages["data"]
    assert not win.pages["data"].next_btn.isEnabled()


def test_form_page_generates_kit(win, tmp_path):
    win.go("form")
    pg = win.pages["form"]
    assert "creerFormulaire" in pg.script()
    paths = pg.save_kit(tmp_path)
    assert {p.name for p in paths} == {"formulaire_google.gs", "guide_formulaire_google.md"}
    assert pg.guide.toPlainText().strip()


def test_data_page_rejects_then_accepts(win, tmp_path):
    cfg = win.state.cfg
    win.go("data")
    dp = win.pages["data"]
    bad = tmp_path / "bad.xlsx"
    make_prefs_file(bad, cfg, bad=True)
    dp.load_file(str(bad))
    assert not dp.next_btn.isEnabled()
    assert "refusé" in dp.banner.text() and dp.issues.rowCount() >= 1
    assert "Groupe inconnu" in dp.issues.item(0, 3).text()
    good = tmp_path / "good.xlsx"
    make_prefs_file(good, cfg)
    dp.load_file(str(good))
    assert dp.next_btn.isEnabled() and "valide" in dp.banner.text()
    assert dp.preview.rowCount() == 8
    dp.load_file(str(tmp_path / "x.xls"))
    assert "Format non pris en charge" in dp.banner.text()


def test_data_page_missing_preference_columns(win, tmp_path):
    cfg = win.state.cfg
    p = tmp_path / "short.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nom", "Prénom", "Choix 1", "Choix 2"])
    ws.append(["A", "B", cfg.group_names[0], cfg.group_names[1]])
    wb.save(p)
    win.go("data")
    win.pages["data"].load_file(str(p))
    assert not win.pages["data"].next_btn.isEnabled()
    assert "Nombre de préférences incorrect" in win.pages["data"].issues.item(0, 3).text()


def test_priorities_page(win, tmp_path):
    cfg = win.state.cfg
    good = tmp_path / "g.xlsx"
    make_prefs_file(good, cfg, n=20)
    win.go("data")
    win.pages["data"].load_file(str(good))
    win.go("prio")
    pp = win.pages["prio"]
    assert pp.table.rowCount() == 0 and pp.weight.value() == 3.0       # défauts
    added, unknown = pp.add_ids(["Nom1 Prenom1", "Nom2 Prenom2", "Inconnu X", "Nom1 Prenom1"])
    assert added == 2 and unknown == ["Inconnu X"]
    pp.table.cellWidget(0, 1).setValue(5.0)
    pp.leave()
    assert win.state.priorities.weights == {"Nom1 Prenom1": 5.0, "Nom2 Prenom2": 3.0}


def test_full_flow_run_and_downloads(qapp, win, tmp_path):
    cfg = win.state.cfg
    win.pages["config"].btn_multi.setChecked(True)
    win.pages["config"].spin_blocs.setValue(2)
    win.go("choice", leave="config")
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=100)
    win.go("data")
    win.pages["data"].load_file(str(f))
    win.go("prio")
    win.pages["prio"].add_ids(["Nom3 Prenom3"])
    win.go("run", leave="prio")
    rp = win.pages["run"]
    assert "100 étudiants" in rp.summary.text() and rp.run_btn.isEnabled()
    rp.start()
    assert wait_for(qapp, lambda: win.state.run is not None)
    run = win.state.run
    assert run.result.ok and run.result.status == "Optimal"
    assert not rp.kpi_card.isHidden()
    assert wait_for(qapp, lambda: not rp.is_running())          # le fil d'exécution est libéré
    assert rp.run_btn.isEnabled() and rp.back_btn.isEnabled() and rp.next_btn.isEnabled()
    assert "terminée" in rp.result_banner.text()
    assert "Démarrage" in rp.logbox.toPlainText()
    xlsx, pdf, zp = tmp_path / "r.xlsx", tmp_path / "s.pdf", tmp_path / "z.zip"
    rp.save_excel(xlsx)
    rp.save_pdf(pdf)
    rp.save_zip(zp)
    assert openpyxl.load_workbook(xlsx).sheetnames == ["Vue étudiants", "Vue groupes-blocs"]
    assert pdf.read_bytes().startswith(b"%PDF")
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        assert "output/statistiques_et_resultats.pdf" in names and "code/reproduce.py" in names
        assert "input/prefs.xlsx" in names


def test_infeasible_run_shows_reason(qapp, win, tmp_path):
    cfg = win.state.cfg
    p = win.pages["config"]
    for r in range(p.table.rowCount()):
        p.table.item(r, 1).setData(2, 3)          # capacité de 3 partout -> 36 places
    win.go("choice", leave="config")
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=60)
    win.go("data")
    win.pages["data"].load_file(str(f))
    # capacité totale insuffisante : le fichier est refusé avec une explication
    assert not win.pages["data"].next_btn.isEnabled()
    assert any("Capacité totale insuffisante" in win.pages["data"].issues.item(r, 3).text()
               for r in range(win.pages["data"].issues.rowCount()))


def test_single_multi_toggle_and_restart(win):
    p = win.pages["config"]
    assert not p.multi and not p.spin_blocs.isVisible() and not p.blocs_box.isVisible()
    assert p.read_cfg().n_blocs == 1
    p.btn_multi.setChecked(True)
    assert p.spin_blocs.isVisible() and p.read_cfg().n_blocs == 2
    p.btn_single.setChecked(True)
    assert p.read_cfg().n_blocs == 1
    win.go("config")
    win.restart()
    assert win.stack.currentWidget() is p and p.table.rowCount() == 0 and not p.next_btn.isEnabled()
    p._example()
    assert p.table.rowCount() == 12 and p.next_btn.isEnabled()


def test_buttons_locked_while_running_and_close_is_deferred(qapp, win, tmp_path, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QMessageBox
    win.go("choice", leave="config")
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=40)
    win.go("data")
    win.pages["data"].load_file(str(f))
    win.go("run", leave="prio")
    rp = win.pages["run"]
    rp.start()
    assert rp.is_running()
    assert not rp.run_btn.isEnabled() and not rp.back_btn.isEnabled() and not rp.next_btn.isEnabled()
    rp.start()                                          # un second lancement est ignoré
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert not ev.isAccepted() and not rp.close_when_done   # fermeture refusée pendant le calcul
    assert wait_for(qapp, lambda: not rp.is_running())
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert ev.isAccepted()


def test_last_configuration_button(win, tmp_path):
    from ui.state import last_config_path
    p = win.pages["config"]
    p.on_enter()
    assert not p.btn_last.isEnabled()                   # rien de mémorisé
    p.edit_title.setText("Stages 2027")
    win.go("choice", leave="config")
    assert last_config_path().exists() and win.state.notice == ""
    p._reset()
    assert p.edit_title.text() != "Stages 2027"
    p.on_enter()
    assert p.btn_last.isEnabled()
    p._load_last()
    assert p.edit_title.text() == "Stages 2027"
