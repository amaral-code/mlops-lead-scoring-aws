"""python -m treino.comparar a.json b.json: os dois modelos dão a mesma chance em todos os leads? (o último dígito muda entre sistemas)"""
import sys
from pathlib import Path

from servico import modelo

from . import dados as D
from .treinar import registros

if __name__ == "__main__":
    a, b = (modelo.carregar(Path(x)) for x in sys.argv[1:])
    maior = max(abs(modelo.chance(a, x) - modelo.chance(b, x)) for x in registros(D.leads()))
    print(f"maior diferença: {maior:.2e}")
    raise SystemExit(maior > 1e-6)
