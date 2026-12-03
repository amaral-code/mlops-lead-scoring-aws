"""python -m treino.simular: alarme falso e detecção do monitor de drift, pelo protocolo. Escreve docs/drift.md."""
import random

from servico import drift, modelo

from . import dados as D
from .treinar import RAIZ, registros

JANELAS, TAMANHOS = 500, (50, 200)


def trocar(campo, valor, fracao):
    def f(x, rng):
        return {**x, campo: valor} if rng.random() < fracao else x
    return f


CENARIOS = {
    "nada": lambda x, r: x,
    "canal": trocar("channel", "google_ads", 0.3),
    "porte": trocar("company_size", "não informado", 0.3),
    "demo": trocar("requested_demo", 0, 1),
    "visitas": lambda x, r: {**x, "page_views": x["page_views"] * 2},
    "setor": trocar("industry", "Tecnologia", 0.1),
    # a conversão cai pela metade, mas nada do que o monitor lê muda
    "conceito": lambda x, r: x,
}


def com_chance(m, leads):
    return [{**x, "chance": modelo.chance(m, x)} for x in leads]


def simular(m, leads, janelas=JANELAS, tamanhos=TAMANHOS) -> list[dict]:
    saida = []
    for n in tamanhos:
        limites = drift.cortes(m, n)
        fixos = dict.fromkeys(limites, 0.2)
        for i, (nome, mudar) in enumerate(CENARIOS.items()):
            rng = random.Random(1900 + i)
            calibrado = fixo = 0
            for _ in range(janelas):
                c = drift.comparar(m, com_chance(m, [mudar(x, rng) for x in rng.choices(leads, k=n)]), limites)
                calibrado += any(x["alarme"] for x in c.values())
                fixo += any(x["psi"] > fixos[v] for v, x in c.items())
            saida.append({"n": n, "cenario": nome, "calibrado": calibrado / janelas, "fixo": fixo / janelas})
    return saida


def meses(m) -> list[tuple]:
    d, saida = D.leads(), []
    for mes, g in d[d["created_date"] >= "2026-01-01"].groupby(d["created_date"].dt.to_period("M")):
        c = drift.comparar(m, com_chance(m, registros(g)), drift.cortes(m, len(g)))
        saida.append((str(mes), len(g), [v for v, x in c.items() if x["alarme"]], [v for v, x in c.items() if x["psi"] > 0.2], max(x["psi"] for x in c.values())))
    return saida


def main():
    m, leads = modelo.carregar(), registros(D.treino())
    r = simular(m, leads)
    s = ["# Drift\n", "Gerado por `python -m treino.simular`. Fração de janelas com pelo menos um alarme, em 500 por cenário.\n",
         "| Cenário | 50 leads, corte calibrado | 50 leads, PSI > 0,2 | 200 leads, corte calibrado | 200 leads, PSI > 0,2 |", "| --- | ---: | ---: | ---: | ---: |"]
    for nome in CENARIOS:
        v = [x for x in r if x["cenario"] == nome]
        s.append(f"| {nome} | " + " | ".join(f"{x[k]:.1%}".replace(".", ",") for x in v for k in ("calibrado", "fixo")) + " |")
    s += ["\n## Meses reais de 2026\n", "Sem gabarito: ninguém sabe se houve mudança.\n", "| Mês | Leads | Alarme calibrado | PSI > 0,2 | Maior PSI |", "| --- | ---: | --- | --- | ---: |"]
    s += [f"| {a} | {n} | {', '.join(c) or 'nenhum'} | {', '.join(f) or 'nenhum'} | {p:.3f} |".replace(f"{p:.3f}", f"{p:.3f}".replace(".", ",")) for a, n, c, f, p in meses(m)]
    (RAIZ / "docs/drift.md").write_text("\n".join(s) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
