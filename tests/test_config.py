from repartition.config import Config, Group, Priorities


def good():
    return Config(n_blocs=2, n_prefs=3,
                  groups=[Group("A", 5), Group("B", 5), Group("C", 5), Group("D", 5)])


def test_default_config_is_valid():
    assert Config.example().validate() == []


def test_valid():
    assert good().validate() == []


def test_blocs_may_exceed_prefs_but_not_groups():
    c = good(); c.n_blocs = 4          # 3 préférences : permis (groupe hors liste en dernier recours)
    assert not any("blocs" in e for e in c.validate())
    c.n_blocs = len(c.groups) + 1
    assert any("blocs" in e for e in c.validate())


def test_prefs_cannot_exceed_groups():
    c = good(); c.n_prefs = 9
    assert any("préférences" in e for e in c.validate())


def test_duplicate_group_names_case_insensitive():
    c = good(); c.groups[1].name = "a"
    assert any("double" in e for e in c.validate())


def test_capacity_and_name_checks():
    c = good(); c.groups[0].capacity = 0; c.groups[1].name = " "
    msgs = " ".join(c.validate())
    assert "capacité" in msgs and "nom" in msgs


def test_dates_order():
    c = good(); c.bloc_starts = ["2027-03-10"]; c.bloc_ends = ["2027-03-01"]
    assert any("date de fin" in e for e in c.validate())


def test_bloc_titles_with_dates():
    c = good(); c.bloc_labels = ["Rotation 1"]; c.bloc_starts = ["2027-02-22"]; c.bloc_ends = ["2027-03-19"]
    assert c.bloc_title(0) == "Rotation 1 (22.02.2027 – 19.03.2027)"
    assert c.bloc_title(1) == "Bloc 2"


def test_roundtrip(tmp_path):
    c = good(); c.bloc_labels = ["x"]; c.cost_function = "Rang"
    p = tmp_path / "c.json"; c.save(p)
    c2 = Config.load(p)
    assert c2.to_dict() == c.to_dict()


def test_priorities_default_empty_weight_3():
    p = Priorities()
    assert p.weights == {} and p.default_weight == 3.0
    assert Priorities.from_dict(p.to_dict()).default_weight == 3.0


def test_priorities_guarantee_validation_and_roundtrip():
    from repartition.config import Config, Group, Priorities
    cfg = Config(n_blocs=2, n_prefs=4, groups=[Group(f"G{i}", 5) for i in range(4)])
    assert Priorities(guarantee_rank=1).validate(cfg)           # < nombre de blocs
    assert Priorities(guarantee_rank=5).validate(cfg)           # > préférences
    p = Priorities(weights={"a": 3.0}, guarantee_rank=2)
    assert p.validate(cfg) == []
    assert Priorities.from_dict(p.to_dict()).guarantee_rank == 2
    assert Priorities.from_dict({"weights": {}}).guarantee_rank == 0     # anciennes archives


def test_from_dict_rejects_wrong_types_with_field_name():
    import pytest
    from repartition.config import Config
    ok = Config.example().to_dict()
    assert Config.from_dict(ok).validate() == []
    assert Config.from_dict({**ok, "inconnu": 1}).validate() == []          # clé inconnue ignorée
    for bad, word in (([1, 2], "objet JSON"), ({**ok, "groups": [{"name": "A"}]}, "groupe"),
                      ({**ok, "groups": [{"name": "A", "capacity": "beaucoup"}]}, "groupe"),
                      ({**ok, "n_blocs": "deux"}, "n_blocs"), ({**ok, "n_prefs": [3]}, "n_prefs"),
                      ({**ok, "time_limit": True}, "time_limit"), ({**ok, "bloc_labels": "x"}, "bloc_labels")):
        with pytest.raises(ValueError, match=word):
            Config.from_dict(bad)


def test_load_reports_unreadable_json(tmp_path):
    import pytest
    from repartition.config import Config
    p = tmp_path / "c.json"
    p.write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON illisible"):
        Config.load(p)
    with pytest.raises(OSError):
        Config.load(tmp_path / "absent.json")


def test_invalid_date_is_a_validation_error_not_a_crash():
    c = good(); c.bloc_starts = ["22/02/2027"]
    assert any("date invalide" in e for e in c.validate())


def test_priorities_from_dict_rejects_bad_weights():
    import pytest
    from repartition.config import Priorities
    with pytest.raises(ValueError):
        Priorities.from_dict({"weights": {"a": "fort"}})
