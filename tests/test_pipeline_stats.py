import random

from repartition import pipeline, stats
from repartition.config import Config, Group, Priorities
from repartition.validation import Student


def make(n=40, n_blocs=2, n_prefs=4, prio=()):
    groups = [Group(f"G{i}", 12) for i in range(5)]
    cfg = Config(n_blocs=n_blocs, n_prefs=n_prefs, groups=groups, cost_function="Rang")
    rnd = random.Random(3)
    studs = [Student(f"S{i}", {"Nom": f"N{i}"}, rnd.sample(cfg.group_names, n_prefs)) for i in range(n)]
    pr = Priorities(students=[f"S{i}" for i in prio], guarantee_rank=n_blocs)
    return cfg, studs, pr


def test_run_records_log_and_environment():
    cfg, studs, pr = make()
    logs = []
    run = pipeline.run(cfg, studs, pr, log=logs.append)
    assert run.result.ok and run.result.status == "Optimal"
    assert any("Démarrage" in l for l in run.log) and any("Terminé" in l for l in run.log)
    assert logs == run.log
    assert {"python", "highspy", "solver_version"} <= set(run.environment)


def test_long_table_shape_and_scores():
    cfg, studs, pr = make()
    run = pipeline.run(cfg, studs, pr)
    lt = run.long_table()
    assert len(lt) == 40 * 2 and "poids" not in lt.columns
    assert lt["score"].between(0, 100).all()
    assert (lt[lt["rang"] == 1]["score"] == 100).all()
    st = run.student_table()
    assert len(st) == 40


def test_stats_are_consistent():
    cfg, studs, pr = make(prio=(0, 1, 2))
    run = pipeline.run(cfg, studs, pr)
    s = stats.compute(run)
    k = s["kpi"]
    assert k["n_students"] == 40 and k["n_assignments"] == 80 and k["n_priority"] == 3
    assert s["dist"]["tous"].sum() == 80
    assert (s["dist"]["prioritaires"] + s["dist"]["autres"] == s["dist"]["tous"]).all()
    g = s["groups"]
    assert g["affectes_total"].sum() == 80
    assert (g["bloc_1"] <= g["capacite"]).all() and (g["bloc_2"] <= g["capacite"]).all()
    assert (g["popularite"] >= 0).all() and (g["popularite"] <= 100).all()
    assert set(s["priority"]) == {"Prioritaires", "Autres étudiants"}
    assert s["priority"]["Prioritaires"]["n_students"] == 3
    assert 0 <= k["pct_top1"] <= k["pct_top3"] <= k["pct_top5"] <= 1


def test_priority_students_get_their_guaranteed_rank_when_contested():
    groups = [Group("A", 3), Group("B", 100), Group("C", 100)]
    cfg = Config(n_blocs=1, n_prefs=3, groups=groups, cost_function="Rang")
    studs = [Student(f"S{i}", {}, ["A", "B", "C"]) for i in range(10)]
    pr = Priorities(students=["S0", "S1", "S2"], guarantee_rank=1)
    run = pipeline.run(cfg, studs, pr)
    assert any("prioritaire" in l and "<= 1" in l for l in run.log)
    s = stats.compute(run)["priority"]
    assert s["Prioritaires"]["mean_rank"] == 1.0
    assert s["Autres étudiants"]["mean_rank"] > 1.0
    assert all(run.result.rank[i][0] == 1 for i in range(3))


def test_check_guarantee_before_running():
    groups = [Group("A", 2), Group("B", 100), Group("C", 100)]
    cfg = Config(n_blocs=1, n_prefs=3, groups=groups)
    studs = [Student(f"S{i}", {}, ["A", "B", "C"]) for i in range(10)]
    assert pipeline.check_guarantee(cfg, studs, Priorities()) == ""
    assert pipeline.check_guarantee(cfg, studs, Priorities(["S0", "S1"], 1)) == ""
    msg = pipeline.check_guarantee(cfg, studs, Priorities(["S0", "S1", "S2"], 1))
    assert "garantir" in msg and "A (3 étudiants prioritaires pour 2 places)" in msg
    assert pipeline.check_guarantee(cfg, studs, Priorities(["S0", "S1", "S2"], 2)) == ""
    assert "préférences" in pipeline.check_guarantee(cfg, studs, Priorities(["S0"], 7))     # rang > N
    assert pipeline.check_guarantee(cfg, studs, Priorities(["inconnu"], 1)) == ""           # identifiant absent


def test_failed_run_is_reported_not_raised():
    groups = [Group("A", 1), Group("B", 1)]
    cfg = Config(n_blocs=1, n_prefs=2, groups=groups)
    studs = [Student(f"S{i}", {}, ["A", "B"]) for i in range(5)]
    run = pipeline.run(cfg, studs, Priorities())
    assert not run.result.ok
    assert any("ÉCHEC" in l for l in run.log)


def test_same_file_in_another_order_gives_the_same_assignment():
    cfg, studs, pr = make(n=60, n_blocs=1, prio=(3, 4))
    a = pipeline.run(cfg, studs, pr)
    rnd = random.Random(9)
    shuffled = studs[:]
    rnd.shuffle(shuffled)
    b = pipeline.run(cfg, shuffled, pr)
    by_a = {s.id: a.result.assignment[i] for i, s in enumerate(studs)}
    by_b = {s.id: b.result.assignment[i] for i, s in enumerate(shuffled)}
    assert a.result.objective == b.result.objective and by_a == by_b


def test_selftest_runs(tmp_path):
    from repartition.selftest import run_selftest
    steps = run_selftest(tmp_path)
    assert len(steps) == 4 and (tmp_path / "repro.zip").exists()
