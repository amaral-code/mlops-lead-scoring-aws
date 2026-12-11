"""O modelo em JSON, lido sem scikit-learn. Mesma conta do projeto 14."""
import json
import math
from bisect import bisect_right
from pathlib import Path

ARQUIVO = Path(__file__).parents[1] / "modelo/modelo.json"
NOME = {"requested_demo": "pedido de demo", "channel": "canal", "company_size": "porte", "seniority": "cargo", "industry": "setor",
        "page_views": "visitas ao site", "email_opens": "e-mails abertos", "attended_webinar": "webinar"}
CANAL = {"google_ads": "Google Ads", "linkedin_ads": "LinkedIn Ads", "email": "e-mail", "webinar": "webinar", "evento": "evento",
         "indicacao": "indicação", "organico": "orgânico"}


def carregar(arq: Path = ARQUIVO) -> dict:
    return json.loads(arq.read_text(encoding="utf-8"))


def contribuicoes(m: dict, lead: dict) -> dict[str, float]:
    """Quanto cada entrada soma no log da chance, em relação à média do treino (SHAP da logística)."""
    c = {}
    for e in m["entradas"]:
        if e in m["categorias"]:
            # categoria desconhecida: zero em todas as colunas, como o OneHotEncoder(handle_unknown="ignore")
            c[e] = m["categorias"][e].get(lead[e], 0.0) - m["medias"][e]
        else:
            n = m["numericas"][e]
            c[e] = n["coef"] * (lead[e] - n["media"]) / n["desvio"]
    return c


def chance(m: dict, lead: dict) -> float:
    z = m["base"] + sum(contribuicoes(m, lead).values())
    return 1 / (1 + math.exp(-z))


def faixa(m: dict, p: float) -> str:
    # o corte é a chance de um lead do treino: no último bit, Windows e Lambda discordavam da faixa dele
    p += 1e-9
    return "Quente" if p >= m["cortes"]["quente"] else "Morno" if p >= m["cortes"]["morno"] else "Frio"


def _texto(e: str, x) -> str:
    if e == "requested_demo":
        return "pediu demo" if x else "não pediu demo"
    if e == "attended_webinar":
        return "participou de webinar" if x else "não participou de webinar"
    if e in ("page_views", "email_opens"):
        return f"{x} {NOME[e]}"
    return f"{NOME[e]} {CANAL.get(x, x)}"


def motivos(m: dict, lead: dict, n: int = 3) -> list[str]:
    c = contribuicoes(m, lead)
    # sorted é estável: empate fica na ordem das entradas, como no projeto 14
    return [f"{'+' if c[e] > 0 else '-'} {_texto(e, lead[e])}" for e in sorted(c, key=lambda e: -abs(c[e]))[:n]]


def avisos(m: dict, lead: dict) -> list[str]:
    s = [f"{NOME[e]} que o modelo não conhece" for e in m["categorias"] if lead[e] not in m["categorias"][e]]
    return s + [f"{NOME[e]} acima do que o modelo já viu" for e in m["numericas"] if lead[e] > m["limites"][e]]


def chance_hoje(m: dict, p: float, dias: int) -> float:
    """Chance de converter de um lead aberto há `dias` sem converter: Bayes sobre a chance de entrada, como no projeto 14
    v1.1.0. Quem converte converte cedo (mediana de 17 dias): aos 60 dias sobra 1,6% da chance de entrada."""
    s = 1 - bisect_right(m["dias_ate_converter"], dias) / len(m["dias_ate_converter"])
    return p * s / (1 - p + p * s)


def pontuar(m: dict, lead: dict) -> dict:
    """Sem `dias_em_aberto`, a chance é a da entrada do lead; com ele, a de hoje."""
    p0 = chance(m, lead)
    dias = lead.get("dias_em_aberto")
    p = p0 if dias is None else chance_hoje(m, p0, dias)
    mot = ([f"- aberto há {dias} dias"] if dias is not None and dias > 30 else []) + motivos(m, lead)
    return {"score": round(p * 100), "chance": round(p, 6), "chance_na_entrada": round(p0, 6), "faixa": faixa(m, p),
            "motivos": mot, "avisos": avisos(m, lead)}
