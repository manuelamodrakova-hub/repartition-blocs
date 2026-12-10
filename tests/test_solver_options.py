"""Groupe hors liste (toujours actif) et garantie des prioritaires."""
from collections import Counter

from repartition.solver import solve

G = ["A", "B", "C", "D"]


def test_off_list_used_only_when_unavoidable_and_minimized():
    prefs = [["A"], ["A"], ["A"]]
    res = solve(G, [1, 1, 1, 1], 1, prefs)
    assert res.ok
    assert res.n_off_list == 2                                  # un seul peut avoir A
    assert sorted(r[0] for r in res.rank) == [1, 2, 2]        # N = 1 -> hors liste = rang 2
    assert Counter(a[0] for a in res.assignment)[0] == 1


def test_off_list_not_used_when_not_needed():
    prefs = [["A", "B"], ["B", "A"], ["C", "D"]]
    res = solve(G, [2, 2, 2, 2], 1, prefs)
    assert res.ok and res.n_off_list == 0 and res.worst_rank <= 2


def test_off_list_allows_more_blocs_than_preferences():
    prefs = [["A"], ["B"]]
    res = solve(G, [2, 2, 2, 2], 2, prefs)
    assert res.ok
    for row in res.assignment:
        assert len(set(row)) == 2


def test_guarantee_gives_priority_students_their_first_choice():
    prefs = [["A", "B"], ["A", "B"], ["A", "B"]]
    caps = [1, 2, 1, 1]
    res = solve(G, caps, 1, prefs, weights=[1, 1, 1], guaranteed=[2], guarantee_rank=1)
    assert res.ok and res.rank[2][0] == 1 and res.assignment[2][0] == 0


def test_guarantee_infeasible_is_reported_with_cause():
    prefs = [["A", "B"], ["A", "B"], ["B", "A"]]
    res = solve(G, [1, 2, 1, 1], 1, prefs, guaranteed=[0, 1], guarantee_rank=1)
    assert not res.ok and res.status == "Infaisable"
    assert "A" in res.message and "garantir" in res.message


def test_guarantee_rank_below_blocs_rejected():
    prefs = [["A", "B"], ["B", "A"]]
    res = solve(G, [2, 2, 2, 2], 2, prefs, guaranteed=[0], guarantee_rank=1)
    assert not res.ok


def test_guaranteed_student_never_off_list():
    prefs = [["A"], ["A"], ["A"]]
    res = solve(G, [1, 1, 1, 1], 1, prefs, guaranteed=[0], guarantee_rank=1)
    assert res.ok and res.rank[0][0] == 1
