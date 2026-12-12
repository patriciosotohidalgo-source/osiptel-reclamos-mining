# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Gold — Base transaccional ponderada (OE2)
# MAGIC
# MAGIC Convierte cada fila de Silver en una **transacción**: el conjunto de ítems `atributo=valor` que describe a un grupo
# MAGIC de reclamos resueltos, con un **peso** igual al número de reclamos que representa.
# MAGIC
# MAGIC | Atributo | Ítem | Regla |
# MAGIC |---|---|---|
# MAGIC | Empresa operadora | `empresa=…` | 1 por transacción |
# MAGIC | Departamento | `departamento=…` | 1 por transacción |
# MAGIC | Servicio involucrado | `servicio=…` | 1 por transacción |
# MAGIC | Medio de presentación | `medio=…` | 0 o 1: se omite cuando no fue reportado (2016–2022) |
# MAGIC | Materia reclamable | `materia=…` | 1 o más (valores compuestos) |
# MAGIC | Sentido de la resolución | `sentido=…` | 1 o más (valores compuestos) |
# MAGIC
# MAGIC Transacciones idénticas del mismo año se agregan sumando su peso. El soporte de las reglas se mide en **reclamos**
# MAGIC (suma de pesos), no en filas: así una fila que resume 5 000 reclamos pesa 5 000 veces más que una que resume uno.
# MAGIC
# MAGIC Salidas: `gold_transacciones`, `gold_items`.

# COMMAND ----------

import json

from pyspark.sql import functions as F

CATALOG = "workspace"
SCHEMA = "osiptel"
SILVER = f"{CATALOG}.{SCHEMA}.silver_reclamos_resueltos"
TRANSACTIONS = f"{CATALOG}.{SCHEMA}.gold_transacciones"
ITEMS = f"{CATALOG}.{SCHEMA}.gold_items"

SINGLE_ATTRIBUTES = {"empresa": "empresa_operadora", "departamento": "departamento", "servicio": "servicio_involucrado"}

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Construcción de las transacciones

# COMMAND ----------

silver = spark.table(SILVER)


def item(prefix, col):
    return F.concat(F.lit(f"{prefix}="), col)


empty = F.array().cast("array<string>")
items_col = F.array_sort(
    F.array_distinct(
        F.flatten(
            F.array(
                *[F.array(item(p, F.col(c))) for p, c in SINGLE_ATTRIBUTES.items()],
                F.when(F.col("medio_reportado"), F.array(item("medio", F.col("medio_presentacion")))).otherwise(empty),
                F.transform("materia_items", lambda x: item("materia", x)),
                F.transform("sentido_items", lambda x: item("sentido", x)),
            )
        )
    )
)

transactions = (
    silver.withColumn("items", items_col)
    .groupBy("anio", "items")
    .agg(F.sum("reclamos_resueltos").alias("peso"), F.count("*").alias("filas_silver"))
    .withColumn("n_items", F.size("items"))
)
transactions.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(TRANSACTIONS)
spark.sql(f"""
COMMENT ON TABLE {TRANSACTIONS} IS
'Gold: base transaccional ponderada. Cada fila es un conjunto de ítems atributo=valor con peso = número de reclamos resueltos que representa, por año.'
""")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Catálogo de ítems
# MAGIC Soporte de cada ítem individual sobre el total de reclamos (todo el período).

# COMMAND ----------

tx = spark.table(TRANSACTIONS)
total = tx.agg(F.sum("peso")).first()[0]
items_catalog = (
    tx.select(F.explode("items").alias("item"), "peso")
    .groupBy("item")
    .agg(F.sum("peso").alias("reclamos"))
    .withColumn("atributo", F.split("item", "=").getItem(0))
    .withColumn("valor", F.expr("substring(item, length(atributo) + 2)"))
    .withColumn("soporte", F.col("reclamos") / F.lit(total))
    .select("atributo", "valor", "item", "reclamos", "soporte")
)
items_catalog.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(ITEMS)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Validación e indicador OE2
# MAGIC **% de reclamos conciliados** = Σ reclamos en la base transaccional / Σ reclamos válidos de Silver × 100. Meta: 100 %.
# MAGIC Además, cada transacción debe tener exactamente un ítem por atributo simple, a lo sumo un medio y al menos una
# MAGIC materia y un sentido.

# COMMAND ----------

silver_total = silver.agg(F.sum("reclamos_resueltos")).first()[0]


def count_prefix(prefix):
    return F.size(F.filter("items", lambda i: i.startswith(f"{prefix}=")))


malformed = tx.filter(
    (count_prefix("empresa") != 1)
    | (count_prefix("departamento") != 1)
    | (count_prefix("servicio") != 1)
    | (count_prefix("medio") > 1)
    | (count_prefix("materia") < 1)
    | (count_prefix("sentido") < 1)
).count()

per_year = {
    str(r["anio"]): {"transacciones": r["n"], "reclamos": r["peso"]}
    for r in tx.groupBy("anio").agg(F.count("*").alias("n"), F.sum("peso").alias("peso")).orderBy("anio").collect()
}
stats = tx.agg(
    F.count("*").alias("n"), F.max("n_items").alias("max_items"), F.avg("n_items").alias("avg_items"),
    F.max("peso").alias("max_peso"),
).first()

summary = {
    "silver_rows": silver.count(),
    "transactions": int(stats["n"]),
    "distinct_items": items_catalog.count(),
    "avg_items_per_transaction": round(float(stats["avg_items"]), 2),
    "max_items_per_transaction": int(stats["max_items"]),
    "max_weight": int(stats["max_peso"]),
    "silver_total_reclamos": int(silver_total),
    "transactions_total_reclamos": int(total),
    "oe2_reconciled_pct": round(total / silver_total * 100, 4),
    "malformed_transactions": int(malformed),
    "per_year": per_year,
}
if total != silver_total or malformed != 0:
    raise AssertionError(f"Gold transactions validation failed: {summary}")

print(json.dumps(summary, indent=2, ensure_ascii=False))
dbutils.notebook.exit(json.dumps(summary, ensure_ascii=False))
