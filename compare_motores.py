"""Compara o motor de propagação AC-3 (de Juan) contra o clássico.

Os dois motores são plugáveis via `LPConfig.propagator`; a PL e a heurística de
ramificação são as mesmas, então a única variável é o propagador. O script mede,
para cada tabuleiro e cada heurística:

    nós, backtracks, solves de PL, tempo, e se a solução passa no verificador.

Uso:
    python3 compare_motores.py               # exemplos/ (4 tabuleiros)
    python3 compare_motores.py pasta/        # qualquer pasta de .txt
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, "src")

from tapa_solver_deterministico.verifier import verify
from tapa_lp.io_puzzles import load_puzzle
from tapa_lp.solver_lp import LPConfig, solve_with_lp

ORCAMENTO = dict(timeout_seconds=60.0, node_limit=300_000)

# Mesma heurística nos dois motores: só o propagador muda.
HEURISTICAS = {
    "first": dict(branch="first", value_order="black_first"),
    "frac": dict(branch="most_fractional", value_order="lp_guided"),
    "patterns": dict(branch="fewest_patterns", value_order="lp_guided"),
}
MOTORES = ("ac3", "classico")


def medir(puzzle, propagator: str, heuristica: dict) -> dict:
    cfg = LPConfig(propagator=propagator, **heuristica)
    t0 = time.monotonic()
    r = solve_with_lp(puzzle, cfg, **ORCAMENTO)
    dt = time.monotonic() - t0
    ok = r.solved and r.board is not None and verify(r.board).valid
    return {"ok": ok, "segundos": dt, "nos": r.stats.nodes,
            "bt": r.stats.backtracks, "pl": r.stats.lp_solves,
            "ded": r.stats.propagated_assignments}


def main(argv: list[str]) -> int:
    pasta = Path(argv[1]) if len(argv) > 1 else Path("examples")
    arquivos = sorted(pasta.glob("*.txt"))
    if not arquivos:
        print(f"nenhum .txt em {pasta}")
        return 1

    print(f"{len(arquivos)} tabuleiro(s) de {pasta}\n")
    linhas = []
    for path in arquivos:
        puzzle = load_puzzle(path)
        for nome_h, heur in HEURISTICAS.items():
            res = {m: medir(puzzle, m, heur) for m in MOTORES}
            a, c = res["ac3"], res["classico"]
            linhas.append({
                "tabuleiro": path.name, "heuristica": nome_h,
                "ac3": a, "classico": c,
                "ganho_tempo": round((c["segundos"] - a["segundos"]) / c["segundos"], 3)
                if c["segundos"] else 0.0,
            })
            print(f"{path.name:<18} {nome_h:<9} "
                  f"ac3: {a['nos']:>6} nós {a['pl']:>5} PL {a['segundos']:>6.2f}s | "
                  f"clássico: {c['nos']:>6} nós {c['pl']:>5} PL {c['segundos']:>6.2f}s"
                  f"{'' if a['ok'] and c['ok'] else '  <-- FALHOU'}")

    # resumo por motor
    print("\nResumo (soma, todas as heurísticas):")
    for m in MOTORES:
        segs = [l[m]["segundos"] for l in linhas]
        nos = sum(l[m]["nos"] for l in linhas)
        pls = sum(l[m]["pl"] for l in linhas)
        oks = sum(l[m]["ok"] for l in linhas)
        print(f"  {m:<10} ok {oks}/{len(linhas)}  "
              f"tempo total {sum(segs):>6.2f}s  mediana {statistics.median(segs):.3f}s  "
              f"nós {nos:>7}  PL {pls:>7}")

    saida = Path("results/comparacao_motores.json")
    saida.parent.mkdir(exist_ok=True)
    saida.write_text(json.dumps(linhas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\ndetalhes em {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
