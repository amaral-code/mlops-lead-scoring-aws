"""Treina, registra no MLflow e escreve o modelo em JSON."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from servico import modelo as S

from . import dados as D

RAIZ = Path(__file__).parents[1]
C, DOBRAS, QUENTE, MORNO = 1.0, 5, 0.20, 0.50


def pipeline(c: float = C) -> Pipeline:
    return Pipeline([("colunas", ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), D.CATEGORICAS),
                                                    ("num", StandardScaler(), D.NUMERICAS)])),
                     ("modelo", LogisticRegression(max_iter=2000, C=c))])


def dobras(d):
    """d vem ordenado por data: cada dobra treina no passado e mede no trecho seguinte."""
    return TimeSeriesSplit(DOBRAS).split(d)


def registros(d) -> list[dict]:
    return [{e: (int(x) if e in D.NUMERICAS else x) for e, x in r.items()} for r in d[D.ENTRADAS].to_dict("records")]


def exportar(pipe: Pipeline, d) -> dict:
    col, log = pipe.named_steps["colunas"], pipe.named_steps["modelo"]
    cat, esc = col.named_transformers_["cat"], col.named_transformers_["num"]
    coefs, i, m = log.coef_[0], 0, {"entradas": D.ENTRADAS, "categorias": {}, "medias": {}, "numericas": {}, "limites": {}}
    x = col.transform(d[D.ENTRADAS])
    for e, valores in zip(D.CATEGORICAS, cat.categories_, strict=True):
        k = len(valores)
        m["categorias"][e] = {str(v): float(b) for v, b in zip(valores, coefs[i:i + k], strict=True)}
        m["medias"][e] = float(coefs[i:i + k] @ x[:, i:i + k].mean(axis=0))
        i += k
    for j, e in enumerate(D.NUMERICAS):
        m["numericas"][e] = {"coef": float(coefs[i + j]), "media": float(esc.mean_[j]), "desvio": float(esc.scale_[j])}
        m["limites"][e] = int(d[e].max())
    m["base"] = float(log.decision_function(x).mean())
    p = pipe.predict_proba(d[D.ENTRADAS])[:, 1]
    m["cortes"] = {"quente": float(np.quantile(p, 1 - QUENTE)), "morno": float(np.quantile(p, 1 - MORNO))}
    # dias até converter de quem converteu em 90 dias: a API desconta a chance de quem está aberto há tempo (como o 14 v1.1.0)
    m["dias_ate_converter"] = sorted(int(x) for x in (d["converted_date"] - d["created_date"]).dt.days[d["rotulo"] == 1])
    m["treino"] = {"leads": len(d), "ate": str(d["created_date"].max().date()), "C": log.C, "taxa": float(d["rotulo"].mean())}
    m["referencia"] = referencia(d, p)
    m["versao"] = hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:12]
    return m


def referencia(d, p) -> dict:
    from servico.drift import grupo
    ref = {}
    for v in [*D.ENTRADAS, "chance"]:
        x = p if v == "chance" else d[v].to_numpy()
        if v in ("page_views", "email_opens", "chance"):
            bordas = sorted({float(q) for q in np.quantile(x, np.arange(0.1, 1, 0.1))})
            r = {"bordas": bordas, "contagem": {str(k): 0 for k in range(len(bordas) + 1)}}
        else:
            r = {"contagem": {str(k): 0 for k in sorted(set(x.tolist()), key=str)}}
        for valor in x.tolist():
            r["contagem"][grupo(r, valor)] += 1
        ref[v] = {**r, "contagem": {k: n for k, n in r["contagem"].items() if n}}
    return ref


def por_dobra(criar, d) -> tuple[np.ndarray, np.ndarray]:
    """AUC e taxa prevista menos a real, em cada dobra da validação."""
    from sklearn.metrics import roc_auc_score
    auc, vies = [], []
    for tr, va in dobras(d):
        p = criar(d.loc[tr], d.loc[va])
        auc.append(roc_auc_score(d.loc[va, "rotulo"], p))
        vies.append(p.mean() - d.loc[va, "rotulo"].mean())
    return np.array(auc), np.array(vies)


def atual(tr, va):
    return pipeline().fit(tr[D.ENTRADAS], tr["rotulo"]).predict_proba(va[D.ENTRADAS])[:, 1]


def portao(candidato, d, referencia=atual) -> dict:
    """Regra do protocolo: até um erro padrão abaixo do atual, e taxa prevista a até 3 pontos da real."""
    (a, v), (b, _) = por_dobra(candidato, d), por_dobra(referencia, d)
    dif = a - b
    erro = dif.std(ddof=1) / math.sqrt(DOBRAS)
    r = {"auc": float(a.mean()), "diferenca": float(dif.mean()), "erro_padrao": float(erro), "vies": float(v.mean())}
    return r | {"passa": bool(dif.mean() >= -erro and abs(v.mean()) <= 0.03)}


def main() -> None:
    import mlflow
    mlflow.set_tracking_uri(f"sqlite:///{(RAIZ / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("score-de-leads")
    d, linhas = D.treino(), []
    for c in (0.01, 0.1, 1.0, 10.0):
        def candidato(tr, va, c=c):
            return pipeline(c).fit(tr[D.ENTRADAS], tr["rotulo"]).predict_proba(va[D.ENTRADAS])[:, 1]
        with mlflow.start_run(run_name=f"C={c}"):
            r = portao(candidato, d)
            mlflow.log_params({"C": c, "leads": len(d), "dobras": DOBRAS})
            mlflow.log_metrics({k: v for k, v in r.items() if k != "passa"})
            mlflow.set_tag("portao", "passa" if r["passa"] else "barrado")
            if c == C:
                if not r["passa"]:
                    raise SystemExit("o portão barrou o modelo")
                m = exportar(pipeline().fit(d[D.ENTRADAS], d["rotulo"]), d)
                S.ARQUIVO.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
                mlflow.log_artifact(str(S.ARQUIVO))
                mlflow.set_tag("versao", m["versao"])
            linhas.append(f"| {c} | {r['auc']:.4f} | {r['diferenca']:+.4f} | {r['erro_padrao']:.4f} | {r['vies'] * 100:+.1f} | {'passa' if r['passa'] else 'barrado'} |")
    (RAIZ / "docs/experimentos.md").write_text(
        "# Experimentos\n\nValidação no tempo, 5 dobras, só treino. Gerado por `python -m treino.treinar`, que também registra no MLflow.\n\n"
        "| C | AUC | Diferença para o atual | Erro padrão | Viés da taxa (pontos) | Portão |\n| ---: | ---: | ---: | ---: | ---: | --- |\n"
        + "\n".join(linhas) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
