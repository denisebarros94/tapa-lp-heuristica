"""Atualiza a apresentação "Heurísticas no Tapa" até o slide 14+.

O que este script faz (idempotente sobre o arquivo de entrada):

1. Corrige o slide 8 — o código usa IGUALDADE no elo padrão/célula
   (`x[v] = Σ_{p∋v} z[c,p]`), não `≥`. Reescreve R1–R6 fiéis a `lp_model.py`
   e ajusta a nota de que y/f/src são opcionais.
2. Corrige a notação da relaxação no slide 10 (`x[v], z[c,p] ∈ [0,1]`).
3. Insere dois slides novos depois do passo a passo (posição 15):
   · "Entradas e saídas do modelo PL"
   · "Do fluxograma ao código" (mapa etapa → função → arquivo:linhas)
4. Atualiza o roteiro (slide 2) e renumera todos os rodapés.

Uso:
    python scripts/atualizar_slides.py entrada.pptx -o saida.pptx
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

# ----------------------------------------------------------------- paleta
INK = "17191C"
MUTED = "5A5D63"
FAINT = "8A8D92"
TEAL = "2D6E6B"
DTEAL = "1F5451"
BLUE = "2A6FDB"
GREEN = "1E874B"
PURPLE = "6A548A"
RED = "8A3A3A"
AMBER = "8A6314"
BG = "FBFAF7"
CARD = "F2EDE0"
CARD_AMB = "F7EDD5"
CARD_TEAL = "DCEBE9"
CARD_TEAL2 = "CFE3E1"
CARD_PURP = "E9E1EC"
CARD_RED = "F4E2E2"
CARD_GREEN = "DCEFDF"
WHITE = "FFFFFF"

L = 1143000            # margem esquerda do deck
FULL = 16002000        # largura útil
RIGHT_EDGE = L + FULL  # 17145000


# ------------------------------------------------------------ primitivas
def card(slide, x, y, w, h, fill=CARD, line=WHITE, line_w=12700, shape=MSO_SHAPE.RECTANGLE):
    sh = slide.shapes.add_shape(shape, Emu(x), Emu(y), Emu(w), Emu(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = RGBColor.from_string(fill)
    sh.line.color.rgb = RGBColor.from_string(line)
    sh.line.width = Emu(line_w)
    sh.shadow.inherit = False
    sh.text_frame.word_wrap = True
    return sh


def tb(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, name=None):
    """Caixa de texto. `paras` = lista de dicts {runs:[...], size, align, space_after, line}."""
    box = slide.shapes.add_textbox(Emu(x), Emu(y), Emu(w), Emu(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for i, p in enumerate(paras):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = p.get("align", PP_ALIGN.LEFT)
        if "space_before" in p:
            par.space_before = Pt(p["space_before"])
        if "space_after" in p:
            par.space_after = Pt(p["space_after"])
        if "line" in p:
            par.line_spacing = p["line"]
        for run in p["runs"]:
            r = par.add_run()
            r.text = run["t"]
            f = r.font
            f.name = run.get("font", "Inter")
            f.size = Pt(run.get("size", p.get("size", 18)))
            f.bold = run.get("bold", False)
            f.italic = run.get("italic", False)
            f.color.rgb = RGBColor.from_string(run.get("color", INK))
    return box


def P(*runs, size=18, align=None, space_before=0, space_after=6, line=None):
    d = {"runs": list(runs), "size": size, "space_before": space_before, "space_after": space_after}
    if align is not None:
        d["align"] = align
    if line is not None:
        d["line"] = line
    return d


def T(t, **kw):
    return {"t": t, **kw}


def set_bg(slide, color=BG):
    from lxml import etree
    ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    ns_a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    cSld = slide._element
    old = cSld.find(f"{{{ns_p}}}bg")
    if old is not None:
        cSld.remove(old)
    bg = etree.SubElement(cSld, f"{{{ns_p}}}bg")
    bgPr = etree.SubElement(bg, f"{{{ns_p}}}bgPr")
    solid = etree.SubElement(bgPr, f"{{{ns_a}}}solidFill")
    etree.SubElement(solid, f"{{{ns_a}}}srgbClr", val=color)
    etree.SubElement(bgPr, f"{{{ns_a}}}effectLst")
    # bg tem de ser o PRIMEIRO filho de cSld
    cSld.remove(bg)
    cSld.insert(0, bg)


def _rodape(slide, texto: str, size=16.5):
    """Cria a caixa de rodapé no mesmo lugar dos slides originais."""
    box = slide.shapes.add_textbox(Emu(16954805), Emu(9620402), Emu(1143000), Emu(267005))
    tf = box.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    par = tf.paragraphs[0]
    par.alignment = PP_ALIGN.RIGHT
    r = par.add_run()
    r.text = texto
    r.font.name = "Inter"
    r.font.size = Pt(size)
    r.font.color.rgb = RGBColor.from_string(FAINT)


def set_footer(slide, page: int, total: int):
    """Reescreve o rodapé 'NN / MM'. Se o slide não tiver um, cria."""
    for sh in slide.shapes:
        if not sh.has_text_frame:
            continue
        for par in sh.text_frame.paragraphs:
            for run in par.runs:
                if re.fullmatch(r"\d+\s*/\s*\d+", run.text.strip()):
                    run.text = f"{page:02d} / {total}"
                    return True
    _rodape(slide, f"{page:02d} / {total}")
    return True


def move_slide(prs, old_index: int, new_index: int):
    lst = prs.slides._sldIdLst
    ids = list(lst)
    el = ids[old_index]
    lst.remove(el)
    lst.insert(new_index, el)


# ------------------------------------------------------ correções pontuais
def _apagar_par(par):
    """Remove um parágrafo do text frame (o <a:p> do XML)."""
    el = par._p
    el.getparent().remove(el)


def _run(par, texto, fonte="Inter", tamanho=19.5, negrito=False, cor=INK, sub=False):
    r = par.add_run()
    r.text = texto
    r.font.name = fonte
    r.font.size = Pt(tamanho)
    r.font.bold = negrito
    r.font.color.rgb = RGBColor.from_string(cor)
    if sub:
        # subscrito de verdade no OOXML (aplica o mesmo que o botão do PowerPoint)
        r.font._rPr.set("baseline", "-25000")
    return r


def corrigir_slide_8(prs):
    """R1–R6 fiéis ao modelo de lp_model.py (o elo padrão/célula é igualdade)."""
    s = prs.slides[7]
    for sh in s.shapes:
        if not sh.has_text_frame:
            continue
        txt = sh.text_frame.text
        if txt.startswith("R1"):
            tf = sh.text_frame
            tf.clear()
            # (rótulo, [(texto, fonte, subscrito), ...]) — Georgia marca a matemática
            linhas = [
                ("R1 · ", [("Σ", "Georgia", False), ("p", "Georgia", True),
                           (" z[c,p] = 1", "Georgia", False),
                           (" por pista — igualdade, não ≥.", "Inter", False)]),
                ("R2 · ", [("Elo padrão/célula: ", "Inter", False), ("x[v] = Σ", "Georgia", False),
                           ("p ∋ v", "Georgia", True), (" z[c,p]", "Georgia", False),
                           (" — igualdade, não ≥.", "Inter", False)]),
                ("R3 · ", [("Pista branca: ", "Inter", False), ("x[c] = 0", "Georgia", False),
                           (".", "Inter", False)]),
                ("R4 · ", [("Sem 2×2 preto: ", "Inter", False), ("Σ x ≤ 3", "Georgia", False),
                           (" em cada bloco.", "Inter", False)]),
                ("R5 · ", [("Conectividade (opcional): ", "Inter", False),
                           ("Σ y = 1, y ≤ x", "Georgia", False),
                           (", fluxo nas pontas.", "Inter", False)]),
                ("R6 · ", [("Objetivo só de desempate: ", "Inter", False),
                           ("min Σ x", "Georgia", False), (".", "Inter", False)]),
            ]
            for i, (rot, pedacos) in enumerate(linhas):
                par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                par.space_after = Pt(7)
                par.line_spacing = 1.06
                _run(par, rot, "Inter", 18, True, TEAL)
                for corpo, fonte, sub in pedacos:
                    _run(par, corpo, fonte, 18, False, INK, sub)
            # nomes reais das restrições em lp_model.py, para amarrar slide ↔ código
            par = tf.add_paragraph()
            par.space_before = Pt(10)
            par.line_spacing = 1.05
            _run(par, "nomes no código · ", "Inter", 13.5, False, FAINT)
            _run(par, "padrao_um_* · elo_* · pista_branca_* · sem_2x2_* · uma_raiz",
                 "Georgia", 13.5, False, FAINT)

        elif txt.startswith("x[v]") and "src[i]" in txt:
            # Card "Variáveis": um único text frame com 7 parágrafos.
            tf = sh.text_frame
            tf.clear()
            blocos = [
                [("x[v]", "Georgia", TEAL), (" binária · 1 = célula preta.", "Inter", INK)],
                [("z[c, p]", "Georgia", TEAL),
                 (" binária · 1 = padrão p escolhido no anel da pista ", "Inter", INK),
                 ("c", "Georgia", INK), (".", "Inter", INK)],
                [("y[i], f[a], src[i]", "Georgia", TEAL),
                 (" só com ", "Inter", INK),
                 ("connectivity_lp=True", "Georgia", TEAL),
                 (" — fluxo e raiz; desligado por padrão (caro e frouxo).", "Inter", INK)],
            ]
            for i, pedacos in enumerate(blocos):
                par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                par.space_after = Pt(13 if i < len(blocos) - 1 else 0)
                par.line_spacing = 1.08
                for corpo, fonte, cor in pedacos:
                    _run(par, corpo, fonte, 19.5, False, cor)


def corrigir_slide_10(prs):
    s = prs.slides[9]
    for sh in s.shapes:
        if not sh.has_text_frame:
            continue
        if sh.text_frame.text.strip().startswith("Relaxação. Trocar binário"):
            tf = sh.text_frame
            tf.clear()
            blocos = [
                ("Relaxação. ", "Trocar {0,1} por x[v], z[c,p] ∈ [0, 1]. O conjunto viável cresce — toda prova de inviabilidade continua válida."),
                ("Probing. ", "Para cada célula candidata, resolver a PL duas vezes, com x[v] = 1 e x[v] = 0."),
                ("Se um lado for Infeasible, ", "o outro está provado."),
            ]
            for i, (rot, corpo) in enumerate(blocos):
                par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                par.space_after = Pt(14)
                par.line_spacing = 1.08
                r = par.add_run()
                r.text = rot
                r.font.name = "Inter"
                r.font.size = Pt(21.5)
                r.font.bold = True
                r.font.color.rgb = RGBColor.from_string(DTEAL)
                r2 = par.add_run()
                r2.text = corpo
                r2.font.name = "Inter"
                r2.font.size = Pt(21.5)
                r2.font.color.rgb = RGBColor.from_string(INK)


def atualizar_roteiro(prs):
    s = prs.slides[1]
    for sh in s.shapes:
        if not sh.has_text_frame:
            continue
        txt = sh.text_frame.text
        if "Slides 5" in txt:
            tf = sh.text_frame
            tf.clear()
            linhas = ["Padrões · Propagação", "Modelo PLIM · entradas e saídas",
                      "Relaxação + probing · ramificação", "Fluxograma · mapa do código",
                      "Slides 5 – 16"]
            for i, linha in enumerate(linhas):
                par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                par.space_after = Pt(6)
                r = par.add_run()
                r.text = linha
                r.font.name = "Inter"
                r.font.size = Pt(19.5)
                r.font.bold = i == len(linhas) - 1
                r.font.color.rgb = RGBColor.from_string(MUTED if i < len(linhas) - 1 else TEAL)
        elif "Slides 15" in txt:
            tf = sh.text_frame
            tf.clear()
            linhas = ["Otimizações do motor", "Tabelas e gráficos comparativos",
                      "Slides 17 – 25"]
            for i, linha in enumerate(linhas):
                par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                par.space_after = Pt(6)
                r = par.add_run()
                r.text = linha
                r.font.name = "Inter"
                r.font.size = Pt(19.5)
                r.font.bold = i == len(linhas) - 1
                r.font.color.rgb = RGBColor.from_string(MUTED if i < len(linhas) - 1 else TEAL)


# ------------------------------------------------------- slide novo: E/S
def slide_entradas_saidas(prs):
    blank = prs.slide_layouts[0]
    s = prs.slides.add_slide(blank)
    set_bg(s)

    tb(s, L, 1000000, 9000000, 400000,
       [P(T("o que entra, o que sai", size=16.5, bold=True, color=TEAL))])
    tb(s, L, 1561795, FULL, 1047902,
       [P(T("Entradas e saídas", size=63, bold=True, color=INK),
          T(" do modelo PL", size=63, bold=True, italic=True, color=TEAL))])
    tb(s, L, 2857500, FULL, 476402,
       [P(T("O tabuleiro entra uma vez. O que sai são três respostas diferentes — "
            "e só uma delas prova alguma coisa.", size=21.75, color=MUTED))])

    # ---------------- coluna ENTRA
    card(s, L, 3690000, 7810805, 3850000, fill=CARD)
    xi = L + 381000
    wi = 7810805 - 762000
    tb(s, xi, 3690000 + 300000, wi, 320000,
       [P(T("ENTRA · uma vez, na construção", size=22.5, bold=True, color=AMBER))])
    tb(s, xi, 3690000 + 900000, wi, 2700000, [
        P(T("Puzzle(rows, cols, clues)", font="Georgia", size=18, color=TEAL),
          T("  →  N = rows × cols colunas ", size=18),
          T("x", font="Georgia", size=18, color=TEAL),
          T(", uma por célula.", size=18), space_after=13, line=1.08),
        P(T("clues", font="Georgia", size=18, color=TEAL),
          T("  →  |P(c)| colunas ", size=18),
          T("z", font="Georgia", size=18, color=TEAL),
          T(" por pista: a tabela de padrões do anel (8 slots, 256 anéis).", size=18),
          space_after=13, line=1.08),
        P(T("values", font="Georgia", size=18, color=TEAL),
          T(" do nó  →  bounds de ", size=18),
          T("x", font="Georgia", size=18, color=TEAL),
          T(": preta [1,1] · branca [0,0] · livre [0,1].", size=18),
          space_after=13, line=1.08),
        P(T("O modelo é montado uma única vez com ", size=16.5, color=MUTED),
          T("addCols + addRows", font="Georgia", size=16.5, color=MUTED),
          T(". Em cada nó só ", size=16.5, color=MUTED),
          T("changeColsBounds", font="Georgia", size=16.5, color=MUTED),
          T(" muda — a matriz nunca é reescrita.", size=16.5, color=MUTED),
          space_before=4, line=1.12),
    ])

    # ---------------- coluna SAI
    card(s, 9334195, 3690000, 7810805, 3850000, fill=CARD_TEAL)
    xr = 9334195 + 381000
    wr = 7810805 - 762000
    tb(s, xr, 3690000 + 300000, wr, 320000,
       [P(T("SAI · três respostas de naturezas diferentes", size=22.5, bold=True, color=DTEAL))])

    blocos = [
        ("solve()", "Optimal · Infeasible · Unknown",
         "o veredito de viabilidade do nó", "só Infeasible prova", RED),
        ("values()", "{v: x[v]} com x[v] ∈ [0, 1]",
         "valores reais, sem arredondar", "guia a ramificação; nunca prova", AMBER),
        ("probe()", "(viável, {célula: cor})",
         "“e se?” para cada célula candidata", "é daqui que saem as deduções", GREEN),
    ]
    yy = 3690000 + 900000
    for nome, assinatura, papel, regra, cor in blocos:
        tb(s, xr, yy, wr, 900000, [
            P(T(nome, font="Georgia", size=19.5, color=DTEAL),
              T("  →  ", size=19.5, color=MUTED),
              T(assinatura, font="Georgia", size=17.5, color=INK), space_after=4, line=1.05),
            P(T(papel, size=16.5, color=MUTED), space_after=3),
            P(T(regra, size=16.5, bold=True, color=cor), space_after=0),
        ])
        yy += 950000

    # ---------------- números medidos
    tb(s, L, 7690000, FULL, 400000,
       [P(T("Medido no 10×10 do dataset —  ", size=18, bold=True, color=INK),
          T("100 colunas x  +  88 colunas z  =  188 colunas   ·   182 linhas   ·   "
            "8,0 padrões por pista   ·   11 pistas", size=18, color=MUTED))])

    # ---------------- faixa: por que a dedução é válida
    card(s, L, 8180000, FULL, 1230000, fill=CARD_AMB)
    tb(s, L + 381000, 8180000 + 165000, FULL - 762000, 940000, [
        P(T("POR QUE UMA DEDUÇÃO PODE VIR DE UM “NÃO”", size=16, bold=True, color=AMBER),
          space_after=7),
        P(T("A relaxação contém todo o conjunto viável inteiro — qualquer tabuleiro válido "
            "satisfaz R1–R6. Se nem o superconjunto tem ponto com x[v] = 1, o conjunto "
            "inteiro também não tem: a célula é branca em toda solução. Já Optimal, "
            "timeout e status indefinido são “não sei” — nunca viram dedução.",
            size=15.5, color=INK), space_after=0, line=1.12),
    ])
    return s


# ------------------------------------------------- slide novo: mapa código
ETAPAS = [
    ("1", "Enumeração de padrões", AMBER, "patterns_for_clue", "patterns.py", "48–56"),
    ("2", "Propaga · ponto fixo", AMBER, "propagate / propagar", "propagation.py", "56–97"),
    ("3", "PL do nó viável?", TEAL, "TapaRelaxation.solve", "lp_model.py", "172–201"),
    ("4", "Probing · x[v]=1 / x[v]=0", DTEAL, "TapaRelaxation.probe", "lp_model.py", "209–248"),
    ("5", "Ponto fixo PL · propagação", TEAL, "lp_deduce (10 iterações)", "solver_lp.py", "184–209"),
    ("6", "completo? · saída integral", GREEN, "search → is_complete / integral_exit", "solver_lp.py", "263–276"),
    ("7", "Escolhe a célula · ramifica", PURPLE, "choose_branch", "solver_lp.py", "221–246"),
    ("", "BACKTRACK · seta tracejada", RED, "search devolve None; o laço tenta a outra cor", "solver_lp.py", "277–286"),
    ("8", "Verifica → solução", GREEN, "verify (as 4 regras rechecadas)", "verifier.py", "140–"),
]


def slide_mapa_codigo(prs):
    s = prs.slides.add_slide(prs.slide_layouts[0])
    set_bg(s)

    tb(s, L, 914400, 9000000, 400000,
       [P(T("onde cada caixa mora no código", size=16.5, bold=True, color=BLUE))])
    tb(s, L, 1352398, FULL, 991210,
       [P(T("Do fluxograma ao", size=63, bold=True, color=INK),
          T(" código", size=63, bold=True, italic=True, color=BLUE))])
    tb(s, L, 2438705, FULL, 438912,
       [P(T("Nove etapas do desenho, nove lugares no repositório — com os nomes reais "
            "e as faixas de linha.", size=21.75, color=MUTED))])

    x0, y0 = L, 3010205
    larguras = [850000, 5900000, 5000000, 4252000]
    alt_cab = 430000
    alt_lin = 505000
    n_lin = len(ETAPAS) + 1
    tabela = s.shapes.add_table(n_lin, 4, Emu(x0), Emu(y0),
                                Emu(sum(larguras)), Emu(alt_cab + alt_lin * len(ETAPAS))).table
    for i, w in enumerate(larguras):
        tabela.columns[i].width = Emu(w)
    tabela.rows[0].height = Emu(alt_cab)
    for i in range(1, n_lin):
        tabela.rows[i].height = Emu(alt_lin)

    cabecalhos = ["", "Etapa do fluxograma", "Função no código", "Arquivo · linhas"]
    for j, txt in enumerate(cabecalhos):
        cel = tabela.cell(0, j)
        cel.fill.solid()
        cel.fill.fore_color.rgb = RGBColor.from_string(CARD)
        cel.margin_left = cel.margin_right = Emu(70000)
        cel.margin_top = cel.margin_bottom = Emu(25000)
        cel.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cel.text_frame
        tf.word_wrap = True
        par = tf.paragraphs[0]
        par.alignment = PP_ALIGN.CENTER if j == 0 else PP_ALIGN.LEFT
        r = par.add_run()
        r.text = txt
        r.font.name = "Inter"
        r.font.size = Pt(15)
        r.font.bold = True
        r.font.color.rgb = RGBColor.from_string(MUTED)

    for i, (num, etapa, cor, func, arq, faixa) in enumerate(ETAPAS, start=1):
        valores = [
            (num, "Inter", 19.5, True, cor, PP_ALIGN.CENTER),
            (etapa, "Inter", 17.5, False, INK, PP_ALIGN.LEFT),
            (func, "Georgia", 16.5, False, INK, PP_ALIGN.LEFT),
            (f"{arq} : {faixa}", "Georgia", 16.5, False, DTEAL, PP_ALIGN.LEFT),
        ]
        for j, (txt, fonte, tam, negrito, cor, alin) in enumerate(valores):
            cel = tabela.cell(i, j)
            cel.fill.solid()
            cel.fill.fore_color.rgb = RGBColor.from_string(WHITE)
            cel.margin_left = cel.margin_right = Emu(70000)
            cel.margin_top = cel.margin_bottom = Emu(20000)
            cel.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cel.text_frame
            tf.word_wrap = True
            par = tf.paragraphs[0]
            par.alignment = alin
            r = par.add_run()
            r.text = txt
            r.font.name = fonte
            r.font.size = Pt(tam)
            r.font.bold = negrito
            r.font.color.rgb = RGBColor.from_string(cor)

    y_nota = y0 + alt_cab + alt_lin * len(ETAPAS) + 220000
    tb(s, L, y_nota, FULL, 700000, [
        P(T("As três caixas de decisão não têm código próprio: ", size=16.5, bold=True, color=INK),
          T("“contradição?” é o ", size=16.5, color=MUTED),
          T("raise Contradiction", font="Georgia", size=16.5, color=RED),
          T(" capturado em ", size=16.5, color=MUTED),
          T("search", font="Georgia", size=16.5, color=MUTED),
          T("; “PL do nó viável?” é o retorno de ", size=16.5, color=MUTED),
          T("solve()", font="Georgia", size=16.5, color=MUTED),
          T("; “completo?” é ", size=16.5, color=MUTED),
          T("is_complete()", font="Georgia", size=16.5, color=MUTED),
          T(".", size=16.5, color=MUTED), line=1.12),
    ])
    return s


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("-o", "--saida", required=True)
    a = ap.parse_args(argv)

    prs = Presentation(a.entrada)
    total_antes = len(prs.slides)

    corrigir_slide_8(prs)
    corrigir_slide_10(prs)
    atualizar_roteiro(prs)

    # dois slides novos, inseridos logo depois do passo a passo (índice 13 = slide 14)
    slide_entradas_saidas(prs)
    slide_mapa_codigo(prs)
    move_slide(prs, total_antes, 14)
    move_slide(prs, total_antes + 1, 15)

    total = len(prs.slides)
    for i, s in enumerate(prs.slides, start=1):
        set_footer(s, i, total)

    prs.save(a.saida)
    print(f"{total_antes} -> {total} slides | gravado em {a.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
