"""Compara as entradas e o score de uma janela com o treino (PSI), com corte que depende do tamanho da janela."""
import json
import math
import os
import random
from bisect import bisect_right
from datetime import UTC, datetime, timedelta

from . import modelo

SORTEIOS, FALSO = 5000, 0.01
MINIMO = 50


def grupo(ref: dict, x) -> str:
    """Categoria, ou a faixa do número. O que o treino não viu vira 'outro'."""
    if "bordas" in ref:
        # a borda é a chance de um lead do treino, e o registro guarda 6 casas: sem folga, ele cai no grupo vizinho
        return str(bisect_right(ref["bordas"], x + 1e-6))
    return str(x) if str(x) in ref["contagem"] else "outro"


def contar(ref: dict, valores) -> dict[str, int]:
    n = dict.fromkeys([*ref["contagem"], "outro"], 0)
    for x in valores:
        n[grupo(ref, x)] += 1
    return n


def psi(ref: dict[str, int], janela: dict[str, int]) -> float:
    """Soma meia contagem em cada grupo: grupo vazio não pode dar infinito."""
    k = len(janela)
    nr, nj = sum(ref.values()) + k / 2, sum(janela.values()) + k / 2
    s = 0.0
    for g, j in janela.items():
        a, b = (ref.get(g, 0) + 0.5) / nr, (j + 0.5) / nj
        s += (b - a) * math.log(b / a)
    return s


def corte(ref: dict, n: int, variaveis: int, sorteios: int = SORTEIOS) -> float:
    """PSI que só uma fração FALSO / variaveis das janelas sorteadas do treino passa."""
    rng = random.Random(19)
    grupos, pesos = list(ref["contagem"]), list(ref["contagem"].values())
    valores = []
    for _ in range(sorteios):
        c = dict.fromkeys([*grupos, "outro"], 0)
        for g in rng.choices(grupos, pesos, k=n):
            c[g] += 1
        valores.append(psi(ref["contagem"], c))
    valores.sort()
    return valores[min(sorteios - 1, math.ceil(sorteios * (1 - FALSO / variaveis)) - 1)]


def cortes(m: dict, n: int, sorteios: int = SORTEIOS) -> dict[str, float]:
    return {v: corte(r, n, len(m["referencia"]), sorteios) for v, r in m["referencia"].items()}


def comparar(m: dict, linhas: list[dict], limites: dict[str, float]) -> dict[str, dict]:
    s = {}
    for v, ref in m["referencia"].items():
        p = psi(ref["contagem"], contar(ref, (x[v] for x in linhas)))
        s[v] = {"psi": round(p, 4), "corte": round(limites[v], 4), "alarme": p > limites[v]}
    return s


def ler(s3, balde: str, dias: list[str], versao: str) -> list[dict]:
    """Só o que esta versão do modelo pontuou: misturar versões acusaria drift de score que não existe."""
    linhas = []
    for d in dias:
        for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=balde, Prefix=f"predicoes/data={d}/"):
            for o in pagina.get("Contents", []):
                for t in s3.get_object(Bucket=balde, Key=o["Key"])["Body"].read().decode().splitlines():
                    x = json.loads(t)
                    if x["versao"] == versao:
                        linhas.append(x)
    return linhas


def handler(evento, contexto):
    import boto3
    m = modelo.carregar()
    hoje = datetime.now(UTC).date()
    dias = [str(hoje - timedelta(days=i)) for i in range(1, 29)]
    linhas = ler(boto3.client("s3"), os.environ["BALDE"], dias, m["versao"])
    if len(linhas) < MINIMO:
        # pouca gente não é "sem drift": quem recebe precisa saber que não deu para dizer
        r = {"versao": m["versao"], "leads": len(linhas), "resultado": "poucos leads para dizer"}
        texto = f"Drift: só {len(linhas)} leads em 28 dias, menos que {MINIMO}."
    else:
        c = comparar(m, linhas, cortes(m, len(linhas)))
        ruins = [v for v, x in c.items() if x["alarme"]]
        r = {"versao": m["versao"], "leads": len(linhas), "resultado": "alarme" if ruins else "sem sinal", "variaveis": c}
        texto = f"Drift em {', '.join(ruins)} ({len(linhas)} leads)." if ruins else ""
    print(json.dumps(r, ensure_ascii=False))
    if texto and os.environ.get("TOPICO"):
        boto3.client("sns").publish(TopicArn=os.environ["TOPICO"], Subject="Score de leads", Message=texto)
    return r
