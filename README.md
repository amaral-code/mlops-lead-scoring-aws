# Modelo de leads em produção (MLOps) · NovaTech

[![CI](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/release.yml)

[English below](#english)

O modelo do [projeto 14](https://github.com/amaral-code/lead-scoring-ml) vira uma API na Lambda, com Docker, portão de promoção, MLflow e monitor de drift. Leads sintéticos, do [gerador](https://github.com/amaral-code/novatech-data-generator) (01); a NovaTech é fictícia. É o projeto 19 da série.

> **Nunca foi implantado na AWS.** O CI roda a imagem no emulador oficial da Lambda. O workflow de deploy existe, é manual e nunca rodou.

## Problema

Um modelo no notebook não atende ninguém. Em produção, ele pode dar número diferente do que foi avaliado, ser trocado por um pior sem ninguém ver, e envelhecer em silêncio.

## Solução

| Risco | O que foi feito |
| --- | --- |
| Número diferente do avaliado | modelo em JSON, conferido lead a lead com o scikit-learn e com o projeto 14 |
| Abrir o modelo executa código | nada de pickle; a imagem não tem scikit-learn nem pandas |
| Trocar por um pior | portão de promoção na validação no tempo |
| Entrada errada | campo faltando, a mais, negativo ou com tipo errado é recusado, e a resposta não repete o que recebeu |
| Categoria nova | pontua como o modelo original, mas avisa |
| Envelhecer | drift das 8 entradas e do score, com corte que depende do número de leads |
| Quebrar ao publicar | imagem imutável, versão nova testada antes de trocar o alias |

```
lead → URL assinada (IAM) → Lambda (FastAPI + Mangum) → score, faixa, 3 motivos, avisos
                               └→ S3: entradas + chance + versão, sem código do lead
                                    └→ Lambda de drift, a cada 28 dias → e-mail
```

O [protocolo](docs/protocolo.md) foi commitado antes do código.

## Resultado

**1. Paridade.** Nos 8.000 leads, o JSON e o scikit-learn dão a mesma chance (diferença menor que 1e-9 ao exportar). Os 697 leads em aberto têm o mesmo score, faixa e motivos que o projeto 14 publicou.

**2. O portão barra.** Foram barrados os quatro modelos ruins combinados antes: rótulos embaralhados, sinal invertido, sem o pedido de demo e com a chance dobrada. Na [tabela de experimentos](docs/experimentos.md), refeita no CI com MLflow, C = 0,01 e C = 0,1 também param.

**3. Com poucos leads, a regra comum de drift é alarme falso.** Fração de 500 janelas com algum alarme:

| Cenário | 50 leads, corte calibrado | 50 leads, PSI > 0,2 | 200 leads, corte calibrado | 200 leads, PSI > 0,2 |
| --- | ---: | ---: | ---: | ---: |
| **nada mudou** | 0,2% | **84,4%** | 1,6% | 0,0% |
| 30% viram Google Ads | 16,6% | 98,0% | 99,6% | 80,8% |
| porte com valor novo | 100% | 100% | 100% | 100% |
| pedido de demo sempre zero | 1,2% | 100% | 100% | 100% |
| visitas dobradas | 100% | 100% | 100% | 100% |
| 10% viram Tecnologia | 1,4% | 88,8% | 15,0% | 2,0% |
| **conversão cai pela metade** | 0,6% | 85,2% | 0,8% | 0,0% |

Deu o que o protocolo esperava. Três leituras:

- **O monitor não vê a conversão cair.** As entradas são as mesmas. Só o rótulo mostra, 90 dias depois.
- **Com 50 leads, o corte calibrado quase não vê o pedido de demo zerado** (1,2%): zero pedidos em 50 é raro, mas acontece. Por isso a janela é de 28 dias (em 2026, de 157 a 319 leads por mês).
- **Nos 11 meses reais de 2026, nenhum alarme.** Não há gabarito para dizer se está certo.

**4. Os testes pegam defeito.** Nove alterações propositais, uma a uma. Oito foram pegas de primeira. A nona, tirar a regra da taxa do portão, passou: o modelo com a chance dobrada já caía pela AUC. Entrou um teste só para ela, e agora as nove são pegas.

## Recomendações

1. **Medir o acerto com 90 dias de atraso**, além do drift. É a única forma de ver a conversão mudar.
2. **Antes de ligar, pontuar em paralelo** por um mês e comparar com a lista do projeto 14.
3. **Não usar a regra PSI > 0,2** em janela pequena.

## Limites

- **Nada rodou na AWS.** Custo, partida a frio, permissões, alarmes e deploy não foram medidos; os templates passaram no `cfn-lint` e em testes de texto.
- **A simulação sorteia do próprio treino:** o mundo real muda de mês a mês mesmo sem problema, e o alarme falso de verdade pode ser maior.
- **Os cenários de drift são meus**, e os fortes são fáceis de ver.
- **O portão mede na validação do treino**, com o mesmo período em que o C foi escolhido. O teste de 2026 não é reaberto.
- **A chance dos quentes sai acima da real** (5,4 pontos, no projeto 14). A API herda isso: serve para ordenar.
- **O monitor só junta leads da mesma versão do modelo:** logo depois de uma troca, ele diz "poucos leads para dizer".

## CI/CD

| Workflow | Quando | O que faz |
| --- | --- | --- |
| CI | push e pull request | ruff, cfn-lint, 37 testes, treino e simulação refeitos e iguais, imagem no emulador da Lambda |
| Release | tag `v*` | testa de novo e publica o modelo, os templates e a imagem |
| Deploy | manual, nunca executado | OIDC sem chave guardada; testa a versão nova antes de trocar o alias |
| Dependabot | todo mês | pull request de dependências, testado pelo CI |

## Como usar

```bash
python -m venv .venv
source .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt uvicorn
pytest -q
python -m treino.treinar             # treina, passa no portão e grava o modelo
python -m treino.simular             # refaz docs/drift.md
uvicorn servico.api:app              # POST http://127.0.0.1:8000/score
```

```json
{"leads": [{"industry": "Tecnologia", "company_size": "51-200", "seniority": "diretor", "channel": "indicacao", "page_views": 5, "email_opens": 2, "attended_webinar": 0, "requested_demo": 1}]}
```

Implantar (**gera custo**): `infra/registro.yaml`, enviar a imagem ao ECR, `infra/servico.yaml`, e criar no GitHub o ambiente `producao` com as variáveis `AWS_PAPEL` e `AWS_REGIAO`.

---

## English

Project 14's lead scoring model turned into a Lambda API for NovaTech, a fictional B2B SaaS: FastAPI in Docker, promotion gate, MLflow tracking, drift monitor and CI/CD. Project 19 of a series. **Never deployed to AWS:** CI runs the image on the official Lambda emulator; the manual deploy workflow has never run.

**Solution.** The model is plain JSON (no pickle, no scikit-learn in the image), inputs are strictly validated, unknown categories score with a warning, predictions are stored without lead ids, and a new version is tested before the alias moves. The protocol was committed before the code.

**Result.** The JSON matches scikit-learn on 8,000 leads (under 1e-9 at export) and all 697 scores, bands and reasons published in project 14. The gate blocked the four bad models agreed in advance. For drift, the usual PSI > 0.2 rule fires on **84.4%** of unchanged 50-lead windows; thresholds calibrated to window size keep false alarms at 0.2% (50 leads) and 1.6% (200 leads), and at 200 leads catch the four strong shifts in 99.6% to 100% of windows. The monitor cannot see conversion halving, as predicted, since inputs do not change; and with 50 leads it misses a zeroed demo flag. No alarms in the 11 real months of 2026, with no ground truth. Of nine deliberate mutations, eight were caught at first; the ninth exposed an untested gate rule, which now has its own test.

## Licença · License

MIT.
