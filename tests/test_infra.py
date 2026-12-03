from pathlib import Path

import yaml

INFRA = Path(__file__).parents[1] / "infra"


class Leitor(yaml.SafeLoader):
    pass


Leitor.add_multi_constructor("!", lambda l, s, n: l.construct_scalar(n))
R = {f: yaml.load((INFRA / f"{f}.yaml").read_text(encoding="utf-8"), Leitor)["Resources"] for f in ("servico", "registro")}


def test_api_fechada_e_imagem_imutavel():
    assert R["servico"]["Endereco"]["Properties"]["AuthType"] == "AWS_IAM"
    assert R["registro"]["Imagens"]["Properties"]["ImageTagMutability"] == "IMMUTABLE"


def test_so_o_ambiente_de_producao_publica():
    c = R["registro"]["PapelDoGitHub"]["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]["Condition"]["StringEquals"]
    assert c["token.actions.githubusercontent.com:sub"].endswith(":environment:producao")


def test_permissao_aberta_so_onde_a_aws_obriga():
    abertas = []
    for f in R.values():
        for nome, r in f.items():
            for p in r["Properties"].get("Policies", []) if r["Type"] == "AWS::IAM::Role" else []:
                for s in p["PolicyDocument"]["Statement"]:
                    acoes = s["Action"] if isinstance(s["Action"], list) else [s["Action"]]
                    assert not any("*" in a for a in acoes)
                    if s["Resource"] == "*":
                        abertas += [(nome, a) for a in acoes]
    assert abertas == [("PapelDoGitHub", "ecr:GetAuthorizationToken")]
    api = R["servico"]["PapelDaApi"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    assert not any("s3:GetObject" in s["Action"] for s in api)


def test_imagem_so_leva_o_que_serve():
    d = (INFRA.parent / ".dockerignore").read_text(encoding="utf-8").split()
    assert d[0] == "*" and not any("treino" in x or "tests" in x for x in d)
    assert not any(x in (INFRA.parent / "requirements.txt").read_text(encoding="utf-8").split("pandas (")[0] for x in ("scikit-learn==", "mlflow=="))
