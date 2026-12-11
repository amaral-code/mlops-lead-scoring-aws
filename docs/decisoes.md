# Decisões

## O que foi decidido

| Decisão | Motivo |
| --- | --- |
| Protocolo commitado antes do código ([protocolo.md](protocolo.md)) | critérios de aceite e cenários de drift fixados antes de ver resultado |
| Modelo em JSON, sem pickle | abrir o modelo não executa código, e a imagem fica sem scikit-learn nem pandas |
| Lambda em contêiner com URL assinada (IAM) | sem servidor parado e sem API pública |
| Portão de promoção na validação no tempo | trocar por um modelo pior tem de falhar antes do deploy |
| Corte de drift calibrado pelo tamanho da janela | a regra PSI > 0,2 dá 84,8% de alarme falso com 50 leads |
| **Idade do lead opcional na API** (desvio 1) | a mesma chance de hoje que o projeto 14 v1.1.0 carrega na org |

## Alternativas e custo

| Pergunta | Escolhido | Alternativas | O que custou a escolha |
| --- | --- | --- | --- |
| Onde servir | Lambda em contêiner | ECS Fargate; SageMaker endpoint; API Gateway + Lambda zip | Partida a frio de 2,9 s. Um endpoint do SageMaker fica ligado e cobra por hora |
| Formato do modelo | JSON com coeficientes | pickle/joblib; ONNX; MLflow model | Só serve para logística. Um modelo de árvores pediria ONNX |
| Registro de experimentos | MLflow local, refeito no CI | MLflow em servidor; SageMaker Experiments; planilha | Não há histórico entre máquinas: o CI refaz a tabela e compara |
| Drift | corte sorteado do treino, por tamanho de janela | PSI > 0,2; teste qui-quadrado; Evidently | O sorteio cresce com a janela: estourou 5 minutos com 13 mil leads |
| Idade do lead | campo opcional, Bayes sobre a chance de entrada | campo obrigatório; segundo modelo com a idade como entrada | Quem não manda a idade recebe a chance de entrada, maior para lead antigo. O campo é opcional para não quebrar quem já chama a API |
| Deploy | workflow manual com OIDC | automático no merge; à mão pelo console | Nunca rodou: a imagem na AWS foi enviada à mão |

## Desvios

1. **A API servia a chance de entrada.** O projeto 14 v1.1.0 passou a dar a chance de hoje: um lead aberto há 60 dias
   sem converter tem 1,6% da chance de entrada. Comparada com a lista do 14 v1.1.0, carregada na org em 11/12/2026, a
   API dava 89 Quentes contra 20, e 254 dos 697 leads com outra faixa. O achado foi commitado como teste xfail antes do
   conserto. O conserto:
   - o modelo leva os dias até converter dos 1.002 convertidos do treino (a mensagem do commit diz 1.006, por engano);
   - a API aceita `dias_em_aberto` e dá a chance de hoje: os 697 ficam iguais ao 14 v1.1.0;
   - sem o campo, a resposta continua igual à do 14 v1.0.0;
   - o monitor de drift continua comparando a chance de entrada, que é o que o treino conhece.

   **Esta versão não foi implantada:** a imagem na AWS continua a v1.1.0.
