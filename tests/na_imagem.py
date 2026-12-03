"""Fala com a imagem pelo emulador oficial da Lambda: python tests/na_imagem.py <porta> api|drift"""
import json
import statistics
import sys
import time
import urllib.request

URL = f"http://127.0.0.1:{sys.argv[1]}/2015-03-31/functions/function/invocations"
LEAD = {"industry": "Tecnologia", "company_size": "51-200", "seniority": "diretor", "channel": "indicacao", "page_views": 5, "email_opens": 2, "attended_webinar": 0,
        "requested_demo": 1}


def chamar(evento):
    for _ in range(30):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, json.dumps(evento).encode()), timeout=60) as r:
                return json.load(r)
        except (ConnectionError, OSError):
            time.sleep(1)
    raise SystemExit("a imagem não respondeu")


def http(metodo, caminho, corpo=None):
    return chamar({"version": "2.0", "routeKey": "$default", "rawPath": caminho, "rawQueryString": "", "headers": {"content-type": "application/json"},
                   "requestContext": {"http": {"method": metodo, "path": caminho, "sourceIp": "127.0.0.1", "protocol": "HTTP/1.1"}},
                   "body": json.dumps(corpo) if corpo else None, "isBase64Encoded": False})


if sys.argv[2] == "drift":
    r = chamar({})
    # sem credencial, chega até o S3: prova que o módulo carrega e o comando está certo
    assert r.get("errorType") in ("NoCredentialsError", "EndpointConnectionError", "ClientError"), r
    print("drift carregou")
else:
    assert http("GET", "/saude")["statusCode"] == 200
    r = http("POST", "/score", {"leads": [LEAD]})
    assert r["statusCode"] == 200 and json.loads(r["body"])["resultados"][0]["faixa"] == "Quente", r
    assert http("POST", "/score", {"leads": [LEAD | {"email": "a@b.example"}]})["statusCode"] == 422
    tempos = []
    for _ in range(200):
        t = time.perf_counter()
        http("POST", "/score", {"leads": [LEAD] * 10})
        tempos.append((time.perf_counter() - t) * 1000)
    tempos.sort()
    print(f"10 leads por chamada, 200 chamadas: mediana {statistics.median(tempos):.1f} ms, p95 {tempos[189]:.1f} ms")
