"""
tapa_ac3.py — AC-3 para as pistas do Tapa.

Só usa a biblioteca padrão (Python 3.8+). Pode ser copiado para qualquer projeto.

USO RÁPIDO
----------
    from tapa_ac3 import ac3, ler_texto

    # tabuleiro grid-medium-7-2xm68, do GridPuzzle
    grade = ler_texto('''
        2  .  .  .  .  .  .
        .  .  .  .  .  .  .
        .  .  1  .  .  5  .
        2  .  .  3  .  .  .
        .  . 1,1 .  .  .  .
        .  . 1,1,3 . 2,3 . .
        .  .  .  .  .  .  .
    ''')
    r = ac3(grade)
    print(r)               # a grade com as casas que o AC-3 decidiu
    r.ok                   # False = contradição: o tabuleiro, como está, não tem solução
    r.grade                # lista de linhas: None (desconhecida), 0 (branca), 1 (preta) ou tupla (pista)
    r.deducoes             # [(linha, coluna, cor, regra), ...] na ordem em que aconteceram
    r.dominios             # {(linha, coluna) da pista: padrões que ainda servem}

FORMATO DA GRADE (entrada e saída)
----------------------------------
Lista de linhas; cada casa é:
    None (ou -1, ou '.')   desconhecida
    0    (ou 'x')          branca já decidida
    1    (ou '#')          preta já decidida
    tupla/lista de números e '?', por exemplo (3,), (1, 3), ('?',), (3, '?')   pista
Uma pista também pode vir como texto: '3', '1,3', '1 3', '?', '-'.
Para texto, use ler_texto() e para_texto(). Para o formato JSON do frontend
(boards.json), use ler_json_frontend().

COMO O AC-3 FUNCIONA AQUI
-------------------------
Cada pista é uma variável cujo DOMÍNIO é a lista de "padrões": as colorações
dos seus 8 vizinhos que satisfazem os números. Os vizinhos são lidos em
sentido horário (um bloco de pretas é uma sequência CONSECUTIVA neste anel):

        0 1 2
        7 P 3
        6 5 4

Revisar uma pista = apagar os padrões que contradizem casas já decididas.
    * Se nenhum padrão sobra: contradição.
    * Se todos os padrões que sobram concordam numa casa: a cor dela está decidida.
Cada casa decidida põe de volta na fila as pistas que a enxergam (efeito
dominó). O AC-3 termina quando a fila esvazia (ponto fixo).

Este módulo cuida SÓ das pistas. As outras regras (2x2 e conectividade) estão
em tapa_motor.py, que usa este módulo.
"""
from collections import deque
from dataclasses import dataclass, field

DESCONHECIDA = -1
BRANCA = 0
PRETA = 1
INTERROGACAO = '?'   # pista "?": um bloco de pretas de tamanho qualquer (>= 1)

# Os 8 vizinhos, em sentido horário a partir do canto superior esquerdo.
ANEL = ((-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1))


# ----------------------------------------------------------------------
# Padrões de uma pista
# ----------------------------------------------------------------------

def blocos_do_padrao(padrao):
    """Tamanhos (em ordem crescente) dos blocos de pretas num anel de 8 casas.

    (1,1,0,0,1,0,0,0) -> [1, 2]   (as posições 7-0-1 contam como um bloco só se pretas)
    tudo branco -> []             tudo preto -> [8]
    """
    if all(padrao):
        return [8]
    inicio = padrao.index(0)  # começa numa branca: um bloco que "dá a volta" não é partido
    blocos, atual = [], 0
    for k in range(1, 9):
        if padrao[(inicio + k) % 8]:
            atual += 1
        elif atual:
            blocos.append(atual)
            atual = 0
    return sorted(blocos)


def pista_aceita(pista, blocos):
    """Os blocos satisfazem a pista? Cada número pede um bloco daquele tamanho;
    cada '?' aceita qualquer bloco que sobrar; a pista (0,) exige nenhum bloco."""
    if tuple(pista) == (0,):
        return not blocos
    if len(blocos) != len(pista):
        return False
    resto = list(blocos)
    for t in pista:
        if t != INTERROGACAO:
            if t not in resto:
                return False
            resto.remove(t)
    return True


_CACHE_PADROES = {}


def padroes_validos(pista):
    """Todos os padrões (tuplas de 8 bits) que satisfazem a pista.

    O anel tem só 2^8 = 256 colorações: testa-se todas uma vez e guarda-se em cache.
    padroes_validos((3,)) -> 8 padrões;  padroes_validos(('?',)) -> 57 padrões.
    """
    pista = normalizar_pista(pista)
    chave = (tuple(sorted(t for t in pista if t != INTERROGACAO)), pista.count(INTERROGACAO))
    if chave not in _CACHE_PADROES:
        todos = (tuple((i >> j) & 1 for j in range(8)) for i in range(256))
        _CACHE_PADROES[chave] = tuple(p for p in todos if pista_aceita(pista, blocos_do_padrao(p)))
    return _CACHE_PADROES[chave]


# ----------------------------------------------------------------------
# Leitura e escrita de tabuleiros
# ----------------------------------------------------------------------

def normalizar_pista(pista):
    """'1 3', '1,3', '3 -', [3, '?'] ... -> (1, 3) / (3, '?'). '-' é a pista '?' do pzprjs."""
    if isinstance(pista, str):
        pista = pista.replace(",", " ").split()
    saida = []
    for t in pista:
        if isinstance(t, str):
            t = t.strip()
            if t in ("?", "-"):
                saida.append(INTERROGACAO)
            elif t.isdigit():
                saida.append(int(t))
            else:
                raise ValueError(f"pista inválida: {pista!r}")
        else:
            saida.append(int(t))
    if not saida:
        raise ValueError("pista vazia")
    return tuple(saida)


def _ler_casa(v):
    """Uma casa da grade de entrada -> ('cor', -1/0/1) ou ('pista', tupla)."""
    if v is None or v == DESCONHECIDA or v == ".":
        return "cor", DESCONHECIDA
    if v == 0 or v == "x":
        return "cor", BRANCA
    if v == 1 or v == "#":
        return "cor", PRETA
    return "pista", normalizar_pista(v)


def ler_texto(texto):
    """Texto -> grade. Uma linha por linha do tabuleiro, casas separadas por espaços:
        .  desconhecida    #  preta    x  branca
        3   1,3   ?   3,?   pista (números separados por vírgula; ? = bloco de tamanho qualquer)
    """
    linhas = [ln.split() for ln in texto.strip().splitlines() if ln.strip()]
    if len({len(ln) for ln in linhas}) != 1:
        raise ValueError("todas as linhas precisam ter o mesmo número de casas")
    return [[None if t == "." else 0 if t == "x" else 1 if t == "#" else normalizar_pista(t) for t in ln]
            for ln in linhas]


def para_texto(grade):
    """Grade -> texto no mesmo formato de ler_texto (alinhado em colunas)."""
    def casa(v):
        if isinstance(v, tuple):
            return ",".join(str(t) for t in v)
        return {None: ".", 0: "x", 1: "#"}[v]
    celulas = [[casa(v) for v in linha] for linha in grade]
    largura = max(len(c) for linha in celulas for c in linha)
    return "\n".join(" ".join(c.rjust(largura) for c in linha) for linha in celulas)


def ler_json_frontend(tabuleiro):
    """Um tabuleiro do boards.json do frontend -> grade.

    Formato: {"width": W, "height": H, "cells": [{"type": "clue"|"unknown", "label": "1 3"}, ...]}
    (células linha a linha; a pista "?" aparece como "-").
    """
    w, h = tabuleiro["width"], tabuleiro["height"]
    grade = [[None] * w for _ in range(h)]
    for idx, cel in enumerate(tabuleiro["cells"]):
        if cel.get("type") == "clue":
            grade[idx // w][idx % w] = normalizar_pista(cel.get("label", ""))
    return grade


# ----------------------------------------------------------------------
# Estado do tabuleiro
# ----------------------------------------------------------------------

class Tabuleiro:
    """Estado de um tabuleiro: cores das casas e domínios das pistas.

    cor[r][c]       DESCONHECIDA (-1), BRANCA (0) ou PRETA (1). Casas de pista são BRANCAS.
    pistas          {(r, c): tupla da pista}
    dominios        {(r, c) da pista: tupla de padrões que ainda servem}
    desconhecidas   conjunto das casas livres ainda sem cor
    deducoes        [(r, c, cor, regra), ...] tudo o que foi decidido pelas regras

    Normalmente não é preciso usar esta classe direto: use ac3() ou, para as
    três regras, tapa_motor.aplicar_motor() / tapa_motor.MotorDeterministico.
    """

    def __init__(self, grade):
        if not grade or not grade[0]:
            raise ValueError("grade vazia")
        self.linhas, self.colunas = len(grade), len(grade[0])
        if any(len(linha) != self.colunas for linha in grade):
            raise ValueError("todas as linhas precisam ter o mesmo número de casas")
        self.cor = [[DESCONHECIDA] * self.colunas for _ in range(self.linhas)]
        self.pistas = {}
        for r, linha in enumerate(grade):
            for c, v in enumerate(linha):
                tipo, valor = _ler_casa(v)
                if tipo == "pista":
                    self.pistas[(r, c)] = valor
                    self.cor[r][c] = BRANCA  # pistas nunca são pintadas
                else:
                    self.cor[r][c] = valor
        self.desconhecidas = {(r, c) for r in range(self.linhas) for c in range(self.colunas)
                              if self.cor[r][c] == DESCONHECIDA}
        self.deducoes = []

        # Anel de cada pista (None = fora do tabuleiro) e, para cada casa, as
        # pistas que a enxergam e a posição dela no anel de cada uma.
        self.anel = {}
        self.pistas_da_casa = {}
        for (r, c) in self.pistas:
            anel = []
            for i, (dr, dc) in enumerate(ANEL):
                rr, cc = r + dr, c + dc
                dentro = 0 <= rr < self.linhas and 0 <= cc < self.colunas
                anel.append((rr, cc) if dentro else None)
                if dentro:
                    self.pistas_da_casa.setdefault((rr, cc), []).append((r, c))
            self.anel[(r, c)] = anel

        # Domínio inicial: padrões válidos que não pintam posições fora do tabuleiro.
        self.dominios = {
            pos: tuple(p for p in padroes_validos(pista)
                       if all(casa is not None or p[i] == BRANCA for i, casa in enumerate(self.anel[pos])))
            for pos, pista in self.pistas.items()}

    def definir(self, r, c, cor, regra="externa"):
        """Muda a cor de uma casa (sem propagar) e registra a dedução."""
        self.cor[r][c] = cor
        self.desconhecidas.discard((r, c))
        self.deducoes.append((r, c, cor, regra))

    def revisar_pista(self, pos):
        """Passo "revisar" do AC-3 para a pista em pos.

        Devolve None se houve contradição (nenhum padrão serve); senão, a lista
        de (r, c, cor) das casas que ficaram decididas (ainda NÃO aplicadas).
        """
        cor = self.cor
        anel = self.anel[pos]
        conhecidas = [(i, cor[casa[0]][casa[1]]) for i, casa in enumerate(anel)
                      if casa is not None and cor[casa[0]][casa[1]] != DESCONHECIDA]
        dominio = self.dominios[pos]
        novo = tuple(p for p in dominio if all(p[i] == v for i, v in conhecidas))
        if not novo:
            return None
        if len(novo) != len(dominio):
            self.dominios[pos] = novo
        decididas = []
        for i, casa in enumerate(anel):
            if casa is None or cor[casa[0]][casa[1]] != DESCONHECIDA:
                continue
            primeiro = novo[0][i]
            if all(p[i] == primeiro for p in novo):
                decididas.append((casa[0], casa[1], primeiro))
        return decididas

    def grade(self):
        """Grade no formato de entrada: None / 0 / 1 / tupla da pista."""
        return [[self.pistas.get((r, c), None if self.cor[r][c] == DESCONHECIDA else self.cor[r][c])
                 for c in range(self.colunas)] for r in range(self.linhas)]

    def salvar(self):
        """Foto do estado, para desfazer depois (backtracking)."""
        return ([linha[:] for linha in self.cor], dict(self.dominios), set(self.desconhecidas), len(self.deducoes))

    def restaurar(self, foto):
        cor, dominios, desconhecidas, n = foto
        self.cor = [linha[:] for linha in cor]
        self.dominios = dict(dominios)
        self.desconhecidas = set(desconhecidas)
        del self.deducoes[n:]


@dataclass
class Resultado:
    """Resultado de ac3() e de tapa_motor.aplicar_motor()."""
    ok: bool                                       # False = contradição
    grade: list                                    # None / 0 / 1 / tupla da pista
    deducoes: list = field(default_factory=list)   # [(r, c, cor, regra), ...]
    desconhecidas: int = 0                         # casas livres ainda sem cor
    dominios: dict = field(default_factory=dict)   # {(r, c) da pista: padrões restantes}

    @property
    def resolvido(self):
        return self.ok and self.desconhecidas == 0

    def __str__(self):
        situacao = "CONTRADIÇÃO" if not self.ok else (
            "resolvido" if self.desconhecidas == 0 else f"{self.desconhecidas} casas sem cor")
        return f"{para_texto(self.grade)}\n({len(self.deducoes)} deduções; {situacao})"


# ----------------------------------------------------------------------
# AC-3
# ----------------------------------------------------------------------

def propagar_pistas(tab, fila=None):
    """AC-3 só nas pistas, até o ponto fixo. Devolve False se houver contradição.

    fila: pistas por onde começar (None = todas). Depois de decidir uma casa
    por fora, basta começar pelas pistas que a enxergam: tab.pistas_da_casa[(r, c)].
    """
    if fila is None:
        fila = list(tab.pistas)
    fila = deque(fila)
    na_fila = set(fila)
    while fila:
        pos = fila.popleft()
        na_fila.discard(pos)
        decididas = tab.revisar_pista(pos)
        if decididas is None:
            return False
        for r, c, cor in decididas:
            if tab.cor[r][c] != DESCONHECIDA:
                continue  # já decidida por outra pista nesta mesma revisão
            tab.definir(r, c, cor, "AC-3")
            for outra in tab.pistas_da_casa.get((r, c), ()):
                if outra not in na_fila:
                    na_fila.add(outra)
                    fila.append(outra)
    return True


def ac3(grade):
    """Roda o AC-3 nas pistas de uma grade e devolve um Resultado.

    grade: lista de linhas (ver o topo do arquivo). Casas já decididas (0/1)
    são respeitadas. A grade de entrada não é modificada.
    """
    tab = grade if isinstance(grade, Tabuleiro) else Tabuleiro(grade)
    ok = propagar_pistas(tab)
    return Resultado(ok=ok, grade=tab.grade(), deducoes=list(tab.deducoes),
                     desconhecidas=len(tab.desconhecidas), dominios=dict(tab.dominios))


if __name__ == "__main__":
    # tabuleiro grid-medium-7-2xm68, do GridPuzzle
    exemplo = ler_texto("""
        2  .  .  .  .  .  .
        .  .  .  .  .  .  .
        .  .  1  .  .  5  .
        2  .  .  3  .  .  .
        .  . 1,1 .  .  .  .
        .  . 1,1,3 . 2,3 . .
        .  .  .  .  .  .  .
    """)
    print(ac3(exemplo))
