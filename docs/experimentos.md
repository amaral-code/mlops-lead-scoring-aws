# Experimentos

Validação no tempo, 5 dobras, só treino. Gerado por `python -m treino.treinar`, que também registra no MLflow.

| C | AUC | Diferença para o atual | Erro padrão | Viés da taxa (pontos) | Portão |
| ---: | ---: | ---: | ---: | ---: | --- |
| 0.01 | 0.7183 | -0.0132 | 0.0025 | +1.9 | barrado |
| 0.1 | 0.7301 | -0.0013 | 0.0006 | +1.9 | barrado |
| 1.0 | 0.7315 | +0.0000 | 0.0000 | +1.9 | passa |
| 10.0 | 0.7313 | -0.0002 | 0.0002 | +1.9 | passa |
