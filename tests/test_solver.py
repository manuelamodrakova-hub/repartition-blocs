import random
from collections import Counter

import pytest

from repartition.solver import solve, rank_cost, COST_FUNCTIONS

GROUPS = [f"G{i}" for i in range(6)]


def make_prefs(n, n_prefs, seed=0, groups=GROUPS):
    rnd = random.Random(seed)
    return [rnd.sample(groups, n_prefs) for _ in range(n)]


def check_feasible(res, caps, prefs, n_blocs):
    for i, row in enumerate(res.assignment):
        assert len(set(row)) == n_blocs, "un groupe répété pour un même étudiant"
        for t, g in enumerate(row):
            assert res.rank[i][t] >= 1
            assert prefs[i][res.rank[i][t] - 1] == GROUPS[g]
    for t in range(n_blocs):
        cnt = Counter(row[t] for row in res.assignment)
        for g, c in cnt.items():
            assert c <= caps[g]


def test_cost_functions():
    assert [rank_cost(k, "Rang") for k in (1, 2, 3)] == [1, 2, 3]
    assert [rank_cost(k, "Rang au carré") for k in (1, 2, 3)] == [1, 4, 9]
    assert [rank_cost(k, "Exponentielle") for k in (1, 2, 3)] == [1, 2, 4]
    assert set(COST_FUNCTIONS) == {"Rang", "Rang au carré", "Exponentielle"}


def test_single_bloc_everyone_first_choice_when_capacity_allows():
    prefs = [["G0", "G1"], ["G1", "G0"], ["G2", "G0"]]
    res = solve(GROUPS, [2, 2, 2, 2, 2, 2], 1, prefs)
    assert res.ok and res.status == "Optimal"
    assert [r[0] for r in res.rank] == [1, 1, 1]
    assert res.objective == 3 * 1


def test_capacity_forces_second_choice():
    prefs = [["G0", "G1"]] * 3
    res = solve(GROUPS, [2, 5, 1, 1, 1, 1], 1, prefs, cost_function="Rang")
    assert res.ok
    assert sorted(r[0] for r in res.rank) == [1, 1, 2]
    assert res.objective == 4


def test_priority_weight_wins_the_contested_place():
    prefs = [["G0", "G1"], ["G0", "G1"]]
    res = solve(GROUPS, [1, 5, 1, 1, 1, 1], 1, prefs, weights=[1.0, 3.0], cost_function="Rang")
    assert res.ok
    assert res.rank[1][0] == 1 and res.rank[0][0] == 2     # l'étudiant prioritaire obtient G0


@pytest.mark.parametrize("n_blocs", [1, 2, 3])
def test_multi_bloc_feasible_and_distinct(n_blocs):
    prefs = make_prefs(60, 5, seed=n_blocs)
    caps = [14] * 6
    res = solve(GROUPS, caps, n_blocs, prefs)
    assert res.ok, res.message
    check_feasible(res, caps, prefs, n_blocs)


def test_duplicates_and_unknown_are_ignored():
    prefs = [["G0", "G0", "X", "G1"], ["G1", "G0", "", "G2"]]
    res = solve(GROUPS, [5] * 6, 2, prefs)
    assert res.ok
    # pour le 1er étudiant : choix valides distincts = G0 (rang 1) et G1 (rang 4)
    assert sorted(res.rank[0]) == [1, 4]


def test_infeasible_capacity():
    res = solve(GROUPS, [1] * 6, 1, make_prefs(10, 3))
    assert not res.ok and res.status == "Infaisable"
    assert "Capacité totale" in res.message


def test_infeasible_fewer_groups_than_blocs():
    res = solve(["G0", "G1"], [9, 9], 3, [["G0", "G1"]])
    assert not res.ok and "groupes distincts" in res.message


def test_few_valid_choices_complemented_off_list():
    # un seul choix valide (G0) mais 3 blocs : deux groupes hors liste sont ajoutés
    res = solve(GROUPS, [9] * 6, 3, [["G0", "G0", "G0"]])
    assert res.ok and res.n_off_list == 2 and sorted(res.rank[0]) == [1, 4, 4]


def test_infeasible_by_preferences():
    # 4 étudiants ne veulent que G0 (capacité 2) : deux d'entre eux sont placés hors liste
    res = solve(GROUPS, [2, 5, 5, 5, 5, 5], 1, [["G0"]] * 4)
    assert res.ok and res.n_off_list == 2


def test_squared_cost_spreads_dissatisfaction():
    # 'Rang au carré' préfère deux 2es choix à un 1er + un 3e (2+2 < 1+3 en linéaire = égalité, 8 < 10)
    prefs = [["G0", "G1", "G2"], ["G0", "G2", "G1"], ["G0", "G1", "G2"]]
    caps = [1, 1, 1, 1, 1, 1]
    lin = solve(GROUPS, caps, 1, prefs, cost_function="Rang")
    sq = solve(GROUPS, caps, 1, prefs, cost_function="Rang au carré")
    assert lin.ok and sq.ok
    assert max(r[0] for r in sq.rank) <= max(r[0] for r in lin.rank)


def test_runs_in_reasonable_time_for_400_students():
    groups = [f"G{i}" for i in range(12)]
    rnd = random.Random(1)
    prefs = [rnd.sample(groups, 8) for _ in range(400)]
    res = solve(groups, [45] * 12, 4, prefs, time_limit=60)
    assert res.ok and res.status == "Optimal"
    assert res.runtime < 30
