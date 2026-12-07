"""
tapa_motor.py — Motor determinístico do Tapa: AC-3 nas pistas + regra do 2x2 +
conectividade (pontos de articulação, algoritmo de Tarjan), até o ponto fixo.

Só usa a biblioteca padrão (Python 3.8+) e o tapa_ac3.py (que fica na mesma pasta).

Todas as regras são ABSOLUTAS: cada casa que o motor decide tem aquela cor em
TODA solução que estende o tabuleiro dado. Nada aqui é heurística ou chute.

USO RÁPIDO
----------
    from tapa_ac3 import ler_texto
    from tapa_motor import aplicar_motor

    # tabuleiro grid-medium-7-2xm68, do GridPuzzle
    r = aplicar_motor(ler_texto('''
        2  .  .  .  .  .  .
        .  .  .  .  .  .  .
        .  .  1  .  .  5  .
        2  .  .  3  .  .  .
        .  . 1,1 .  .  .  .
        .  . 1,1,3 . 2,3 . .
        .  .  .  .  .  .  .
    '''))
    print(r)            # grade + nº de deduções
    r.ok                # False = contradição (não há solução a partir daqui)
    r.resolvido         # True = não sobrou nenhuma casa sem cor
    r.grade             # None (desconhecida) / 0 (branca) / 1 (preta) / tupla (pista)
    r.deducoes          # [(linha, coluna, cor, regra), ...]; regra = 'AC-3', '2x2' ou 'conectividade'

    aplicar_motor(grade, regras=("ac3", "2x2"))   # escolhe quais regras usar

DENTRO DA SUA BUSCA (backtracking)
----------------------------------
    from tapa_motor import MotorDeterministico, PRETA, BRANCA

    m = MotorDeterministico(grade)
    if not m.propagar():                # raiz: aplica as regras em tudo
        ...                             # o tabuleiro não tem solução
    foto = m.salvar()
    if not m.decidir(r, c, PRETA):      # chute + propagação INCREMENTAL (só o que a casa afeta)
        m.restaurar(foto)               # desfaz o chute e tudo o que ele deduziu
        m.decidir(r, c, BRANCA)
    m.desconhecidas                     # casas ainda sem cor (conjunto de (r, c))
    m.resolvido()                       # sem casas sem cor e sem contradição = solução válida

AS TRÊS REGRAS
--------------
1. AC-3 nas pistas (tapa_ac3.py): apaga padrões incompatíveis; casa em que
   todos os padrões restantes concordam fica decidida.
2. 2x2: três pretas num quadrado 2x2 -> a quarta é branca; quatro = contradição.
3. Conectividade: considere o grafo das casas pretas e desconhecidas (vizinhança
   ortogonal). Como as pretas da solução formam uma região só:
     * pretas em pedaços diferentes do grafo -> contradição;
     * desconhecida que não alcança as pretas -> só pode ser BRANCA;
     * desconhecida que é ponto de articulação separando pretas -> tem de ser PRETA.
   Uma única busca em profundidade (Tarjan) acha tudo isso em O(N).

As regras locais (pistas e 2x2) ficam numa fila, como no AC-3: cada casa
decidida devolve à fila só as restrições que a envolvem. A conectividade olha
o tabuleiro todo, então só roda quando a fila esvazia e algo mudou.
"""
from collections import deque

from tapa_ac3 import (BRANCA, DESCONHECIDA, PRETA, Resultado, Tabuleiro,  # noqa: F401 (reexportados)
                      ler_json_frontend, ler_texto, para_texto)

REGRAS = ("ac3", "2x2", "conectividade")
_ORTOGONAIS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def deducoes_conectividade(tab, adj=None):
    """Regra da conectividade com o algoritmo de Tarjan, O(N).

    Devolve (ok, {(r, c): cor}). ok=False: as pretas já não podem se conectar.

    Uma DFS a partir de uma preta (a raiz) calcula, para cada casa u:
      disc[u]       ordem de descoberta;
      low[u]        menor disc alcançável pela subárvore de u com uma aresta de retorno;
      pretas[u]     quantas pretas há na subárvore de u.
    Se um filho v de p tem low[v] >= disc[p], a subárvore de v só se liga ao
    resto passando por p; se ela contém uma preta, p separa essa preta da raiz.
    """
    linhas, colunas = tab.linhas, tab.colunas
    if adj is None:
        adj = adjacencias(linhas, colunas)
    plana = [v for linha in tab.cor for v in linha]
    raiz, total_pretas = -1, 0
    for idx, v in enumerate(plana):
        if v == PRETA:
            total_pretas += 1
            if raiz < 0:
                raiz = idx
    if total_pretas == 0:
        return True, {}  # ainda não há pretas: nada a deduzir

    n = len(plana)
    disc = [-1] * n
    low = [0] * n
    pretas = [0] * n
    disc[raiz] = low[raiz] = 0
    pretas[raiz] = 1
    contador = 1
    articulacoes = set()
    # DFS iterativa (a recursiva estouraria a pilha em tabuleiros grandes).
    pilha = [(raiz, -1, iter(adj[raiz]))]
    while pilha:
        u, pai, vizinhos = pilha[-1]
        desceu = False
        for v in vizinhos:
            if plana[v] == BRANCA:
                continue
            if disc[v] < 0:  # aresta de árvore: desce para v
                disc[v] = low[v] = contador
                contador += 1
                pretas[v] = 1 if plana[v] == PRETA else 0
                pilha.append((v, u, iter(adj[v])))
                desceu = True
                break
            if v != pai and disc[v] < low[u]:  # aresta de retorno
                low[u] = disc[v]
        if desceu:
            continue
        pilha.pop()  # u terminou: repassa as informações para o pai
        if pai >= 0:
            low[pai] = min(low[pai], low[u])
            pretas[pai] += pretas[u]
            if low[u] >= disc[pai] and pretas[u] > 0 and plana[pai] == DESCONHECIDA:
                articulacoes.add(pai)

    if pretas[raiz] != total_pretas:
        return False, {}  # alguma preta ficou fora do alcance da raiz
    deducoes = {}
    for (r, c) in tab.desconhecidas:
        if disc[r * colunas + c] < 0:
            deducoes[(r, c)] = BRANCA
    for idx in articulacoes:
        deducoes[divmod(idx, colunas)] = PRETA
    return True, deducoes


def adjacencias(linhas, colunas):
    """Vizinhos ortogonais de cada casa, em índice linear r * colunas + c."""
    return [[(r + dr) * colunas + (c + dc) for dr, dc in _ORTOGONAIS
             if 0 <= r + dr < linhas and 0 <= c + dc < colunas]
            for r in range(linhas) for c in range(colunas)]


class MotorDeterministico:
    """Motor determinístico com propagação incremental, para usar numa busca.

    grade:  lista de linhas (formato do tapa_ac3) ou um tapa_ac3.Tabuleiro.
    regras: subconjunto de ("ac3", "2x2", "conectividade").
    """

    def __init__(self, grade, regras=REGRAS):
        desconhecidas = set(regras) - set(REGRAS)
        if desconhecidas:
            raise ValueError(f"regras desconhecidas: {sorted(desconhecidas)}; use {REGRAS}")
        self.tab = grade if isinstance(grade, Tabuleiro) else Tabuleiro(grade)
        self.regras = frozenset(regras)
        self._adj = adjacencias(self.tab.linhas, self.tab.colunas)

    # --- consulta ----------------------------------------------------
    @property
    def linhas(self):
        return self.tab.linhas

    @property
    def colunas(self):
        return self.tab.colunas

    @property
    def desconhecidas(self):
        """Conjunto das casas livres ainda sem cor (não modifique)."""
        return self.tab.desconhecidas

    @property
    def deducoes(self):
        return self.tab.deducoes

    def cor(self, r, c):
        return self.tab.cor[r][c]

    def grade(self):
        return self.tab.grade()

    def resolvido(self):
        """True se não sobrou casa sem cor. Se a última propagação devolveu True,
        a grade é então uma solução válida (todas as regras foram conferidas)."""
        return not self.tab.desconhecidas

    def resultado(self, ok=True):
        return Resultado(ok=ok, grade=self.grade(), deducoes=list(self.tab.deducoes),
                         desconhecidas=len(self.tab.desconhecidas), dominios=dict(self.tab.dominios))

    # --- desfazer (backtracking) -----------------------------------------
    def salvar(self):
        """Foto do estado (cores, domínios das pistas e deduções)."""
        return self.tab.salvar()

    def restaurar(self, foto):
        """Volta para uma foto de salvar(). A mesma foto pode ser usada várias vezes."""
        self.tab.restaurar(foto)

    # --- propagação --------------------------------------------------
    def decidir(self, r, c, cor):
        """Põe a cor na casa (r, c) e propaga só a partir dela. False = contradição.

        Em caso de contradição o estado fica pela metade: use restaurar().
        """
        if (r, c) in self.tab.pistas:
            raise ValueError(f"({r}, {c}) é uma pista")
        atual = self.tab.cor[r][c]
        if atual != DESCONHECIDA:
            return atual == cor
        self.tab.definir(r, c, cor, "decisão")
        return self.propagar([(r, c)])

    def propagar(self, casas_alteradas=None):
        """Aplica as regras até nada mais mudar. Devolve False se houver contradição.

        casas_alteradas=None: revisa todas as restrições (use na raiz ou depois
        de mudar várias casas por fora). Com uma lista de casas, começa só pelas
        restrições que as envolvem: o resto já estava em ponto fixo (MAC).
        """
        tab = self.tab
        usa_ac3 = "ac3" in self.regras
        usa_2x2 = "2x2" in self.regras
        usa_conect = "conectividade" in self.regras
        fila_pistas, fila_quadrados = deque(), deque()
        na_fila_pistas, na_fila_quadrados = set(), set()
        conectividade_pendente = True

        def enfileirar(r, c):
            if usa_ac3:
                for pos in tab.pistas_da_casa.get((r, c), ()):
                    if pos not in na_fila_pistas:
                        na_fila_pistas.add(pos)
                        fila_pistas.append(pos)
            if usa_2x2:
                for q in self._quadrados_de(r, c):
                    if q not in na_fila_quadrados:
                        na_fila_quadrados.add(q)
                        fila_quadrados.append(q)

        if casas_alteradas is None:
            if usa_ac3:
                fila_pistas.extend(tab.pistas)
                na_fila_pistas.update(tab.pistas)
            if usa_2x2:
                fila_quadrados.extend((r, c) for r in range(tab.linhas - 1) for c in range(tab.colunas - 1))
                na_fila_quadrados.update(fila_quadrados)
        else:
            for r, c in casas_alteradas:
                enfileirar(r, c)

        def aplicar(r, c, cor, regra):
            nonlocal conectividade_pendente
            tab.definir(r, c, cor, regra)
            enfileirar(r, c)
            conectividade_pendente = True

        while True:
            # Regras locais (baratas) primeiro, até a fila esvaziar.
            while fila_quadrados or fila_pistas:
                if fila_quadrados:
                    q = fila_quadrados.popleft()
                    na_fila_quadrados.discard(q)
                    ok, branca = self._revisar_2x2(*q)
                    if not ok:
                        return False
                    if branca is not None:
                        aplicar(branca[0], branca[1], BRANCA, "2x2")
                else:
                    pos = fila_pistas.popleft()
                    na_fila_pistas.discard(pos)
                    decididas = tab.revisar_pista(pos)
                    if decididas is None:
                        return False
                    for r, c, cor in decididas:
                        if tab.cor[r][c] == DESCONHECIDA:
                            aplicar(r, c, cor, "AC-3")
            # Conectividade (olha o tabuleiro todo) só quando algo mudou.
            if not usa_conect or not conectividade_pendente:
                return True
            conectividade_pendente = False
            ok, deducoes = deducoes_conectividade(tab, self._adj)
            if not ok:
                return False
            for (r, c), cor in deducoes.items():
                aplicar(r, c, cor, "conectividade")

    # --- regra do 2x2 ------------------------------------------------
    def _quadrados_de(self, r, c):
        """Cantos superiores esquerdos dos (até 4) quadrados 2x2 que contêm (r, c)."""
        for qr in (r - 1, r):
            for qc in (c - 1, c):
                if 0 <= qr < self.tab.linhas - 1 and 0 <= qc < self.tab.colunas - 1:
                    yield (qr, qc)

    def _revisar_2x2(self, r, c):
        """(ok, casa que tem de ser branca ou None) para o quadrado com canto em (r, c)."""
        cor = self.tab.cor
        pretas, desconhecidas = 0, []
        for (a, b) in ((r, c), (r + 1, c), (r, c + 1), (r + 1, c + 1)):
            if cor[a][b] == PRETA:
                pretas += 1
            elif cor[a][b] == DESCONHECIDA:
                desconhecidas.append((a, b))
        if pretas == 4:
            return False, None
        if pretas == 3 and len(desconhecidas) == 1:
            return True, desconhecidas[0]
        return True, None


def aplicar_motor(grade, regras=REGRAS):
    """Aplica o motor determinístico a uma grade e devolve um Resultado.

    É a função "estado do tabuleiro -> tabuleiro com mais casas preenchidas".
    A grade de entrada não é modificada.
    """
    motor = MotorDeterministico(grade, regras)
    ok = motor.propagar()
    return motor.resultado(ok)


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
    print("Só AC-3 (pistas):")
    print(aplicar_motor(exemplo, regras=("ac3",)))
    print("\nMotor completo (AC-3 + 2x2 + conectividade):")
    print(aplicar_motor(exemplo))
