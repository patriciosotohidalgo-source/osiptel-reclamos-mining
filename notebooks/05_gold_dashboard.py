# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · Gold — Tablas para el dashboard (OE4)
# MAGIC
# MAGIC Prepara tablas de consumo para el AI/BI Dashboard, con etiquetas legibles y cardinalidad acotada.
# MAGIC
# MAGIC | Tabla | Uso en el dashboard |
# MAGIC |---|---|
# MAGIC | `gold_dash_reclamos` | KPIs, tendencia mensual, tasa de fundados por empresa, mapa de calor empresa × departamento |
# MAGIC | `gold_dash_reglas` | Dispersión soporte–confianza–lift y tabla de reglas |
# MAGIC | `gold_dash_reglas_anio` | Estabilidad temporal: lift de cada regla por año |
# MAGIC | `gold_dash_flujo` | Grafo de asociaciones (Sankey ítem → sentido de la resolución) |
# MAGIC
# MAGIC **Tasa de reclamos fundados** = reclamos con sentido *Fundado* o *Parcialmente fundado* / reclamos resueltos.

# COMMAND ----------

from pyspark.sql import functions as F

CATALOG = "workspace"
SCHEMA = "osiptel"
T = lambda name: f"{CATALOG}.{SCHEMA}.{name}"  # noqa: E731

TOP_COMPANIES = 8
OTHER_COMPANIES = "OTRAS OPERADORAS"
FOUNDED = ["Fundado", "Parcialmente fundado"]
ATTRIBUTE_LABELS = {
    "empresa": "Empresa", "departamento": "Departamento", "servicio": "Servicio",
    "medio": "Medio", "materia": "Materia", "sentido": "Sentido",
}


def save(df, name):
    df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(T(name))


def short_company(col):
    """Company name without legal suffix and country, for chart labels."""
    no_suffix = F.regexp_replace(col, r"\s+(S\.?A\.?A\.?|S\.?A\.?C\.?|S\.?R\.?L\.?|S\.?A\.?|E\.?I\.?R\.?L\.?)\s*$", "")
    return F.trim(F.regexp_replace(no_suffix, r"\s+PERÚ$", ""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Reclamos (hechos agregados)
# MAGIC Las empresas fuera del top 8 por reclamos se agrupan en `OTRAS OPERADORAS` (el top 8 concentra ~98 % de los reclamos).

# COMMAND ----------

silver = spark.table(T("silver_reclamos_resueltos"))
top = [
    r["empresa_operadora"]
    for r in silver.groupBy("empresa_operadora").agg(F.sum("reclamos_resueltos").alias("n"))
    .orderBy(F.desc("n")).limit(TOP_COMPANIES).collect()
]

is_founded = F.exists("sentido_items", lambda s: s.isin(FOUNDED))
reclamos = (
    silver.withColumn(
        "empresa",
        F.when(F.col("empresa_operadora").isin(top), short_company(F.col("empresa_operadora"))).otherwise(F.lit(OTHER_COMPANIES)),
    )
    .withColumn("materia", F.when(F.size("materia_items") > 1, F.lit("Múltiples materias")).otherwise(F.col("materia_reclamable")))
    .withColumn("sentido", F.when(F.size("sentido_items") > 1, F.lit("Múltiple")).otherwise(F.col("sentido_resolucion")))
    .withColumn("reclamos_fundados", F.when(is_founded, F.col("reclamos_resueltos")).otherwise(F.lit(0)))
    .groupBy(
        "mes", "anio", "empresa", "departamento", F.col("servicio_involucrado").alias("servicio"),
        F.col("medio_presentacion").alias("medio"), "materia", "sentido",
    )
    .agg(F.sum("reclamos_resueltos").alias("reclamos"), F.sum("reclamos_fundados").alias("reclamos_fundados"))
)
save(reclamos, "gold_dash_reclamos")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Reglas de asociación con etiquetas legibles

# COMMAND ----------


def pretty_item(col):
    """'empresa=X' -> 'Empresa: X'."""
    expr = col
    for prefix, label in ATTRIBUTE_LABELS.items():
        expr = F.regexp_replace(expr, f"^{prefix}=", f"{label}: ")
    return expr


rules = spark.table(T("gold_reglas"))
dash_rules = rules.select(
    "periodo", "regla_id",
    F.array_join(F.transform("antecedente", pretty_item), " + ").alias("antecedente"),
    F.regexp_replace("consecuente", "^sentido=", "").alias("consecuente"),
    "n_antecedente", "reclamos", "soporte", "confianza", "lift", "mejora", "anios_estables",
    F.when(F.col("estable"), F.lit("Estable")).otherwise(F.lit("No estable")).alias("estabilidad"),
    F.exists("antecedente", lambda i: i == "departamento=LIMA Y CALLAO").alias("incluye_lima"),
)
save(dash_rules, "gold_dash_reglas")

rules_year = (
    spark.table(T("gold_reglas_por_anio"))
    .join(dash_rules.select("periodo", "regla_id", "antecedente", "consecuente", "estabilidad", "lift").withColumnRenamed("lift", "lift_periodo"),
          ["periodo", "regla_id"])
)
save(rules_year, "gold_dash_reglas_anio")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Flujo ítem → sentido (grafo de asociaciones)
# MAGIC Para cada ítem que aparece en el antecedente de una regla, el número de reclamos que contienen a la vez ese ítem
# MAGIC y el sentido de la resolución (soporte del par, tomado de los itemsets frecuentes).

# COMMAND ----------

pairs = (
    spark.table(T("gold_itemsets_frecuentes"))
    .filter(F.col("n_items") == 2)
    .withColumn("cons", F.filter("items", lambda i: i.startswith("sentido=")))
    .filter(F.size("cons") == 1)
    .withColumn("item", F.filter("items", lambda i: ~i.startswith("sentido="))[0])
    .withColumn("consecuente", F.regexp_replace(F.col("cons")[0], "^sentido=", ""))
    .select("periodo", "item", "consecuente", "reclamos")
)
rule_items = (
    rules.select("periodo", F.explode("antecedente").alias("item"), "consecuente", "estable")
    .withColumn("consecuente", F.regexp_replace("consecuente", "^sentido=", ""))
    .groupBy("periodo", "item", "consecuente")
    .agg(F.max(F.col("estable").cast("int")).alias("en_regla_estable"))
)
flow = (
    pairs.join(rule_items, ["periodo", "item", "consecuente"])
    .withColumn("atributo", F.element_at(F.split("item", "="), 1))
    .withColumn("item", pretty_item(F.col("item")))
    .select("periodo", "atributo", "item", "consecuente", "reclamos", (F.col("en_regla_estable") == 1).alias("en_regla_estable"))
)
save(flow, "gold_dash_flujo")

counts = {name: spark.table(T(name)).count() for name in ["gold_dash_reclamos", "gold_dash_reglas", "gold_dash_reglas_anio", "gold_dash_flujo"]}
print(counts)
dbutils.notebook.exit(str(counts))
