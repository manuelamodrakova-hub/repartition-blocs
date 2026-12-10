"""Bandeau signalant les affectations hors préférences."""


def test_off_list_banner_names_students():
    from repartition import pipeline
    from repartition.config import Config, Group, Priorities
    from repartition.validation import Student
    from ui.page_run import RunPage
    cfg = Config(n_blocs=1, n_prefs=1, groups=[Group("A", 1), Group("B", 1), Group("C", 1)])
    studs = [Student("Alice", {}, ["A"]), Student("Bob", {}, ["A"])]
    run = pipeline.run(cfg, studs, Priorities())
    assert run.result.ok and run.result.n_off_list == 1
    text = RunPage.off_list_text(run)
    assert "1 affectation(s) hors des préférences" in text and ("Alice" in text or "Bob" in text)
    assert "rang 2" in text
