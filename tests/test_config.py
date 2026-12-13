import pytest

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


def test_priorities_default_empty_first_choice():
    p = Priorities()
    assert p.students == [] and p.guarantee_rank == 1 and not p.active
    assert Priorities.from_dict(p.to_dict()) == p
    assert p.validate(good()) == []                                 # liste vide : rien à vérifier


def test_priorities_guarantee_validation_and_roundtrip():
    cfg = Config(n_blocs=2, n_prefs=4, groups=[Group(f"G{i}", 5) for i in range(4)])
    assert Priorities(["a"], guarantee_rank=1).validate(cfg)        # < nombre de blocs
    assert Priorities(["a"], guarantee_rank=5).validate(cfg)        # > préférences
    assert Priorities(["a"], guarantee_rank=0).validate(cfg)
    p = Priorities(students=["a", "b"], guarantee_rank=2)
    assert p.validate(cfg) == [] and p.active
    assert Priorities.from_dict(p.to_dict()) == p


def test_priorities_from_old_archives_with_weights():
    p = Priorities.from_dict({"default_weight": 3.0, "weights": {"a": 3.0, "b": 5.0}, "guarantee_rank": 0})
    assert p.students == ["a", "b"] and p.guarantee_rank == 1
    with pytest.raises(ValueError):
        Priorities.from_dict({"students": "a", "guarantee_rank": "x"})


def test_from_dict_rejects_wrong_types_with_field_name():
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
    p = tmp_path / "c.json"
    p.write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON illisible"):
        Config.load(p)
    with pytest.raises(OSError):
        Config.load(tmp_path / "absent.json")


def test_invalid_date_is_a_validation_error_not_a_crash():
    c = good(); c.bloc_starts = ["22/02/2027"]
    assert any("date invalide" in e for e in c.validate())


def test_presets_are_named_files_in_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("REPARTITION_APPDATA", str(tmp_path))
    from ui.state import delete_preset, list_presets, load_preset, preset_name, save_preset
    assert preset_name("Stages: hiver/2027 ") == "Stages_ hiver_2027"
    with pytest.raises(ValueError):
        preset_name("  ")
    assert save_preset("Hiver", good()) == "Hiver" and list_presets() == ["Hiver"]
    assert load_preset("Hiver").to_dict() == good().to_dict()
    (tmp_path / "presets" / "Cassé.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        load_preset("Cassé")
    delete_preset("Hiver")
    delete_preset("Hiver")                                           # idempotent
    assert list_presets() == ["Cassé"]
