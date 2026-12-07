"""Adaptador: o motor AC-3 de Juan como propagador drop-in do `solver_lp`.

O `solver_lp.solve_with_lp` chama uma função com a assinatura do motor clássico::

    propagate(board: Board) -> PropagationReport      # muta board.values
    raise Contradiction se o nó morre

O motor do Juan tem outra forma de uso (`MotorDeterministico` com estado
incremental, `salvar`/`restaurar`). Este módulo faz a ponte **sem alterar
nenhum dos dois lados**: converte o `Board` para a grade do motor, roda as três
regras até o ponto fixo, copia o resultado de volta e devolve um
`PropagationReport` com a contabilidade equivalente.

Por que a conversão a cada nó (e não o estado incremental do MAC)
--------------------------------------------------------------
O `solver_lp` é uma busca que **copia o tabuleiro** a cada nó (`board.copy()`)
e desce na recursão. Reaproveitar um `MotorDeterministico` entre nós exigiria
reescrever a busca em `salvar()`/`restaurar()`, o que mudaria a estrutura do
algoritmo e a contagem de nós/backtracks. A conversão por nó mantém a busca
exatamente como está e ainda assim herda o que o motor do Juan tem de melhor:
domínios de pista em cache, fila de revisões (AC-3) e conectividade em O(N) por
Tarjan, em vez da checagem quadrática por célula do motor clássico.

Correção
--------
As deduções do motor são absolutas (valem em toda solução que estende o
tabuleiro). O conjunto de regras padrão ("ac3", "2x2", "conectividade") é o
mesmo do motor clássico, e as tabelas de padrões são idênticas nas duas
implementações (mesmo anel, mesma ordem — ver `tests/test_motor_juan.py`), então
a PL e a propagação continuam "falando a mesma língua".

O motor do Juan é **ligeiramente mais forte** que o clássico: além de tudo o que
o clássico deduz, ele também marca como BRANCA a célula desconhecida que não
alcança nenhuma preta no grafo preto+desconhecido. A dedução é correta (se não
alcança agora, nenhuma cor futura cria ponte) e só acelera a busca.
"""
from __future__ import annotations

from tapa_solver_deterministico.model import BLACK, UNKNOWN, WHITE, Board
from tapa_solver_deterministico.propagation import Contradiction, PropagationReport

from .motor_juan.tapa_ac3 import BRANCA, DESCONHECIDA, PRETA, Tabuleiro
from .motor_juan.tapa_motor import MotorDeterministico

REGRAS_PADRAO: tuple[str, ...] = ("ac3", "2x2", "conectividade")

# Tradução de cor entre os dois mundos (os valores coincidem, mas seja explícito).
_PARA_GRADE = {UNKNOWN: None, WHITE: BRANCA, BLACK: PRETA}
_DA_GRADE = {DESCONHECIDA: UNKNOWN, BRANCA: WHITE, PRETA: BLACK}

# Nomes das regras: o motor do Juan usa "AC-3"/"2x2"; o clássico usa
# "pista"/"sem_2x2". Normalizamos para os nomes do clássico para que `by_rule`
# continue comparável entre os dois motores nos relatórios e na API.
_ROTULO = {"AC-3": "pista", "2x2": "sem_2x2", "conectividade": "conectividade",
           "decisão": "decisao"}


def grade_do_board(board: Board) -> list[list]:
    """`Board` -> grade aceita por `Tabuleiro` (None / 0 / 1 / tupla da pista)."""
    puzzle = board.puzzle
    grade: list[list] = [
        [_PARA_GRADE[board.values[puzzle.index(row, col)]] for col in range(puzzle.cols)]
        for row in range(puzzle.rows)
    ]
    for (row, col), runs in puzzle.clues.items():
        grade[row][col] = tuple(runs)   # a pista manda; a célula é branca por definição
    return grade


def aplicar_no_board(board: Board, tabuleiro: Tabuleiro) -> None:
    """Copia as cores decididas de `tabuleiro` para `board.values` (in place)."""
    puzzle = board.puzzle
    for row in range(puzzle.rows):
        for col in range(puzzle.cols):
            if (row, col) in puzzle.clues:
                continue
            board.values[puzzle.index(row, col)] = _DA_GRADE[tabuleiro.cor[row][col]]


def propagate_ac3(
    board: Board,
    regras: tuple[str, ...] = REGRAS_PADRAO,
) -> PropagationReport:
    """Propaga com o motor AC-3 de Juan; mesma interface de `propagation.propagate`.

    Levanta `Contradiction` quando o motor detecta que o nó não tem solução.
    Muta `board.values` com todas as cores que as regras decidirem.
    """
    tabuleiro = Tabuleiro(grade_do_board(board))
    if not MotorDeterministico(tabuleiro, regras).propagar():
        raise Contradiction("o motor AC-3 encontrou contradição neste nó")

    aplicar_no_board(board, tabuleiro)

    report = PropagationReport()
    # O motor registra cada dedução como (linha, coluna, cor, regra).
    for _row, _col, _cor, regra in tabuleiro.deducoes:
        report.by_rule[_ROTULO.get(regra, regra)] += 1
        report.assignments += 1
    # O AC-3 converge na própria fila; não há "rodadas" comparáveis às do motor
    # clássico. Reportamos 1 chamada a ponto fixo quando houve trabalho.
    report.iterations = 1 if report.assignments else 0
    return report
