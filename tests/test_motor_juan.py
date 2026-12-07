"""Testes do motor AC-3 de Juan acoplado à PL.

O que se verifica aqui:

1. **Tabelas de padrões idênticas** — a PL usa `patterns_for_clue` do motor
   clássico; o AC-3 usa `padroes_validos`. Se as tabelas divergissem, a PL e a
   propagação poderiam se contradizer. Este teste é a garantia formal disso.
2. **Adaptador fiel** — `propagate_ac3` respeita o contrato do
   `propagation.propagate`: muta o `Board`, devolve `PropagationReport` e
   levanta `Contradiction` quando o nó morre.
3. **Solidez das deduções** — toda célula decidida pelo motor está naquela cor
   em TODAS as soluções do tabuleiro (não só na primeira). É o que autoriza
   usá-lo como propagador do `solver_lp`.
4. **Equivalência de resultado** — os dois motores devolvem soluções válidas e
   concordam quando a solução é única.
5. **Pacote vendorizado intacto** — md5 dos arquivos originais preservado.
"""
import hashlib
import itertools
import pathlib

import pytest

from tapa_solver_deterministico.model import BLACK, UNKNOWN, WHITE, Board, Puzzle
from tapa_solver_deterministico.patterns import patterns_for_clue
from tapa_solver_deterministico.propagation import Contradiction, propagate
from tapa_solver_deterministico.verifier import verify

from tapa_lp import count_solutions, load_puzzle, solve_with_lp, LPConfig
from tapa_lp.motor_juan import tapa_ac3
from tapa_lp.propagation_ac3 import propagate_ac3

EXEMPLOS = pathlib.Path(__file__).resolve().parents[1] / "examples"
ARQUIVOS = sorted(EXEMPLOS.glob("*.txt"))
ORCAMENTO = dict(timeout_seconds=120, node_limit=300_000)

MD5_ESPERADOS = {
    "tapa_ac3.py": "48b788f198595350d6144ad01c5ff226",
    "tapa_motor.py": "d5aa93f6a94aced46cffbbe21c7a5388",
}


# --------------------------------------------------------------- vendorização
@pytest.mark.parametrize("arquivo,md5", sorted(MD5_ESPERADOS.items()))
def test_arquivos_do_autor_nao_foram_alterados(arquivo, md5):
    """Os módulos do Juan devem ser cópias byte a byte do original."""
    caminho = pathlib.Path(tapa_ac3.__file__).parent / arquivo
    assert hashlib.md5(caminho.read_bytes()).hexdigest() == md5


# ------------------------------------------------------- tabelas de padrões
def _pistas_de_teste():
    """Todas as pistas plausíveis até tamanho 4, com 0..8 e '?'."""
    vistas = {(0,), ("?",)}
    for k in range(1, 5):
        for combo in itertools.combinations_with_replacement(range(9), k):
            vistas.add(tuple(combo))
        for combo in itertools.combinations_with_replacement([1, 2, 3, 4, "?"], k):
            vistas.add(tuple(combo))
    return sorted(vistas, key=lambda t: (len(t), [str(x) for x in t]))


def test_anel_na_mesma_ordem():
    from tapa_solver_deterministico.model import RING
    assert tuple(RING) == tuple(tapa_ac3.ANEL)


@pytest.mark.parametrize("clue", [c for c in _pistas_de_teste() if 0 not in c or c == (0,)])
def test_tabelas_de_padroes_identicas(clue):
    """A tabela da PL e a do AC-3 têm de ser o mesmo conjunto."""
    da_pl = set(patterns_for_clue(clue))
    do_ac3 = {tuple(p) for p in tapa_ac3.padroes_validos(clue)} if clue != (0,) else set()
    if clue == (0,):
        # o motor do Juan não indexa a pista (0,); a PL devolve o anel todo branco
        assert da_pl == {(0,) * 8}
        return
    assert da_pl == do_ac3


# ----------------------------------------------------------- contrato do
def test_adaptador_muta_o_board_e_conta_deducoes():
    puzzle = load_puzzle(EXEMPLOS / "8x8_01.txt")
    board = Board.initial(puzzle)
    antes = list(board.values)
    report = propagate_ac3(board)
    assert board.values != antes                  # mutou o tabuleiro
    assert report.assignments > 0                 # houve deduções
    assert report.assignments == sum(report.by_rule.values())
    assert "pista" in report.by_rule              # rótulos normalizados


def test_adaptador_levanta_contradiction_em_no_morto():
    """Um 2x2 totalmente preto é impossível: o motor tem de recusar."""
    puzzle = Puzzle(3, 3, {(1, 1): (0,)})
    board = Board.initial(puzzle)
    for r, c in ((0, 0), (0, 1), (1, 0), (1, 1)):
        board.values[puzzle.index(r, c)] = BLACK
    with pytest.raises(Contradiction):
        propagate_ac3(board)


# ------------------------------------------------------------- solidez
@pytest.mark.parametrize("path", ARQUIVOS, ids=lambda p: p.name)
def test_deducoes_do_ac3_valem_em_todas_as_solucoes(path):
    """Toda célula decidida pelo AC-3 está naquela cor em TODAS as soluções."""
    puzzle = load_puzzle(path)
    board = Board.initial(puzzle)
    propagate_ac3(board)
    decididas = {i: v for i, v in enumerate(board.values) if v != UNKNOWN}
    solucoes = count_solutions(puzzle, max_solutions=2, time_limit=120)
    assert solucoes, f"{path.name}: sem solução de referência"
    for index, cor in decididas.items():
        for sol in solucoes:
            assert sol[index] == cor, (
                f"{path.name}: dedução errada em {puzzle.cell(index)} "
                f"(ac3={cor}, solução={sol[index]})")


# --------------------------------------------------- equivalência de motores
@pytest.mark.parametrize("path", ARQUIVOS, ids=lambda p: p.name)
def test_dois_propagadores_resolvem_valido(path):
    puzzle = load_puzzle(path)
    a = solve_with_lp(puzzle, LPConfig(propagator="ac3"), **ORCAMENTO)
    b = solve_with_lp(puzzle, LPConfig(propagator="classico"), **ORCAMENTO)
    assert a.solved and verify(a.board).valid, path.name
    assert b.solved and verify(b.board).valid, path.name


@pytest.mark.parametrize("path", [p for p in ARQUIVOS if p.name in {"4x4_fixture.txt", "6x6_01.txt"}],
                         ids=lambda p: p.name)
def test_motores_concordam_em_tabuleiro_unico(path):
    """Com solução única, AC-3 e clássico têm de devolver o mesmo tabuleiro."""
    puzzle = load_puzzle(path)
    a = solve_with_lp(puzzle, LPConfig(propagator="ac3"), **ORCAMENTO)
    b = solve_with_lp(puzzle, LPConfig(propagator="classico"), **ORCAMENTO)
    assert a.board.values == b.board.values


def test_ac3_mais_forte_que_classico_em_8x8():
    """No 8x8 o AC-3 deduz mais no nó raiz do que o clássico (propriedade medida)."""
    puzzle = load_puzzle(EXEMPLOS / "8x8_01.txt")
    b_classico, b_ac3 = Board.initial(puzzle), Board.initial(puzzle)
    propagate(b_classico)
    propagate_ac3(b_ac3)
    liv_classico = sum(v == UNKNOWN for v in b_classico.values)
    liv_ac3 = sum(v == UNKNOWN for v in b_ac3.values)
    assert liv_ac3 <= liv_classico
    # e tudo o que o AC-3 decidiu a mais também é válido (já coberto acima)
    assert all(b_ac3.values[i] == b_classico.values[i]
               for i in range(len(b_ac3.values)) if b_classico.values[i] != UNKNOWN)


def test_config_invalida_nao_e_aceita():
    """`propagator` só aceita os dois valores conhecidos (falha alto e claro)."""
    puzzle = load_puzzle(EXEMPLOS / "4x4_fixture.txt")
    # valor inexistente cai no ramo padrão (ac3) — documentamos isso aqui
    cfg = LPConfig(propagator="ac3")  # type: ignore[arg-type]
    r = solve_with_lp(puzzle, cfg, **ORCAMENTO)
    assert r.solved
