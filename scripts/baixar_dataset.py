"""Baixa os dois JSONs de tabuleiros do Tapa-Puzzle-Frontend.

Usa só a biblioteca padrão (urllib), então funciona igual em Windows, macOS e
Linux — sem depender de `curl`, que no PowerShell é um alias para
`Invoke-WebRequest` e não aceita as opções `-L`/`-O` do curl de verdade.

Uso:
    python scripts/baixar_dataset.py
    python scripts/baixar_dataset.py --destino ../Tapa-Puzzle-Frontend
    python scripts/baixar_dataset.py --destino .data/Tapa-Puzzle-Frontend

Saída: <destino>/assets/boards.json e <destino>/assets/boards-gridpuzzle.json
Depois rode o benchmark apontando para essa pasta:

    TAPA_FRONTEND_DIR=<destino> python bench_full.py --timeout 3
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://raw.githubusercontent.com/filipeandersonn/Tapa-Puzzle-Frontend/main/assets"
ARQUIVOS = ("boards.json", "boards-gridpuzzle.json")
# Contagens esperadas: 653 (Pencil Puzzle Bench) + 180 (GridPuzzle) = 833.
ESPERADO = {"boards.json": 653, "boards-gridpuzzle.json": 180}


def baixar(nome: str, destino: Path) -> Path:
    url = f"{BASE}/{nome}"
    alvo = destino / "assets" / nome
    alvo.parent.mkdir(parents=True, exist_ok=True)
    print(f"baixando {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "tapa-lp-benchmark"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resposta:
            dados = resposta.read()
    except urllib.error.URLError as exc:
        raise SystemExit(f"falha ao baixar {nome}: {exc}") from exc
    alvo.write_bytes(dados)
    print(f"  -> {alvo}  ({len(dados) / 1024 / 1024:.1f} MB)")
    return alvo


def conferir(caminho: Path, nome: str) -> int:
    """Valida que o arquivo é JSON de tabuleiros e tem a contagem esperada."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{caminho} não é JSON válido: {exc}") from exc
    if not isinstance(dados, list) or not dados:
        raise SystemExit(f"{caminho}: esperado uma lista de tabuleiros")
    esperado = ESPERADO.get(nome)
    marca = "ok" if esperado is None or len(dados) == esperado else f"ESPERADO {esperado}"
    com_gabarito = sum(1 for b in dados if b.get("solution"))
    print(f"  {caminho.name:<26} {len(dados):>4} tabuleiros | "
          f"{com_gabarito:>4} com gabarito | {marca}")
    return len(dados)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Baixa os tabuleiros do Tapa-Puzzle-Frontend")
    ap.add_argument("--destino", default="Tapa-Puzzle-Frontend",
                    help="pasta do frontend a criar/usar (padrão: ./Tapa-Puzzle-Frontend)")
    a = ap.parse_args(argv)
    destino = Path(a.destino).expanduser().resolve()

    total = 0
    for nome in ARQUIVOS:
        caminho = baixar(nome, destino)
        total += conferir(caminho, nome)

    print(f"\n{total} tabuleiros em {destino}")
    if total != sum(ESPERADO.values()):
        print("AVISO: contagem diferente do esperado (833). O upstream pode ter mudado.")
    print("\nrode o benchmark com:")
    print(f'  TAPA_FRONTEND_DIR="{destino}" python bench_full.py --timeout 3')
    print('  (PowerShell: $env:TAPA_FRONTEND_DIR="' + str(destino) + '"; python bench_full.py --timeout 3)')
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
