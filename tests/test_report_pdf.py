import random
import re

import pytest

from repartition import pipeline
from repartition.config import Config, Group, Priorities
from repartition.report_pdf import build_pdf
from repartition.validation import Student


def make_run(n_blocs, prio):
    names = ["Réhabilitation et réhabilitation gériatrique", "Chirurgie", "Médecine interne", "ORL",
             "Pédiatrie", "Psychiatrie", "Neurologie"]
    cfg = Config(n_blocs=n_blocs, n_prefs=5, groups=[Group(n, 12) for n in names], cost_function="Rang",
                 bloc_starts=["2026-01-05"] * 3, bloc_ends=["2026-02-01"] * 3)
    rnd = random.Random(1)
    studs = [Student(f"S{i}", {}, rnd.sample(names, 5)) for i in range(40)]
    pr = Priorities(students=[f"S{i}" for i in range(5)] if prio else [], guarantee_rank=3)
    return pipeline.run(cfg, studs, pr)


def count_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type /Page(?!s)", data))


def test_build_pdf_with_dollar_signs_in_names(tmp_path):
    # matplotlib lirait « $x^$ » comme une formule mathématique et échouerait : désactivé
    from repartition import pipeline
    from repartition.config import Config, Group, Priorities
    from repartition.validation import Student
    cfg = Config(n_blocs=1, n_prefs=2, groups=[Group("Coût $x^$ élevé", 5), Group("B $", 5)], title="$\\frac{a}$",
                 bloc_labels=["$x^$"])
    studs = [Student(f"S{i}", {}, cfg.group_names) for i in range(4)]
    run = pipeline.run(cfg, studs, Priorities(), source_file="prefs $x^$ 2024.csv")
    build_pdf(run, tmp_path / "out.pdf")
    assert (tmp_path / "out.pdf").stat().st_size > 1000


@pytest.mark.parametrize("n_blocs,prio", [(1, False), (1, True), (3, False), (3, True)])
def test_build_pdf(tmp_path, n_blocs, prio):
    run = make_run(n_blocs, prio)
    out = tmp_path / "r.pdf"
    build_pdf(run, out)
    data = out.read_bytes()
    assert data.startswith(b"%PDF")
    # synthèse, rangs, groupes, préférences, (blocs si > 1), tableau détaillé
    assert count_pages(data) == (6 if n_blocs > 1 else 5)
