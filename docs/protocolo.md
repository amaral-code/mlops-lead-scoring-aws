# Protocolo

Commitado antes do código.

## O que vai para produção

O modelo do projeto 14 (regressão logística, C = 1), treinado nos mesmos 4.741 leads. Não há escolha de modelo aqui:
o teste de 2026 já foi aberto lá e não é reaberto para escolher nada.

| Decisão | Motivo |
| --- | --- |
| Modelo em JSON, e não em pickle | pickle executa código ao abrir e prende a API à versão do scikit-learn; a logística cabe numa página |
| A API não tem scikit-learn nem pandas | imagem menor e menos coisa para atualizar |
| Categoria que o treino não viu: pontua e avisa | é o que o modelo do 14 faz (zero na categoria), mas em silêncio |
| Campo faltando, negativo ou com tipo errado: recusa | número inventado é pior que erro |
| A URL exige assinatura da AWS | a API não é pública |
| Guarda entradas, score e versão, sem código do lead | serve para o drift e não identifica ninguém |
| Falhar ao guardar não derruba a resposta | o vendedor não paga pelo monitoramento |

## Critérios de aceite

1. **Paridade:** o JSON e o scikit-learn dão a mesma chance nos 8.000 leads, com diferença menor que 1e-9. Os 697 leads em aberto
   têm o mesmo score, faixa e motivos publicados no projeto 14.
2. **Portão de promoção:** modelo novo só entra se a AUC média na validação no tempo (só treino) ficar no máximo um erro padrão
   abaixo do atual, e a taxa prevista não se afastar da real mais que 3 pontos. Precisa barrar: rótulos embaralhados, sinal invertido,
   modelo sem o pedido de demo e modelo com a chance dobrada.
3. **Drift:** ver abaixo.

## Drift

PSI de cada uma das 8 entradas e do score, contra o treino. A regra comum (alarme acima de 0,2) ignora o tamanho da amostra.
Aqui o corte de cada variável sai de 5.000 amostras sorteadas do próprio treino, no tamanho da janela,
com alarme falso de 1% **no conjunto** das 9 (Bonferroni).

Simulação com 500 janelas por cenário, de 50 e de 200 leads (um mês tem perto de 230 em 2026):

| Cenário | O que muda |
| --- | --- |
| nada | janela sorteada do treino |
| canal | 30% dos leads viram `google_ads` |
| porte | 30% chegam com um valor novo |
| demo | o pedido de demo chega sempre zero |
| visitas | o número de visitas dobra |
| setor | 10% dos leads viram `Tecnologia` |
| conceito | as entradas são as mesmas, mas a conversão de verdade cai pela metade |

**Espero:** alarme falso de até 2% no cenário "nada"; pelo menos 80% de detecção com 200 leads em canal, porte, demo e visitas;
detecção fraca em setor; e **nenhuma** em conceito, porque o monitor não vê o resultado. Esse caso precisa do rótulo, que só
existe 90 dias depois. O que der diferente fica escrito.

Também são contados os alarmes nos meses reais de 2026 (janeiro a novembro). Não há gabarito para eles.

## Desvios

Nenhum até este commit.
