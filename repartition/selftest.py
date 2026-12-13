"""Auto-test rapide (sans interface) : vérifie que le solveur et les trois exports fonctionnent.

Utilisé pour contrôler un paquet Windows :  RepartitionBlocs.exe --selftest
"""
from __future__ import annotations

import random
import sys
import tempfile
import zipfile
from pathlib import Path

from . import __version__, pipeline
from .config import Config, Priorities
from .export_excel import build_excel
from .report_pdf import build_pdf
from .repro_zip import build_zip
from .validation import Student


def run_selftest(out_dir: str | Path | None = None) -> list[str]:
    """Retourne la liste des étapes réussies ; lève une exception au premier échec."""
    steps: list[str] = []
    cfg = Config.example()
    cfg.n_blocs = 2
    rnd = random.Random(0)
    students = [Student(f"Etudiant {i}", {"Nom": f"Nom{i}"}, rnd.sample(cfg.group_names, cfg.n_prefs))
                for i in range(120)]
    run = pipeline.run(cfg, students, Priorities(students=["Etudiant 1"], guarantee_rank=2))
    if not run.result.ok or run.result.status != "Optimal":
        raise RuntimeError(f"solveur : {run.result.status} {run.result.message}")
    steps.append(f"solveur ({run.result.runtime:.2f} s)")
    with tempfile.TemporaryDirectory() as td:
        base = Path(out_dir) if out_dir else Path(td)
        base.mkdir(parents=True, exist_ok=True)
        build_excel(run, base / "repartition.xlsx")
        steps.append("export Excel")
        build_pdf(run, base / "stats.pdf")
        if not (base / "stats.pdf").read_bytes().startswith(b"%PDF"):
            raise RuntimeError("PDF invalide")
        steps.append("rapport PDF")
        build_zip(run, base / "repro.zip", extra={"output/stats.pdf": base / "stats.pdf"})
        with zipfile.ZipFile(base / "repro.zip") as z:
            if "code/solver.py" not in z.namelist():
                raise RuntimeError("solver.py absent de l'archive")
        steps.append("archive ZIP")
    return steps


def main() -> int:
    try:
        steps = run_selftest()
    except Exception as e:                       # noqa: BLE001
        print(f"SELFTEST ÉCHEC : {e}")
        return 1
    print(f"SELFTEST OK (v{__version__}) : " + ", ".join(steps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
