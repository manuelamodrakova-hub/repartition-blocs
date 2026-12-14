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

from repartition.config import Config, Group, Priorities  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.state import AppState  # noqa: E402
from ui.style import QSS  # noqa: E402

ID = "Numéro d'étudiant"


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
    w = MainWindow(AppState())
    w.show()
    qapp.processEvents()
    w.begin(Config.example())                 # comme « Nouvelle répartition » + bouton « Exemple »
    yield w
    w.close()


def make_prefs_file(path, cfg, n=60, bad=False, seed=1, duplicate=False):
    rnd = random.Random(seed)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([ID, "Nom", "Prénom"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
    for i in range(n):
        ws.append([f"{1000 + i}", f"Nom{i}", f"Prenom{i}"] + rnd.sample(cfg.group_names, cfg.n_prefs))
    if bad:
        ws.append(["9998", "Bad", "Row", "Chirugie"] + cfg.group_names[1:cfg.n_prefs])
    if duplicate:
        ws.append(["9999", "Dup", "Licate", cfg.group_names[0], cfg.group_names[0]] + cfg.group_names[2:cfg.n_prefs])
    wb.save(path)


def wait_for(qapp, cond, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def load_and_run(qapp, win, tmp_path, n=100, prio=()):
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=n)
    win.go("data")
    win.pages["data"].load_file(str(f))
    win.go("run")
    rp = win.pages["run"]
    if prio:
        rp.prio_panel.add_texts(list(prio))
    rp.start()
    assert wait_for(qapp, lambda: not rp.is_running())
    return rp


# ---------------------------------------------------------------------------------------- accueil
def test_start_page_is_first_and_hides_steps(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("REPARTITION_APPDATA", str(tmp_path / "appdata"))
    w = MainWindow(AppState())
    w.show()
    qapp.processEvents()
    assert w.stack.currentWidget() is w.pages["start"] and not w.steps.isVisible()
    assert not w.pages["start"].btn_last.isEnabled()                 # rien de mémorisé
    w.pages["start"].start_new.emit()
    assert w.stack.currentWidget() is w.pages["config"] and w.steps.isVisible()
    assert w.pages["config"].table.rowCount() == 0 and not w.pages["config"].next_btn.isEnabled()
    w.close()


def test_last_configuration_from_start_page(win):
    p = win.pages["config"]
    p.edit_title.setText("Stages 2027")
    win.go("data", leave="config")
    assert win.state.notice == ""
    win.restart()
    assert win.stack.currentWidget() is win.pages["start"]
    sp = win.pages["start"]
    assert sp.btn_last.isEnabled() and "Stages 2027" in sp.last_hint.text()
    sp._last()
    assert win.stack.currentWidget() is p and p.edit_title.text() == "Stages 2027"


def test_presets_listed_used_and_deleted(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from ui.state import list_presets, save_preset
    cfg = win.pages["config"].read_cfg()
    cfg.title = "Préréglage test"
    assert save_preset("Hiver 2027", cfg) == "Hiver 2027"
    assert list_presets() == ["Hiver 2027"]
    win.restart()
    sp = win.pages["start"]
    assert sp.presets.count() == 1 and sp.btn_use.isEnabled()
    sp._use_preset()
    assert win.stack.currentWidget() is win.pages["config"]
    assert win.pages["config"].edit_title.text() == "Préréglage test"
    win.restart()
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    sp._delete_preset()
    assert list_presets() == [] and not sp.btn_use.isEnabled()


def test_save_preset_from_config_page(win, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    from ui.state import list_presets
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Mon/réglage", True))
    win.pages["config"]._save_preset()
    assert list_presets() == ["Mon_réglage"] and "enregistré" in win.pages["config"].saved.text()


# ---------------------------------------------------------------------------------------- configuration
def test_config_page_defaults_and_blocking(win):
    p = win.pages["config"]
    assert p.next_btn.isEnabled() and not p.errors.isVisible()
    p.chk_multi.setChecked(True)
    p.spin_blocs.setValue(9)                       # plus de blocs que de préférences : permis (hors liste)
    assert p.next_btn.isEnabled()
    p.spin_blocs.setValue(2)
    assert p.next_btn.isEnabled()
    assert len(p._bloc_widgets) == 2               # les lignes de blocs suivent le nombre de blocs
    p.table.item(0, 0).setText("Locomoteur")       # doublon avec un autre groupe ?
    p.table.item(1, 0).setText("locomoteur")
    assert not p.next_btn.isEnabled() and "double" in p.errors.text()


def test_advanced_options_hidden_by_default(win):
    p = win.pages["config"]
    assert not p.advanced.expanded and not p.blocs_box.isVisible() and not p.multi
    assert p.read_cfg().n_blocs == 1
    p.advanced.set_expanded(True)
    p.chk_multi.setChecked(True)
    assert p.blocs_box.isVisible() and p.read_cfg().n_blocs == 2
    p.chk_multi.setChecked(False)
    assert p.read_cfg().n_blocs == 1
    cfg = Config.example()
    cfg.n_blocs = 3
    p.load_from_cfg(cfg)
    assert p.advanced.expanded and p.multi and p.spin_blocs.value() == 3     # une config multi-blocs s'affiche
    p.load_from_cfg(Config.example())
    assert not p.advanced.expanded


def test_config_roundtrip_with_dates(win):
    p = win.pages["config"]
    p.chk_multi.setChecked(True)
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


def test_restart_goes_back_to_start(win):
    p = win.pages["config"]
    win.restart()
    assert win.stack.currentWidget() is win.pages["start"]
    assert p.table.rowCount() == 0 and not p.next_btn.isEnabled()
    p._example()
    assert p.table.rowCount() == 12 and p.next_btn.isEnabled()


def test_restart_clears_notice_and_previous_result(qapp, win, tmp_path):
    rp = load_and_run(qapp, win, tmp_path, n=40)
    assert rp.kpi_card.isVisible() and "terminée" in rp.result_banner.text() and rp.logbox.toPlainText()
    win.state.notice = "mémorisation impossible"
    win.restart()
    assert win.state.notice == ""
    win.pages["config"]._example()
    win.go("data", leave="config")
    f = tmp_path / "again.xlsx"
    make_prefs_file(f, win.state.cfg, n=30)
    win.pages["data"].load_file(str(f))
    win.go("run", leave="data")
    assert not rp.kpi_card.isVisible() and not rp.result_banner.isVisible() and rp.logbox.toPlainText() == ""


def test_result_is_dropped_when_its_inputs_change(qapp, win, tmp_path):
    rp = load_and_run(qapp, win, tmp_path, n=40)
    win.go("data", leave="run")
    win.go("run", leave="data")                     # aller-retour sans changement : le résultat reste
    assert win.state.run is not None and rp.kpi_card.isVisible()
    other = tmp_path / "other.xlsx"
    make_prefs_file(other, win.state.cfg, n=30, seed=2)
    win.go("data", leave="run")
    win.pages["data"].load_file(str(other))
    win.go("run", leave="data")                     # autre fichier : l'ancien résultat n'est plus montré
    assert win.state.run is None and not rp.kpi_card.isVisible() and not rp.result_banner.isVisible()
    rp.start()
    assert wait_for(qapp, lambda: not rp.is_running()) and win.state.run is not None
    win.go("config", leave="run")
    win.pages["config"].table.item(0, 1).setData(2, 99)          # une capacité modifiée
    win.go("data", leave="config")
    win.go("run", leave="data")
    assert win.state.run is None and not rp.kpi_card.isVisible()


# ---------------------------------------------------------------------------------------- données
def test_data_page_rejects_then_accepts(win, tmp_path):
    cfg = win.state.cfg
    win.go("data", leave="config")
    dp = win.pages["data"]
    bad = tmp_path / "bad.xlsx"
    make_prefs_file(bad, cfg, bad=True)
    dp.load_file(str(bad))
    assert not dp.next_btn.isEnabled()
    assert "refusé" in dp.banner.text() and dp.issues.rowCount() >= 1
    assert "Groupe inconnu" in dp.issues.item(0, 3).text()
    assert not dp.btn_dup.isVisible()                               # pas de doublon : pas de bouton
    good = tmp_path / "good.xlsx"
    make_prefs_file(good, cfg)
    dp.load_file(str(good))
    assert dp.next_btn.isEnabled() and "valide" in dp.banner.text()
    assert dp.preview.rowCount() == 8 and dp.preview.item(0, 0).text() == "Nom0 Prenom0 (1000)"
    assert dp.id_label.isVisible() and "Numéro d'étudiant" in dp.id_label.text()
    dp.load_file(str(tmp_path / "x.xls"))
    assert "Format non pris en charge" in dp.banner.text() and "« good.xlsx », reste chargé" in dp.banner.text()
    assert dp.next_btn.isEnabled() and win.state.source_path == str(good)   # le fichier valide n'est pas perdu


def test_data_page_duplicate_choice_button(win, tmp_path):
    cfg = win.state.cfg
    win.go("data", leave="config")
    dp = win.pages["data"]
    f = tmp_path / "dup.xlsx"
    make_prefs_file(f, cfg, n=10, duplicate=True)
    dp.load_file(str(f))
    assert not dp.next_btn.isEnabled() and dp.btn_dup.isVisible()
    assert dp.btn_dup.text().startswith("Ignorer les choix en double (1)") and "choix en double" in dp.banner.text()
    dp.btn_dup.click()
    assert dp.next_btn.isEnabled() and win.state.tolerate_duplicates
    assert "ignorés" in dp.banner.text() and dp.btn_dup.text().startswith("Ne plus ignorer")
    assert len(win.state.validation.students) == 11
    dp.btn_dup.click()
    assert not dp.next_btn.isEnabled() and not win.state.tolerate_duplicates
    make_prefs_file(f, cfg, n=10)
    dp.load_file(str(f))
    assert not dp.btn_dup.isVisible() and dp.next_btn.isEnabled()


def test_data_page_missing_preference_columns(win, tmp_path):
    cfg = win.state.cfg
    p = tmp_path / "short.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([ID, "Nom", "Prénom", "Choix 1", "Choix 2"])
    ws.append(["1", "A", "B", cfg.group_names[0], cfg.group_names[1]])
    wb.save(p)
    win.go("data", leave="config")
    win.pages["data"].load_file(str(p))
    assert not win.pages["data"].next_btn.isEnabled()
    assert "Nombre de préférences incorrect" in win.pages["data"].issues.item(0, 3).text()


# ---------------------------------------------------------------------------------------- priorités
def test_priorities_panel_sorted_by_name_and_resolves_names_or_ids(qapp, win, tmp_path):
    cfg = win.state.cfg
    good = tmp_path / "g.xlsx"
    make_prefs_file(good, cfg, n=20)
    win.go("data", leave="config")
    win.pages["data"].load_file(str(good))
    win.go("run")
    rp = win.pages["run"]
    panel = rp.prio_panel
    assert not rp.prio_box.expanded and panel.table.rowCount() == 0 and panel.guarantee.value() == 1
    labels = [panel.search.itemText(i) for i in range(panel.search.count())]
    assert labels == sorted(labels, key=str.casefold) and labels[0] == "Nom0 Prenom0 (1000)"
    assert panel.resolve("nom7 prenom7") == "1007" and panel.resolve("1007") == "1007"
    assert panel.resolve("Nom12 Prenom12 (1012)") == "1012"
    assert panel.resolve("Nom1") is None                            # ambigu : Nom1, Nom10, Nom11...
    assert panel.resolve("prenom19") == "1019"                      # sous-chaîne unique
    added, unknown = panel.add_texts(["Nom1 Prenom1", "1002", "Inconnu X", "nom1 prenom1"])
    assert added == 2 and unknown == ["Inconnu X"]
    panel.search.setEditText("Inconnu")
    panel._add_from_search()
    assert "ne correspond" in panel.msg.text()
    panel.guarantee.setValue(2)
    assert "2 étudiant(s) prioritaire(s), rang garanti ≤ 2" in rp.summary.text()
    rp.start()
    assert win.state.priorities == Priorities(students=["1001", "1002"], guarantee_rank=2)
    assert wait_for(qapp, lambda: not rp.is_running())


def test_guarantee_infeasible_is_reported(qapp, win, tmp_path):
    cfg = win.state.cfg
    f = tmp_path / "same.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([ID, "Nom", "Prénom"] + [f"Choix {k}" for k in range(1, cfg.n_prefs + 1)])
    for i in range(12):                                             # tous veulent Dermatologie (9 places) en 1er
        ws.append([f"{i}", f"N{i}", "P", "Dermatologie"] + [g for g in cfg.group_names if g != "Dermatologie"][:cfg.n_prefs - 1])
    wb.save(f)
    win.go("data", leave="config")
    win.pages["data"].load_file(str(f))
    win.go("run")
    rp = win.pages["run"]
    panel = rp.prio_panel
    panel.add_texts([str(i) for i in range(9)])                     # 9 garantis pour 9 places : tenable
    assert panel.feasibility.text() == ""
    panel.add_texts(["9"])                                          # 10 garantis pour 9 places
    assert "impossible" in panel.feasibility.text() and "Dermatologie" in panel.feasibility.text()  # avant le calcul
    panel.guarantee.setValue(2)                                     # un 2e choix suffit : à nouveau tenable
    assert panel.feasibility.text() == ""
    panel.guarantee.setValue(1)
    rp.start()
    assert wait_for(qapp, lambda: not rp.is_running())
    assert not win.state.run.result.ok and "Infaisable" in rp.result_banner.text()
    assert "Dermatologie" in rp.result_banner.text()


# ---------------------------------------------------------------------------------------- répartition
def test_full_flow_run_and_downloads(qapp, win, tmp_path):
    win.pages["config"].chk_multi.setChecked(True)
    win.pages["config"].spin_blocs.setValue(2)
    win.go("data", leave="config")
    rp = load_and_run(qapp, win, tmp_path, n=100, prio=["Nom3 Prenom3"])
    assert "100 étudiants" in rp.summary.text() and rp.run_btn.isEnabled()
    run = win.state.run
    assert run.result.ok and run.result.status == "Optimal" and run.result.tie_break == "Optimal"
    assert win.state.priorities == Priorities(["1003"], guarantee_rank=2)   # minimum = nombre de blocs
    assert not rp.kpi_card.isHidden()
    assert rp.run_btn.isEnabled() and rp.back_btn.isEnabled() and rp.next_btn.isEnabled()
    assert "terminée" in rp.result_banner.text()
    assert "Démarrage" in rp.logbox.toPlainText() and "Départage" in rp.logbox.toPlainText()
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


def test_open_archive_restores_config_priorities_and_file(qapp, win, tmp_path):
    win.pages["config"].edit_title.setText("Archivée")
    win.go("data", leave="config")
    rp = load_and_run(qapp, win, tmp_path, n=40, prio=["1005"])
    zp = tmp_path / "archive.zip"
    rp.save_zip(zp)
    win.restart()
    assert win.pages["start"].open_archive(str(zp))
    assert win.stack.currentWidget() is win.pages["config"]
    assert win.pages["config"].edit_title.text() == "Archivée" and win.state.priorities.students == ["1005"]
    win.go("data", leave="config")
    dp = win.pages["data"]
    assert dp.next_btn.isEnabled() and len(win.state.validation.students) == 40
    win.go("run")
    assert rp.prio_panel.ids() == ["1005"] and rp.prio_box.expanded
    rp.start()
    assert wait_for(qapp, lambda: not rp.is_running()) and win.state.run.result.ok


def test_opened_archive_copy_is_removed_on_restart_and_close(qapp, win, tmp_path):
    win.go("data", leave="config")
    rp = load_and_run(qapp, win, tmp_path, n=20)
    zp = tmp_path / "archive.zip"
    rp.save_zip(zp)
    win.restart()
    folder = tmp_path / "appdata" / "archive_ouverte"
    assert win.pages["start"].open_archive(str(zp)) and any(folder.iterdir())
    win.restart()
    assert not folder.exists()
    assert win.pages["start"].open_archive(str(zp)) and folder.exists()
    win.close()
    assert not folder.exists()


def test_user_strings_are_escaped_in_rich_text_banners(win):
    from repartition import pipeline
    from repartition.config import Config, Group, Priorities
    from repartition.validation import Student
    from ui.page_run import RunPage
    cfg = Config(n_blocs=1, n_prefs=1, groups=[Group("A <i>x</i>", 1), Group("B", 1)])
    studs = [Student(sid, {}, ["A <i>x</i>"], name="<b>PIRATE</b>") for sid in ("s1", "s2")]   # un des deux sera hors liste
    run = pipeline.run(cfg, studs, Priorities())
    assert run.result.off_list
    text = RunPage.off_list_text(run)
    assert "<b>PIRATE</b>" not in text and "&lt;b&gt;PIRATE&lt;/b&gt;" in text    # placé dans « B » : nom de groupe sain
    sp = win.pages["start"]
    sp.msg.set("", "bad")
    sp.open_archive("<img src=x>.zip")                                   # fichier inexistant : le nom est affiché
    assert "<img" not in sp.msg.text() and "&lt;img" in sp.msg.text()


def test_open_archive_rejects_bad_file(win, tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    assert not win.pages["start"].open_archive(str(bad))
    assert "Impossible d'ouvrir" in win.pages["start"].msg.text()


def test_infeasible_capacity_is_reported_on_data_page(win, tmp_path):
    p = win.pages["config"]
    for r in range(p.table.rowCount()):
        p.table.item(r, 1).setData(2, 3)          # capacité de 3 partout -> 36 places
    win.go("data", leave="config")
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=60)
    win.pages["data"].load_file(str(f))
    assert not win.pages["data"].next_btn.isEnabled()
    assert any("Capacité totale insuffisante" in win.pages["data"].issues.item(r, 3).text()
               for r in range(win.pages["data"].issues.rowCount()))


def test_buttons_locked_while_running_and_close_is_deferred(qapp, win, tmp_path, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QMessageBox
    win.go("data", leave="config")
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=40)
    win.pages["data"].load_file(str(f))
    win.go("run")
    rp = win.pages["run"]
    rp.start()
    assert rp.is_running()
    assert not rp.run_btn.isEnabled() and not rp.back_btn.isEnabled() and not rp.next_btn.isEnabled()
    assert not rp.prio_panel.isEnabled()
    rp.start()                                          # un second lancement est ignoré
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert not ev.isAccepted() and not rp.close_when_done   # fermeture refusée pendant le calcul
    assert wait_for(qapp, lambda: not rp.is_running())
    assert rp.prio_panel.isEnabled()
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert ev.isAccepted()


def test_guide_dialog_shows_the_user_guide(win):
    from ui.page_start import GuideDialog
    d = GuideDialog(win)
    assert "Guide d'utilisation" in d.view.toPlainText()
