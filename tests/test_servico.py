import csv
import json
import math
from pathlib import Path

import boto3
import numpy as np
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from servico import api, drift, modelo
from treino import dados as D
from treino import simular, treinar

M = modelo.carregar()
LEAD = {"industry": "Tecnologia", "company_size": "51-200", "seniority": "diretor", "channel": "indicacao", "page_views": 5, "email_opens": 2, "attended_webinar": 0,
        "requested_demo": 1}
cliente = TestClient(api.app)


@pytest.fixture(scope="module")
def pipe():
    d = D.treino()
    return treinar.pipeline().fit(d[D.ENTRADAS], d["rotulo"])


# paridade
def test_arredondar_a_chance_nao_troca_o_grupo_do_drift():
    ref = M["referencia"]["chance"]
    assert [drift.grupo(ref, round(b, 6)) for b in ref["bordas"]] == [str(i + 1) for i in range(len(ref["bordas"]))]
    assert all(drift.grupo(ref, math.nextafter(b, 0)) == drift.grupo(ref, b) for b in ref["bordas"])


@pytest.mark.parametrize("corte, esperada", [("quente", "Quente"), ("morno", "Morno")])
def test_ultimo_bit_nao_troca_a_faixa(corte, esperada):
    c = M["cortes"][corte]
    assert modelo.faixa(M, math.nextafter(c, 0)) == modelo.faixa(M, c) == esperada
    assert modelo.faixa(M, c - 1e-6) != esperada


def test_json_igual_ao_scikit_learn_nos_8000(pipe):
    d = D.leads()
    do_json = np.array([modelo.chance(M, x) for x in treinar.registros(d)])
    assert len(d) == 8000 and np.abs(do_json - pipe.predict_proba(d[D.ENTRADAS])[:, 1]).max() < 1e-6


def test_exportar_perde_menos_que_1e_9(pipe):
    m, d = treinar.exportar(pipe, D.treino()), D.leads()
    assert max(abs(modelo.chance(m, x) - p) for x, p in zip(treinar.registros(d), pipe.predict_proba(d[D.ENTRADAS])[:, 1], strict=True)) < 1e-9


def test_697_leads_iguais_aos_publicados_no_projeto_14():
    d = D.leads()
    d = d[d["status"].isin(["novo", "em_qualificacao"])]
    obtido = {i: modelo.pontuar(M, x) for i, x in zip(d["lead_id"], treinar.registros(d), strict=True)}
    with open(Path(__file__).parent / "score_do_projeto_14.csv", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    assert len(linhas) == 697
    for x in linhas:
        o = obtido[x["ID_NovaTech__c"]]
        assert (o["score"], o["faixa"], "; ".join(o["motivos"])) == (int(x["Score_do_Lead__c"]), x["Faixa_do_Score__c"], x["Motivos_do_Score__c"])


def test_modelo_gravado_e_o_que_o_treino_gera(pipe):
    m = treinar.exportar(pipe, D.treino())
    assert m["cortes"] == pytest.approx(M["cortes"], abs=1e-6) and m["base"] == pytest.approx(M["base"], abs=1e-6)
    assert {v: r["contagem"] for v, r in m["referencia"].items() if v != "chance"} == {v: r["contagem"] for v, r in M["referencia"].items() if v != "chance"}


# portão
def _treinado(mudar_y=lambda y: y, colunas=D.ENTRADAS, saida=lambda p: p):
    def f(tr, va):
        tr, va = tr.copy(), va.copy()
        for c in set(D.ENTRADAS) - set(colunas):
            tr[c] = va[c] = 0
        p = treinar.pipeline().fit(tr[D.ENTRADAS], mudar_y(tr["rotulo"].to_numpy())).predict_proba(va[D.ENTRADAS])[:, 1]
        return saida(p)
    return f


@pytest.mark.parametrize("nome, candidato", [
    ("embaralhado", _treinado(lambda y: np.random.default_rng(1).permutation(y))), ("invertido", _treinado(saida=lambda p: 1 - p)),
    ("sem demo", _treinado(colunas=[c for c in D.ENTRADAS if c != "requested_demo"])), ("dobrado", _treinado(saida=lambda p: np.clip(2 * p, 0, 1)))])
def test_portao_barra(nome, candidato):
    assert not treinar.portao(candidato, D.treino())["passa"]


def test_portao_barra_so_pelo_vies():
    # mesma ordem, AUC idêntica: só a regra da taxa pode barrar ("dobrado" cai também pela AUC, porque o teto em 1 cria empates)
    r = treinar.portao(_treinado(saida=lambda p: p * 0.5), D.treino())
    assert r["diferenca"] == 0 and not r["passa"]


def test_portao_deixa_passar_o_atual():
    assert treinar.portao(treinar.atual, D.treino())["passa"]


# API
def test_saude_e_score():
    assert cliente.get("/saude").json() == {"ok": True, "versao": M["versao"]}
    r = cliente.post("/score", json={"leads": [LEAD, LEAD]}).json()
    assert r["versao"] == M["versao"] and len(r["resultados"]) == 2 and r["resultados"][0] == modelo.pontuar(M, LEAD) and not r["resultados"][0]["avisos"]


@pytest.mark.parametrize("mudanca", [{"page_views": -1}, {"page_views": "5"}, {"page_views": 1.5}, {"page_views": None}, {"page_views": True}, {"requested_demo": 2},
                                     {"requested_demo": True}, {"industry": ""}, {"industry": "x" * 61}, {"email": "a@b.example"}, {"page_views": 10**9}])
def test_recusa_e_nao_repete_o_que_recebeu(mudanca):
    r = cliente.post("/score", json={"leads": [LEAD | mudanca]})
    assert r.status_code == 422 and set(r.json()) == {"erros"}
    assert "a@b.example" not in r.text


def test_recusa_campo_faltando_lista_vazia_e_mais_de_100():
    assert cliente.post("/score", json={"leads": [{k: v for k, v in LEAD.items() if k != "channel"}]}).status_code == 422
    assert cliente.post("/score", json={"leads": []}).status_code == 422
    assert cliente.post("/score", json={"leads": [LEAD] * 101}).status_code == 422
    assert cliente.post("/score", json={"leads": [LEAD] * 100}).status_code == 200


def test_documentacao_fechada():
    assert [cliente.get(x).status_code for x in ("/docs", "/redoc", "/openapi.json")] == [404] * 3


def test_categoria_nova_pontua_igual_ao_sklearn_e_avisa(pipe):
    import pandas as pd
    x = LEAD | {"channel": "tiktok", "page_views": 500}
    r = modelo.pontuar(M, x)
    assert r["avisos"] == ["canal que o modelo não conhece", "visitas ao site acima do que o modelo já viu"]
    assert modelo.chance(M, x) == pytest.approx(pipe.predict_proba(pd.DataFrame([x]))[0, 1], abs=1e-6)


@pytest.fixture
def balde(monkeypatch):
    for v in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(v, "teste")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "sa-east-1")
    monkeypatch.setenv("BALDE", "balde")
    api._s3.cache_clear()
    with mock_aws():
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket="balde", CreateBucketConfiguration={"LocationConstraint": "sa-east-1"})
        yield s3
    api._s3.cache_clear()


def test_registra_as_entradas_e_o_score(balde):
    cliente.post("/score", json={"leads": [LEAD, LEAD]})
    o = balde.list_objects_v2(Bucket="balde")["Contents"]
    linhas = [json.loads(x) for x in balde.get_object(Bucket="balde", Key=o[0]["Key"])["Body"].read().decode().splitlines()]
    assert len(o) == 1 and len(linhas) == 2 and set(linhas[0]) == {*LEAD, "chance", "versao"}


def test_falha_do_registro_nao_derruba_a_resposta(balde, monkeypatch, capsys):
    monkeypatch.setenv("BALDE", "nao-existe")
    assert cliente.post("/score", json={"leads": [LEAD]}).status_code == 200
    assert "registro falhou" in capsys.readouterr().out


def test_handler_da_lambda():
    e = {"version": "2.0", "routeKey": "$default", "rawPath": "/score", "rawQueryString": "", "headers": {"content-type": "application/json"},
         "requestContext": {"http": {"method": "POST", "path": "/score", "sourceIp": "127.0.0.1", "protocol": "HTTP/1.1"}}, "body": json.dumps({"leads": [LEAD]}), "isBase64Encoded": False}
    r = api.handler(e, None)
    assert r["statusCode"] == 200 and json.loads(r["body"])["resultados"][0]["faixa"] == "Quente"


# drift
def test_psi_na_ponta_do_lapis():
    assert drift.psi({"a": 50, "b": 50}, {"a": 50, "b": 50}) == 0
    # com meia contagem: 50,5/101 e 80,5/101
    assert drift.psi({"a": 50, "b": 50}, {"a": 80, "b": 20}) == pytest.approx((80.5 - 50.5) / 101 * np.log(80.5 / 50.5) + (20.5 - 50.5) / 101 * np.log(20.5 / 50.5))


def test_janela_do_treino_nao_alarma_e_demo_zerado_alarma():
    leads = treinar.registros(D.treino())
    r = {(x["cenario"]): x["calibrado"] for x in simular.simular(M, leads, janelas=40, tamanhos=(200,))}
    assert r["nada"] <= 0.1 and r["demo"] == 1 and r["conceito"] <= 0.1


def test_valor_nunca_visto_vai_para_outro():
    ref = M["referencia"]["company_size"]
    assert drift.grupo(ref, "não informado") == "outro" and drift.grupo(ref, "1-10") == "1-10"


def test_monitor_le_so_a_versao_atual_e_os_dias_pedidos(balde):
    for dia, versao in (("2026-11-29", M["versao"]), ("2026-11-29", "velha"), ("2026-10-01", M["versao"])):
        balde.put_object(Bucket="balde", Key=f"predicoes/data={dia}/{versao}{dia}.jsonl", Body=json.dumps({**LEAD, "chance": 0.5, "versao": versao}) + "\n")
    assert len(drift.ler(balde, "balde", ["2026-11-29"], M["versao"])) == 1


def test_handler_do_drift(balde, capsys):
    from datetime import UTC, datetime, timedelta
    r = drift.handler({}, None)
    assert r["resultado"] == "poucos leads para dizer"
    dia = datetime.now(UTC).date() - timedelta(days=1)
    leads = simular.com_chance(M, [x | {"requested_demo": 0} for x in treinar.registros(D.treino())[:200]])
    balde.put_object(Bucket="balde", Key=f"predicoes/data={dia}/x.jsonl", Body="".join(json.dumps({**x, "versao": M["versao"]}) + "\n" for x in leads))
    r = drift.handler({}, None)
    assert r["resultado"] == "alarme" and r["leads"] == 200 and r["variaveis"]["requested_demo"]["alarme"]


def test_697_leads_iguais_ao_projeto_14_v1_1_com_a_idade():
    d = D.leads()
    d = d[d["status"].isin(["novo", "em_qualificacao"])]
    idade = (D.FIM - d["created_date"]).dt.days
    obtido = {i: modelo.pontuar(M, {**x, "dias_em_aberto": int(a)})
              for i, x, a in zip(d["lead_id"], treinar.registros(d), idade, strict=True)}
    with open(Path(__file__).parent / "score_do_projeto_14_v1_1.csv", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    assert len(linhas) == 697
    for x in linhas:
        o = obtido[x["ID_NovaTech__c"]]
        assert (o["score"], o["faixa"], "; ".join(o["motivos"])) == (int(x["Score_do_Lead__c"]), x["Faixa_do_Score__c"], x["Motivos_do_Score__c"])


@pytest.mark.parametrize("dias", [-1, "10", 1.5, 3651, True])
def test_recusa_idade_invalida(dias):
    assert cliente.post("/score", json={"leads": [LEAD | {"dias_em_aberto": dias}]}).status_code == 422


def test_idade_baixa_a_chance_e_o_registro_guarda_a_de_entrada(balde):
    r = cliente.post("/score", json={"leads": [LEAD, LEAD | {"dias_em_aberto": 60}]}).json()["resultados"]
    assert r[0]["chance"] == r[0]["chance_na_entrada"] == r[1]["chance_na_entrada"] > r[1]["chance"]
    assert r[1]["motivos"][0] == "- aberto há 60 dias" and r[0]["motivos"] == r[1]["motivos"][1:]
    o = balde.list_objects_v2(Bucket="balde")["Contents"]
    linhas = [json.loads(x) for x in balde.get_object(Bucket="balde", Key=o[0]["Key"])["Body"].read().decode().splitlines()]
    assert [x["chance"] for x in linhas] == [r[0]["chance_na_entrada"]] * 2 and "dias_em_aberto" not in linhas[1]
