"""Annulation d'un calcul en cours (solveur et page « Répartition »)."""
import os
import random
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from repartition import pipeline  # noqa: E402
from repartition.solver import CANCELLED, Cancel, solve  # noqa: E402
from tests.test_ui_flow import make_prefs_file, qapp, wait_for, win  # noqa: E402,F401

GROUPS = [f"G{i}" for i in range(12)]


def _prefs(n, seed=3):
    rnd = random.Random(seed)
    return [rnd.sample(GROUPS, 8) for _ in range(n)]


def test_cancel_requested_before_the_solve_returns_cancelled():
    cancel = Cancel()
    cancel.request()
    res = solve(GROUPS, [10] * 12, 1, _prefs(60), cancel=cancel)
    assert res.status == CANCELLED and not res.ok and res.assignment == []


def test_cancel_stops_a_running_solve():
    # capacités serrées sur 6 blocs : plus d'une minute de calcul sans annulation
    cancel, out = Cancel(), {}
    th = threading.Thread(target=lambda: out.update(
        r=solve(GROUPS, [125] * 12, 6, _prefs(1500), time_limit=120, cancel=cancel)))
    t0 = time.time()
    th.start()
    time.sleep(0.5)
    cancel.request()
    th.join(30)
    assert not th.is_alive() and time.time() - t0 < 20
    assert out["r"].status == CANCELLED and not out["r"].ok


def test_solve_without_cancel_is_unchanged():
    assert solve(GROUPS, [10] * 12, 1, _prefs(60), cancel=Cancel()).status == "Optimal"


def test_cancel_button(qapp, win, tmp_path, monkeypatch):  # noqa: F811
    real_run = pipeline.run

    def slow_run(*args, cancel=None, **kw):             # calcul « long » : attend la demande d'annulation
        while not cancel.requested:
            time.sleep(0.01)
        return real_run(*args, cancel=cancel, **kw)

    monkeypatch.setattr(pipeline, "run", slow_run)
    win.go("choice", leave="config")
    f = tmp_path / "prefs.xlsx"
    make_prefs_file(f, win.state.cfg, n=40)
    win.go("data")
    win.pages["data"].load_file(str(f))
    win.go("run", leave="prio")
    rp = win.pages["run"]
    assert not rp.cancel_btn.isVisible()
    rp.start()
    assert rp.is_running() and rp.cancel_btn.isVisible() and rp.cancel_btn.isEnabled()
    rp.cancel_btn.click()
    assert not rp.cancel_btn.isEnabled()
    assert wait_for(qapp, lambda: not rp.is_running())
    assert win.state.run is None and "annulé" in rp.result_banner.text().lower()
    assert rp.run_btn.isEnabled() and not rp.cancel_btn.isVisible()
    monkeypatch.setattr(pipeline, "run", real_run)      # on peut relancer après une annulation
    rp.start()
    assert wait_for(qapp, lambda: not rp.is_running()) and win.state.run is not None and win.state.run.result.ok
