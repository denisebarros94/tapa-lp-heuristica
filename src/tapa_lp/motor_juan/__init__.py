"""Motor determinístico e AC-3 de Juan Ramón Belchior de França Silva — VENDORIZADO.

Autor do motor: **Juan Ramón Belchior de França Silva**
(CT-208, Matemática Computacional, ITA, 2026).

Origem: repositório ``tapa-motor-deterministico``, publicado "como foi
distribuído, sem alterações". Os dois arquivos aqui são **cópias byte a byte**
do original (mesmo md5), preservadas assim de propósito:

    tapa_ac3.py    48b788f198595350d6144ad01c5ff226
    tapa_motor.py  d5aa93f6a94aced46cffbbe21c7a5388

Não edite os dois arquivos: qualquer correção ou adaptação deve ficar em
``tapa_lp/propagation_ac3.py`` (o adaptador), que é quem consome este pacote.

Por que existe este ``__init__``
--------------------------------
``tapa_motor.py`` faz ``from tapa_ac3 import ...`` — um import **absoluto**, que
só funciona com os dois módulos soltos no ``sys.path``. Como eles ficam dentro
de um pacote, este ``__init__`` carrega ``tapa_ac3`` primeiro, publica o alias
``sys.modules["tapa_ac3"]`` apenas durante a carga de ``tapa_motor`` e restaura
o estado anterior em seguida. Nada nos arquivos originais é alterado.

Interface pública
-----------------
    from tapa_lp.motor_juan import tapa_ac3, tapa_motor
    tapa_motor.MotorDeterministico, tapa_motor.aplicar_motor
    tapa_ac3.ler_texto, tapa_ac3.padroes_validos, tapa_ac3.Tabuleiro
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_DIR = Path(__file__).resolve().parent

# Nomes das dependências que os módulos originais importam de forma absoluta.
_ALIASES = ("tapa_ac3",)


def _carregar(nome: str, arquivo: str):
    """Executa um arquivo .py como submódulo deste pacote (sem tocar no arquivo)."""
    qualname = f"{__name__}.{nome}"
    if qualname in sys.modules:
        return sys.modules[qualname]
    spec = importlib.util.spec_from_file_location(qualname, _DIR / arquivo)
    if spec is None or spec.loader is None:  # pragma: no cover - ambiente quebrado
        raise ImportError(f"não foi possível carregar {arquivo}")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[qualname] = modulo
    spec.loader.exec_module(modulo)
    return modulo


# 1) carrega tapa_ac3 e publica o alias absoluto só até terminar o passo 2.
tapa_ac3 = _carregar("tapa_ac3", "tapa_ac3.py")

_estado_anterior = {nome: sys.modules.get(nome) for nome in _ALIASES}
for _nome in _ALIASES:
    sys.modules[_nome] = globals()[_nome]
try:
    tapa_motor = _carregar("tapa_motor", "tapa_motor.py")
finally:
    # restaura o sys.modules global: tapa_motor já guardou as referências de que precisa.
    for _nome, _anterior in _estado_anterior.items():
        if _anterior is None:
            sys.modules.pop(_nome, None)
        else:
            sys.modules[_nome] = _anterior

__all__ = ["tapa_ac3", "tapa_motor"]
