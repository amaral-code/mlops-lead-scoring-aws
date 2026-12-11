# Modelo de leads em produção (MLOps) · NovaTech

[![CI](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/release.yml)

[English](README.en.md)

O modelo do [projeto 14](https://github.com/amaral-code/lead-scoring-ml) vira uma API na Lambda, com Docker, portão de promoção, MLflow e monitor de drift. Leads sintéticos, do [gerador](https://github.com/amaral-code/novatech-data-generator) (01); a NovaTech é fictícia. É o projeto 19 da série.

> **Funcionando na AWS desde 03/12/2026**, com a imagem da v1.1.0. O envio ao ECR foi feito à mão; o workflow de deploy existe, é manual e nunca rodou.

## Como explicar em 1 minuto

1. **Problema:** um modelo no notebook não atende ninguém. Em produção, ele pode dar número diferente do avaliado, ser trocado por um pior sem ninguém ver e envelhecer em silêncio.
2. **Decisão:** modelo em JSON (sem pickle) numa Lambda em contêiner, portão de promoção, drift com corte calibrado pelo tamanho da janela, deploy por OIDC. Alternativas e custo em [docs/decisoes.md](docs/decisoes.md).
3. **Engenharia:** paridade lead a lead com o scikit-learn e com o projeto 14; imagem testada no emulador oficial da Lambda; 7 cenários de drift simulados 500 vezes; 9 defeitos plantados para ver se os testes pegam.
4. **Prova:** na AWS, 8.000 de 8.000 leads iguais ao cálculo local; mediana de 39 ms na Lambda; a regra PSI > 0,2 dá 84,8% de alarme falso com 50 leads, o corte calibrado dá 0,2%.
5. **O que deu errado:** a implantação achou um lead que mudava de faixa entre Windows e Lambda (último bit). E, depois que o 14 passou a descontar a idade do lead, a API dava 89 Quentes contra 20 na org: agora aceita `dias_em_aberto` e bate com o 14 nos 697.

## Onde ele entra

```mermaid
flowchart LR
    P14["14 lead scoring<br/>modelo e lista"] --> T["treino + portão<br/>MLflow"]
    T --> J["modelo.json"]
    J --> L["Lambda em contêiner<br/>URL assinada"]
    L --> S3["S3: entradas e chance"]
    S3 --> D["drift a cada 28 dias<br/>e-mail SNS"]
```

## O que rodou e onde

| Peça | Ferramenta | Onde roda | Por quê |
| --- | --- | --- | --- |
| API | FastAPI + Mangum, Pydantic | Lambda em contêiner (us-east-2) | sem servidor parado |
| Imagem | Docker, imagem oficial da Lambda | ECR; testada no emulador no CI | a mesma imagem do teste vai para a AWS |
| Treino e portão | scikit-learn, MLflow | local e CI | o CI refaz a tabela de experimentos e compara o modelo |
| Infra | CloudFormation (cfn-lint no CI) | AWS | recriar tudo depois do plano gratuito |
| Monitor | Lambda, EventBridge Scheduler, SNS | AWS, a cada 28 dias | drift das entradas e do score |
| Deploy | GitHub Actions com OIDC | manual | sem chave guardada no GitHub |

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

## No ar

| | |
| --- | --- |
| Serviços da AWS | Lambda em contêiner, ECR, Lambda URL com IAM, S3, EventBridge Scheduler, SNS, CloudWatch e CloudFormation |
| Região | us-east-2 |
| Estado em 03/12/2026 | a API responde a quem assina o pedido (não é pública), e o monitor está agendado a cada 28 dias |
| Até quando | plano gratuito da AWS, que termina em junho de 2027 (antes, se o crédito acabar); depois a conta fecha, e os templates recriam tudo |

## Resultado

**1. Paridade.** Nos 8.000 leads, o JSON e o scikit-learn dão a mesma chance (diferença menor que 1e-9 ao exportar). Os 697 leads em aberto têm o mesmo score, faixa e motivos que o projeto 14 publicou: os da v1.0.0 sem a idade, e os da v1.1.0 (20 Quentes, 42 Mornos, 635 Frios) com `dias_em_aberto`.

**2. O portão barra.** Foram barrados os quatro modelos ruins combinados antes: rótulos embaralhados, sinal invertido, sem o pedido de demo e com a chance dobrada. Na [tabela de experimentos](docs/experimentos.md), refeita no CI com MLflow, C = 0,01 e C = 0,1 também param.

**3. Com poucos leads, a regra comum de drift é alarme falso.** Fração de 500 janelas com algum alarme:

| Cenário | 50 leads, corte calibrado | 50 leads, PSI > 0,2 | 200 leads, corte calibrado | 200 leads, PSI > 0,2 |
| --- | ---: | ---: | ---: | ---: |
| **nada mudou** | 0,2% | **84,8%** | 1,6% | 0,0% |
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

**5. Na AWS de verdade.** API e monitor em us-east-2, chamados do Brasil:

| O quê | Medido |
| --- | --- |
| Sem assinatura | 403 |
| 8.000 leads | v1.0.0: 7.999 iguais ao cálculo local; **v1.1.0: todos**. Os 697 publicados no projeto 14, todos iguais nas duas |
| Partida a frio (1 medida, v1.0.0) | 2,9 s na Lambda; 3,9 s para quem chama |
| Tempo na Lambda, já quente | mediana de 39 ms; a maior, 1,2 s |
| Tempo para quem chama, 1 lead | mediana de 0,8 s, com conexão nova a cada vez |
| Memória da API na partida a frio | 77 MB de 512 MB |
| Drift com 300 leads | 12 s, sem sinal |
| Drift com cerca de 13 mil leads | **estourou os 5 minutos** |

**A implantação achou dois defeitos.** O lead que sobrou saiu Quente no Windows e Morno na Lambda: o corte da faixa é a chance de um lead do treino, e os dois sistemas discordam no último bit. Corrigido com uma folga de 1e-9. No mesmo dia o CI parou por causa parecida: o grupo do score no drift mudava com o arredondamento. Folga de 1e-6, modelo e tabela refeitos, e cada correção tem um teste que falha sem ela.

**6. A idade do lead.** O projeto 14 v1.1.0 desconta quem está aberto há tempo: quem converte converte cedo (mediana de 17 dias), e aos 60 dias sobra 1,6% da chance de entrada. Sem a idade, a API dava 89 Quentes e 124 conversões esperadas nos 697 leads; a lista na org dá 20 e 36. Agora o campo é opcional, e a resposta traz as duas chances. Essa versão não foi implantada: a AWS segue com a v1.1.0.

## Recomendações

1. **Medir o acerto com 90 dias de atraso**, além do drift. É a única forma de ver a conversão mudar.
2. **Mandar `dias_em_aberto`** para todo lead que já está no CRM. Sem ele, o lead antigo sai com a chance de entrada.
3. **Antes de ligar, pontuar em paralelo** por um mês e comparar com a lista do projeto 14.
4. **Não usar a regra PSI > 0,2** em janela pequena.

## Falhas e achados

| O que aconteceu | Como apareceu | O que mudou |
| --- | --- | --- |
| 1 lead em 8.000 mudava de faixa entre Windows e Lambda | 8.000 leads pela URL assinada | folga de 1e-9 no corte, com teste (v1.1.0) |
| O CI parou: o grupo do score no drift mudava com o arredondamento | CI no mesmo dia | folga de 1e-6, com teste |
| Tirar a regra da taxa do portão passava nos testes | 9 defeitos plantados: 8 pegos | teste só para ela; 9 de 9 |
| A API dava 89 Quentes; a org, 20 | lista do 14 v1.1.0; teste xfail antes do conserto | `dias_em_aberto` opcional; 697 de 697 iguais |
| O drift estourou 5 minutos com 13 mil leads | chamada na AWS | janela de 28 dias; está nos limites |

## Limites

- **O deploy automático nunca rodou**, e os alarmes do 19 não foram disparados. Custo real, só na fatura.
- **O monitor não aguenta janela muito grande:** o sorteio do corte cresce com o número de leads. Um mês da NovaTech tem até 319.
- **A varredura do ECR** achou 4 registros altos, 2 CVEs no `rpm` da imagem base da AWS, que a API não usa; falta a imagem corrigida.
- **A simulação sorteia do próprio treino:** o mundo real muda de mês a mês mesmo sem problema, e o alarme falso de verdade pode ser maior.
- **Os cenários de drift são meus**, e os fortes são fáceis de ver.
- **O portão mede na validação do treino**, com o mesmo período em que o C foi escolhido. O teste de 2026 não é reaberto.
- **Sem `dias_em_aberto`, o lead antigo sai com a chance de entrada.** O campo é opcional para não quebrar quem já chama.
- **A versão com a idade não está na AWS:** o deploy custaria e ficou para o dono da conta.
- **O monitor só junta leads da mesma versão do modelo:** logo depois de uma troca, ele diz "poucos leads para dizer".

## CI/CD

| Workflow | Quando | O que faz |
| --- | --- | --- |
| CI | push e pull request | ruff, cfn-lint, 47 testes, treino e simulação refeitos e iguais, imagem no emulador da Lambda |
| Release | tag `v*` | testa de novo e publica o modelo, os templates e a imagem |
| Deploy | manual, nunca executado | OIDC sem chave guardada; testa a versão nova antes de trocar o alias |
| Dependabot | todo mês | pull request de dependências, testado pelo CI |

## Como usar

```bash
python -m venv .venv
source .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt uvicorn
pytest -q                            # 47 testes
python -m treino.treinar             # treina, passa no portão e grava o modelo
python -m treino.simular             # refaz docs/drift.md
uvicorn servico.api:app              # POST http://127.0.0.1:8000/score
```

```json
{"leads": [{"industry": "Tecnologia", "company_size": "51-200", "seniority": "diretor", "channel": "indicacao", "page_views": 5, "email_opens": 2, "attended_webinar": 0, "requested_demo": 1, "dias_em_aberto": 12}]}
```

Implantar (**gera custo**): `infra/registro.yaml`, enviar a imagem ao ECR, `infra/servico.yaml`, e criar no GitHub o ambiente `producao` com as variáveis `AWS_PAPEL` e `AWS_REGIAO`.

Implantar, voltar atrás e alarmes: [docs/runbook.md](docs/runbook.md).

## Licença

MIT
