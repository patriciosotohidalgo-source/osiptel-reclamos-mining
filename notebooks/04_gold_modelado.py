# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Gold — Modelado con FP-Growth ponderado y evaluación (OE3)
# MAGIC
# MAGIC **Técnica:** reglas de asociación (aprendizaje no supervisado).
# MAGIC **Algoritmo:** FP-Growth ponderado (implementación de referencia de Borgelt, `pyfim`). El árbol FP almacena conteos por
# MAGIC nodo, por lo que cada transacción se inserta con su peso (número de reclamos) sin expandirla: el resultado es idéntico
# MAGIC a minar los 20,6 M de reclamos individuales, sobre solo ~49 k transacciones distintas.
# MAGIC
# MAGIC | Parámetro (informe parcial, OE3) | Valor |
# MAGIC |---|---|
# MAGIC | Soporte mínimo | 0,5 % de los reclamos del período |
# MAGIC | Confianza mínima | 60 % |
# MAGIC | Lift mínimo | > 1,2 |
# MAGIC | Consecuente | un ítem `sentido=…` |
# MAGIC | Estabilidad | lift > 1,2 en al menos 2 de los últimos 3 años completos (2023, 2024, 2025) |
# MAGIC
# MAGIC **Períodos minados:** `2016-2026` (todo el histórico, sin el atributo medio de presentación) y `2023-2026`
# MAGIC (único tramo con medio de presentación reportado, que sí lo incluye).
# MAGIC
# MAGIC Salidas: `gold_itemsets_frecuentes`, `gold_reglas`, `gold_reglas_por_anio`, `gold_benchmark`.

# COMMAND ----------

# MAGIC %pip install pyfim==6.28 -q

# COMMAND ----------

import json
import math
import time
from itertools import combinations

import fim
import numpy as np
import pandas as pd

CATALOG = "workspace"
SCHEMA = "osiptel"
TRANSACTIONS = f"{CATALOG}.{SCHEMA}.gold_transacciones"
T_ITEMSETS = f"{CATALOG}.{SCHEMA}.gold_itemsets_frecuentes"
T_RULES = f"{CATALOG}.{SCHEMA}.gold_reglas"
T_RULES_YEAR = f"{CATALOG}.{SCHEMA}.gold_reglas_por_anio"
T_BENCH = f"{CATALOG}.{SCHEMA}.gold_benchmark"

MIN_SUPPORT = 0.005
MIN_CONFIDENCE = 0.60
MIN_LIFT = 1.2
CONSEQUENT_PREFIX = "sentido="
STABILITY_YEARS = [2023, 2024, 2025]
STABILITY_MIN_YEARS = 2
# (first year, last year, include medio items). Medio was not collected before 2023 (see Silver), so it is only
# used in the 2023-2026 period; including it in the full history would mix a 2023+ attribute into 2016-2022 data.
PERIODS = {"2016-2026": (2016, 2026, False), "2023-2026": (2023, 2026, True)}
MEDIO_PREFIX = "medio="

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Carga de la base transaccional y matriz binaria
# MAGIC La matriz binaria (transacción × ítem) permite recalcular de forma exacta el soporte ponderado de cualquier itemset
# MAGIC en cualquier año; se usa para validar el algoritmo y medir la estabilidad temporal.

# COMMAND ----------

tx = spark.table(TRANSACTIONS).select("anio", "items", "peso").toPandas()
tx["items"] = tx["items"].map(tuple)

all_items = sorted({i for its in tx["items"] for i in its})
item_index = {it: k for k, it in enumerate(all_items)}
X = np.zeros((len(tx), len(all_items)), dtype=bool)
for r, its in enumerate(tx["items"]):
    X[r, [item_index[i] for i in its]] = True
weights = tx["peso"].to_numpy(dtype=np.int64)
years = tx["anio"].to_numpy()


def weighted_count(itemset, mask):
    """Exact number of complaints whose transaction contains every item of itemset, within mask."""
    cols = [item_index[i] for i in itemset]
    contains = X[:, cols].all(axis=1) if cols else np.ones(len(X), dtype=bool)
    return int(weights[contains & mask].sum())


print(f"Transactions: {len(tx):,} | items: {len(all_items)} | complaints: {weights.sum():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Funciones de minado y generación de reglas

# COMMAND ----------


def weighted_db(mask, include_medio):
    """{transaction: weight} with identical transactions merged (pyfim multiplicities)."""
    sub = tx[mask]
    if not include_medio:
        sub = sub.assign(items=sub["items"].map(lambda its: tuple(i for i in its if not i.startswith(MEDIO_PREFIX))))
    return sub.groupby("items")["peso"].sum().to_dict()


def mine(algo, db, min_count):
    """Frequent itemsets as {frozenset: weighted support count}. algo: fim.fpgrowth or fim.apriori."""
    return {frozenset(s): int(c) for s, c in algo(db, target="s", supp=-min_count, zmin=1, report="a")}


def build_rules(itemsets, total):
    """Rules antecedent -> one sentido item, with the parcial's thresholds and redundancy pruning."""
    rows = []
    for itemset, count in itemsets.items():
        consequents = [i for i in itemset if i.startswith(CONSEQUENT_PREFIX)]
        if len(consequents) != 1:
            continue
        cons = consequents[0]
        ante = itemset - {cons}
        if not ante:
            continue
        support = count / total
        confidence = count / itemsets[ante]
        lift = confidence / (itemsets[frozenset([cons])] / total)
        rows.append({"antecedente": ante, "consecuente": cons, "reclamos": count,
                     "soporte": support, "confianza": confidence, "lift": lift})
    rules = pd.DataFrame(rows)
    rules = rules[(rules.soporte >= MIN_SUPPORT) & (rules.confianza >= MIN_CONFIDENCE) & (rules.lift > MIN_LIFT)]

    # Non-redundant: keep a rule only if it beats every more general rule with the same consequent
    def best_general_confidence(ante, cons):
        best = 0.0
        for k in range(1, len(ante)):
            for sub in combinations(ante, k):
                sub = frozenset(sub)
                if sub in itemsets:  # sub-rule metrics, thresholds aside
                    best = max(best, itemsets[sub | {cons}] / itemsets[sub] if (sub | {cons}) in itemsets else 0.0)
        return best

    rules["mejora"] = [r.confianza - best_general_confidence(r.antecedente, r.consecuente) for r in rules.itertuples()]
    return rules[rules.mejora > 0].sort_values(["lift", "soporte"], ascending=False).reset_index(drop=True)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Minado por período, benchmark contra Apriori y validación exacta

# COMMAND ----------

itemset_frames, rule_frames, bench_rows, checks = [], [], [], {}

for period, (y0, y1, include_medio) in PERIODS.items():
    mask = (years >= y0) & (years <= y1)
    db = weighted_db(mask, include_medio)
    total = int(weights[mask].sum())
    min_count = math.ceil(MIN_SUPPORT * total)

    t0 = time.perf_counter(); fp = mine(fim.fpgrowth, db, min_count); t_fp = time.perf_counter() - t0
    t0 = time.perf_counter(); ap = mine(fim.apriori, db, min_count); t_ap = time.perf_counter() - t0

    # Exact validation: every itemset's weighted support recomputed from the binary matrix
    mismatches = sum(weighted_count(s, mask) != c for s, c in fp.items())

    checks[period] = {
        "transactions": len(db), "complaints": total, "min_count": min_count,
        "frequent_itemsets": len(fp), "fpgrowth_equals_apriori": fp == ap, "support_mismatches": mismatches,
    }
    if fp != ap or mismatches:
        raise AssertionError(f"Algorithm consistency failed for {period}: {checks[period]}")
    bench_rows += [
        {"periodo": period, "algoritmo": "FP-Growth", "segundos": t_fp, "itemsets": len(fp), "transacciones": len(db)},
        {"periodo": period, "algoritmo": "Apriori", "segundos": t_ap, "itemsets": len(ap), "transacciones": len(db)},
    ]

    itemset_frames.append(pd.DataFrame(
        [{"periodo": period, "items": sorted(s), "n_items": len(s), "reclamos": c, "soporte": c / total}
         for s, c in fp.items()]
    ))
    rules = build_rules(fp, total)
    rules.insert(0, "periodo", period)
    rule_frames.append(rules)
    print(period, checks[period], f"rules={len(rules)}")

rules = pd.concat(rule_frames, ignore_index=True)
rules.insert(0, "regla_id", [f"R{k + 1:03d}" for k in range(len(rules))])

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Estabilidad temporal
# MAGIC Cada regla se re-evalúa año por año sobre los reclamos de ese año. Una regla es **estable** si mantiene lift > 1,2
# MAGIC en al menos 2 de los años 2023, 2024 y 2025.

# COMMAND ----------

year_rows = []
for r in rules.itertuples():
    for y in sorted(set(years)):
        m = years == y
        total_y = int(weights[m].sum())
        n_ante = weighted_count(r.antecedente, m)
        n_rule = weighted_count(r.antecedente | {r.consecuente}, m)
        n_cons = weighted_count([r.consecuente], m)
        conf = n_rule / n_ante if n_ante else None
        lift = conf / (n_cons / total_y) if conf is not None and n_cons else None
        year_rows.append({"regla_id": r.regla_id, "periodo": r.periodo, "anio": int(y), "reclamos": n_rule,
                          "soporte": n_rule / total_y, "confianza": conf, "lift": lift})
rules_year = pd.DataFrame(year_rows)

ok = rules_year[rules_year.anio.isin(STABILITY_YEARS) & (rules_year.lift > MIN_LIFT)]
years_ok = ok.groupby("regla_id").size()
rules["anios_estables"] = rules.regla_id.map(years_ok).fillna(0).astype(int)
rules["estable"] = rules.anios_estables >= STABILITY_MIN_YEARS

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Persistencia

# COMMAND ----------

rules_out = rules.assign(
    antecedente=rules.antecedente.map(sorted),
    regla=[" + ".join(sorted(a)) + " → " + c for a, c in zip(rules.antecedente, rules.consecuente)],
    n_antecedente=rules.antecedente.map(len),
)
for df, table in [
    (pd.concat(itemset_frames, ignore_index=True), T_ITEMSETS),
    (rules_out, T_RULES),
    (rules_year, T_RULES_YEAR),
    (pd.DataFrame(bench_rows), T_BENCH),
]:
    spark.createDataFrame(df).write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(table)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Indicador OE3
# MAGIC Meta: ≥ 10 reglas no triviales y no redundantes con consecuente en el sentido de la resolución; ≥ 70 % estables;
# MAGIC FP-Growth y Apriori obtienen el mismo conjunto.

# COMMAND ----------

summary = {"checks": checks, "benchmark": bench_rows, "periods": {}}
for period in PERIODS:
    p = rules[rules.periodo == period]
    summary["periods"][period] = {
        "rules": int(len(p)),
        "stable_rules": int(p.estable.sum()),
        "stable_pct": round(float(p.estable.mean() * 100), 1) if len(p) else 0.0,
        "by_consequent": p.consecuente.value_counts().to_dict(),
        "top5": [
            f"{' + '.join(sorted(r.antecedente))} → {r.consecuente} "
            f"(sop={r.soporte:.3%}, conf={r.confianza:.1%}, lift={r.lift:.2f})"
            for r in p.head(5).itertuples()
        ],
    }
print(json.dumps(summary, indent=2, ensure_ascii=False))
dbutils.notebook.exit(json.dumps(summary, ensure_ascii=False))
