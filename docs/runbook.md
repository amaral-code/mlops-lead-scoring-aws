# Runbook

## Rodar na máquina

```bash
pytest -q                   # 47 testes
python -m treino.treinar    # treina, passa no portão, grava modelo/modelo.json e docs/experimentos.md
python -m treino.simular    # refaz docs/drift.md (cerca de 10 min)
uvicorn servico.api:app     # POST http://127.0.0.1:8000/score
```

## Implantar (gera custo)

1. `infra/registro.yaml` (ECR e o papel do GitHub, uma vez).
2. Gere a imagem, teste-a no emulador (`tests/na_imagem.py`) e envie ao ECR com a tag da versão.
3. Rode o workflow **Deploy** à mão, ou atualize `infra/servico.yaml` com a nova imagem.
4. Antes de trocar o alias, o deploy chama `/saude` e `/score` na versão nova. Se falhar, o alias fica na anterior.
5. Confira: 8.000 leads pela URL assinada, iguais ao cálculo local.

## Voltar atrás

O alias aponta para uma versão imutável da Lambda. Para voltar, aponte o alias para a versão anterior. A imagem antiga
continua no ECR.

## Alarmes

| Alarme | O que fazer |
| --- | --- |
| E-mail do drift | veja qual entrada mudou em `docs/drift.md`; se for canal ou setor novo, a API já avisa por lead |
| Erros da Lambda | CloudWatch Logs; o registro no S3 falhar não derruba a resposta |
| Drift estourou o tempo | a janela passou de alguns milhares de leads; reduza para 28 dias ou menos |
| Conversão caiu | o drift não vê isso: compare o score com o rótulo 90 dias depois |
