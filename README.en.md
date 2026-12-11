# Lead scoring in production (MLOps) · NovaTech

[![CI](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/mlops-lead-scoring-aws/actions/workflows/release.yml)

[Português](README.md)

This project turns the [project 14](https://github.com/amaral-code/lead-scoring-ml) model into a Lambda API, with:
- Docker;
- a promotion gate;
- MLflow;
- a drift monitor;
- CI/CD.

Leads are synthetic, from the [generator](https://github.com/amaral-code/novatech-data-generator) (01), and NovaTech is fictional. This is project 19 of the series.

> **Live on AWS since 2026-12-03** with the v1.1.0 image, pushed by hand. The manual deploy workflow has never run.

## Explain it in 1 minute

1. **Problem:** in production, a model can:
   - return numbers different from the ones evaluated;
   - be replaced by a worse model unnoticed;
   - age silently.
2. **Decision:**
   - the model is plain JSON (no pickle), served by a container Lambda behind a signed URL;
   - a promotion gate checks every new model;
   - drift thresholds are calibrated to window size;
   - deployment uses OIDC.
3. **Engineering:**
   - lead-by-lead parity with scikit-learn and project 14;
   - the image is tested in the official Lambda emulator;
   - 7 drift scenarios, simulated 500 times each;
   - 9 deliberate defects, to check that the tests catch them.
4. **Proof:**
   - On AWS, 8,000 of 8,000 leads match the local result.
   - The warm Lambda median is 39 ms.
   - With 50 leads, PSI > 0.2 raises a false alarm 84.8% of the time; the calibrated threshold, 0.2%.
5. **What went wrong:**
   - One lead changed band between Windows and Lambda, a last-bit float difference.
   - After project 14 started discounting lead age, the API gave 89 hot leads where the org has 20. It now takes an optional `dias_em_aberto` (days open), and all 697 leads match.

## Where it fits

```mermaid
flowchart LR
    P14["14 lead scoring"] --> T["training + gate<br/>MLflow"]
    T --> J["modelo.json"]
    J --> L["container Lambda<br/>signed URL"]
    L --> S3["S3 inputs"]
    S3 --> D["drift every 28 days<br/>SNS e-mail"]
```

## What ran where

| Piece | Tool | Where |
| --- | --- | --- |
| API | FastAPI + Mangum, Pydantic | container Lambda, us-east-2 |
| Image | Docker, official Lambda base | ECR; emulator in CI |
| Training and gate | scikit-learn, MLflow | local and CI |
| Infrastructure | CloudFormation, cfn-lint | AWS |
| Monitor | Lambda, EventBridge Scheduler, SNS | AWS |
| Deploy | GitHub Actions with OIDC | manual |

## Results

| Drift scenario | 50 leads, calibrated | 50 leads, PSI > 0.2 | 200 leads, calibrated |
| --- | ---: | ---: | ---: |
| nothing changed | 0.2% | 84.8% | 1.6% |
| 30% switch to Google Ads | 16.6% | 98.0% | 99.6% |
| conversion halves | 0.6% | 85.2% | 0.8% |

The monitor cannot see conversion halving, because the inputs do not change. Only the label shows it, 90 days later.

| On AWS | Measured |
| --- | --- |
| Unsigned call | 403 |
| 8,000 leads | all match local (v1.1.0) |
| Cold start | 2.9 s in Lambda |
| Warm median | 39 ms |
| Drift with about 13,000 leads | timed out at 5 minutes |

## Failures and findings

| What happened | How it showed | What changed |
| --- | --- | --- |
| 1 lead in 8,000 changed band across systems | 8,000 leads on AWS | 1e-9 slack, with a test |
| Removing the gate's rate rule passed the tests | 9 planted defects | a dedicated test; 9 of 9 caught |
| API gave 89 hot leads; the org, 20 | project 14 v1.1.0 list; xfail test before the fix | optional `dias_em_aberto`; 697 of 697 match |

## Limits

- **The automatic deploy has never run.** The version with lead age is not deployed.
- **Without `dias_em_aberto`, an old lead gets its entry chance.**
- **The drift simulation samples from training data.** Real false alarms may be higher.

## How to use

```bash
pip install -r requirements-dev.txt uvicorn
pytest -q                            # 47 tests
python -m treino.treinar
uvicorn servico.api:app              # POST http://127.0.0.1:8000/score
```

Runbook: [docs/runbook.md](docs/runbook.md).

## License

MIT
