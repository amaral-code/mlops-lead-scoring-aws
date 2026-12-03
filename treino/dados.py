"""Leads e rótulo em 90 dias, com o mesmo corte no tempo do projeto 14. O teste de 2026 não é usado para escolher nada."""
from functools import lru_cache

import pandas as pd
from novatech.config import Config
from novatech.generate import generate

FIM, MATURIDADE = pd.Timestamp("2026-11-30"), pd.Timedelta(days=90)
CATEGORICAS = ["industry", "company_size", "seniority", "channel"]
NUMERICAS = ["page_views", "email_opens", "attended_webinar", "requested_demo"]
ENTRADAS = CATEGORICAS + NUMERICAS
TREINO_ATE = pd.Timestamp("2025-10-01")  # exclusivo


@lru_cache(maxsize=1)
def leads() -> pd.DataFrame:
    d = generate(Config())["leads"]
    out = d[["lead_id", "created_date", "status", "converted_date", *ENTRADAS]].copy()
    maduro = out["created_date"] + MATURIDADE <= FIM
    out["rotulo"] = ((out["converted_date"] - out["created_date"]) <= MATURIDADE).astype(float).where(maduro)
    return out.sort_values(["created_date", "lead_id"], ignore_index=True)


def treino() -> pd.DataFrame:
    d = leads()
    return d[d["created_date"] < TREINO_ATE].dropna(subset=["rotulo"]).reset_index(drop=True)
