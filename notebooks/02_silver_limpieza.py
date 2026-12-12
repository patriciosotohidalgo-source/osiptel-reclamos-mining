# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Silver — Limpieza y homologación (OE1)
# MAGIC
# MAGIC **Capa Silver (arquitectura Medallion).** Toma la tabla Bronze y produce un conjunto limpio y homologado,
# MAGIC listo para construir la base transaccional de reglas de asociación.
# MAGIC
# MAGIC | Problema de calidad detectado en Bronze | Tratamiento en Silver |
# MAGIC |---|---|
# MAGIC | 4 filas sin conteo de reclamos (DIRECTV, 2024-06) | Se excluyen y se registran en `silver_rechazados` |
# MAGIC | 11 conteos con artefactos de coma flotante (ENTEL, 2016; p. ej. 44.0000001) | Redondeo al entero más cercano |
# MAGIC | 49 242 filas con `mes` en el último día del mes (desde 2025-12) | Normalización al primer día del mes |
# MAGIC | Variantes por mayúsculas, tildes y espacios (p. ej. `ENTEL PERÚ S.A.` / `Entel Perú S.A.`) | Clave normalizada + etiqueta canónica |
# MAGIC | Errores tipográficos (`peronal`, `Fallta de servicio`) | Diccionario explícito de correcciones |
# MAGIC | Valor centinela `'-'` en medio de presentación (100 % de 2016–2022, 0 % desde 2023) | Categoría explícita `No reportado` |
# MAGIC | Valores compuestos con `|` en materia y sentido (p. ej. `Infundado|Improcedente`) | Se separan en arreglos de ítems |
# MAGIC
# MAGIC Salidas: `silver_reclamos_resueltos`, `silver_rechazados`, `silver_catalogo_homologacion`.

# COMMAND ----------

import json

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

CATALOG = "workspace"
SCHEMA = "osiptel"
BRONZE = f"{CATALOG}.{SCHEMA}.bronze_reclamos_resueltos"
SILVER = f"{CATALOG}.{SCHEMA}.silver_reclamos_resueltos"
REJECTED = f"{CATALOG}.{SCHEMA}.silver_rechazados"
CATALOG_TABLE = f"{CATALOG}.{SCHEMA}.silver_catalogo_homologacion"

SENTINEL = "-"
NOT_REPORTED = "No reportado"
MULTI_SEPARATOR = "|"

SCALAR_COLUMNS = ["empresa_operadora", "departamento", "servicio_involucrado", "medio_presentacion"]
MULTI_COLUMNS = ["materia_reclamable", "sentido_resolucion"]
# Attributes that must be free of sentinels for a record to count as valid (OE1 indicator).
# medio_presentacion is excluded: it was not collected before 2023 (structural absence, not an error).
KEY_ATTRIBUTES = ["empresa_operadora", "departamento", "servicio_involucrado", "materia_reclamable", "sentido_resolucion"]

# Typos found while profiling, keyed by normalized key (see norm_key)
TYPO_FIXES = {
    "PERONAL": "PRESENCIAL",
    "FALLTA DE SERVICIO": "FALTA DE SERVICIO",
}

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Funciones de homologación
# MAGIC La **clave normalizada** elimina diferencias de mayúsculas, tildes y espacios. Todas las variantes con la misma clave
# MAGIC reciben como **etiqueta canónica** la variante original con más reclamos (p. ej. `ENTEL PERÚ S.A.`).

# COMMAND ----------

ACCENTED = "ÁÉÍÓÚÜáéíóúü"
PLAIN = "AEIOUUaeiouu"


def norm_key(col):
    """Uppercase, accent-free, whitespace-collapsed key, with known typos fixed."""
    key = F.upper(F.trim(F.regexp_replace(F.translate(col, ACCENTED, PLAIN), r"\s+", " ")))
    for wrong, right in TYPO_FIXES.items():
        key = F.when(key == wrong, F.lit(right)).otherwise(key)
    return key


def build_mapping(values: DataFrame, column: str) -> DataFrame:
    """values: (raw, reclamos). Returns (columna, valor_original, clave, valor_homologado, filas, reclamos)."""
    stats = (
        values.groupBy("raw")
        .agg(F.count("*").alias("filas"), F.sum("reclamos").alias("reclamos"))
        .withColumn("clave", norm_key(F.col("raw")))
    )
    # Canonical label: the original variant with most complaints within the key; for keys changed by a
    # typo fix, the winning variant comes from the corrected spelling because it carries more volume.
    ranked = stats.withColumn(
        "rk", F.row_number().over(Window.partitionBy("clave").orderBy(F.desc("reclamos"), F.asc("raw")))
    )
    labels = ranked.filter("rk = 1").select("clave", F.col("raw").alias("valor_homologado"))
    return (
        stats.join(labels, "clave")
        .select(
            F.lit(column).alias("columna"),
            F.col("raw").alias("valor_original"),
            "clave",
            "valor_homologado",
            "filas",
            "reclamos",
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Carga de Bronze y separación de registros rechazados

# COMMAND ----------

bronze = spark.table(BRONZE)
bronze_stats = bronze.agg(F.count("*").alias("rows"), F.sum("reclamos_resueltos").alias("reclamos")).first()

rejected = (
    bronze.filter(F.col("reclamos_resueltos").isNull() | (F.col("reclamos_resueltos") <= 0))
    .withColumn(
        "motivo",
        F.when(F.col("reclamos_resueltos").isNull(), F.lit("Conteo de reclamos vacío"))
        .otherwise(F.lit("Conteo de reclamos no positivo")),
    )
)
rejected.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(REJECTED)

base = (
    bronze.filter(F.col("reclamos_resueltos") > 0)
    .withColumn("reclamos_resueltos", F.round("reclamos_resueltos").cast("long"))
    .withColumn("mes", F.trunc("mes", "month"))
    .withColumn(
        "medio_presentacion",
        F.when(F.trim("medio_presentacion") == SENTINEL, F.lit(NOT_REPORTED)).otherwise(F.col("medio_presentacion")),
    )
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Catálogo de homologación
# MAGIC Atributos simples: un valor por fila. Atributos compuestos (materia y sentido): se homologa cada ítem por separado.

# COMMAND ----------

mappings = [
    build_mapping(base.select(F.col(c).alias("raw"), F.col("reclamos_resueltos").alias("reclamos")), c)
    for c in SCALAR_COLUMNS
]
for c in MULTI_COLUMNS:
    items = base.select(
        F.explode(F.split(F.col(c), r"\|")).alias("raw"), F.col("reclamos_resueltos").alias("reclamos")
    ).withColumn("raw", F.trim("raw"))
    mappings.append(build_mapping(items, c))

catalog = mappings[0]
for m in mappings[1:]:
    catalog = catalog.unionByName(m)
catalog.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(CATALOG_TABLE)
catalog = spark.table(CATALOG_TABLE)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Aplicación de la homologación
# MAGIC Tras homologar, filas que antes diferían solo por la escritura pasan a ser idénticas; se re-agregan sumando el conteo.

# COMMAND ----------

silver = base
for c in SCALAR_COLUMNS:
    lookup = catalog.filter(F.col("columna") == c).select(
        F.col("valor_original").alias(c), F.col("valor_homologado").alias(f"{c}__h")
    )
    silver = silver.join(F.broadcast(lookup), c, "left").drop(c).withColumnRenamed(f"{c}__h", c)

for c in MULTI_COLUMNS:
    pairs = catalog.filter(F.col("columna") == c).select("valor_original", "valor_homologado").collect()
    item_map = F.create_map(*[F.lit(x) for p in pairs for x in (p["valor_original"], p["valor_homologado"])])
    silver = silver.withColumn(
        c,
        F.array_join(
            F.array_sort(F.array_distinct(F.transform(F.split(F.col(c), r"\|"), lambda i: item_map[F.trim(i)]))),
            MULTI_SEPARATOR,
        ),
    )

group_cols = ["mes", *SCALAR_COLUMNS, *MULTI_COLUMNS]
silver = (
    silver.groupBy(*group_cols)
    .agg(F.sum("reclamos_resueltos").alias("reclamos_resueltos"))
    .withColumn("anio", F.year("mes"))
    .withColumn("medio_reportado", F.col("medio_presentacion") != NOT_REPORTED)
    .withColumn("materia_items", F.split("materia_reclamable", r"\|"))
    .withColumn("sentido_items", F.split("sentido_resolucion", r"\|"))
    .withColumn("es_compuesto", (F.size("materia_items") > 1) | (F.size("sentido_items") > 1))
    .select(
        "mes", "anio", "empresa_operadora", "departamento", "servicio_involucrado",
        "medio_presentacion", "medio_reportado", "materia_reclamable", "materia_items",
        "sentido_resolucion", "sentido_items", "es_compuesto", "reclamos_resueltos",
    )
)

silver.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(SILVER)
spark.sql(f"""
COMMENT ON TABLE {SILVER} IS
'Silver: dataset 10.2 limpio y homologado (mes normalizado, categorías canónicas, ítems compuestos separados, conteos enteros). Ver silver_catalogo_homologacion y silver_rechazados.'
""")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Validación e indicador OE1
# MAGIC **% de registros válidos** = registros sin valores centinela en atributos clave y con categorías homologadas / total × 100. Meta: ≥ 95 %.
# MAGIC **Variantes duplicadas** tras la homologación (dos etiquetas con la misma clave). Meta: 0.

# COMMAND ----------

silver_t = spark.table(SILVER)
silver_stats = silver_t.agg(F.count("*").alias("rows"), F.sum("reclamos_resueltos").alias("reclamos")).first()
rejected_stats = spark.table(REJECTED).agg(
    F.count("*").alias("rows"), F.coalesce(F.sum("reclamos_resueltos"), F.lit(0)).alias("reclamos")
).first()

# OE1 valid records, measured on the Bronze rows
sentinel_in_key = F.lit(False)
for c in KEY_ATTRIBUTES:
    sentinel_in_key = sentinel_in_key | F.col(c).isNull() | (F.trim(F.col(c)) == SENTINEL) | (F.trim(F.col(c)) == "")
valid_rows = bronze.filter(F.col("reclamos_resueltos") > 0).filter(~sentinel_in_key).count()

duplicate_variants = (
    silver_t.select(F.explode(F.array(*[F.struct(F.lit(c).alias("col"), F.col(c).alias("v")) for c in SCALAR_COLUMNS])).alias("s"))
    .select("s.col", "s.v").distinct()
    .withColumn("k", norm_key(F.col("v")))
    .groupBy("col", "k").count().filter("count > 1").count()
)

distinct_before = {c: bronze.select(c).distinct().count() for c in SCALAR_COLUMNS}
distinct_before.update({
    c: bronze.select(F.explode(F.split(F.col(c), r"\|")).alias("i")).select(F.trim("i")).distinct().count()
    for c in MULTI_COLUMNS
})
distinct_after = {c: silver_t.select(c).distinct().count() for c in SCALAR_COLUMNS}
distinct_after.update({c: silver_t.select(F.explode(f"{c.split('_')[0]}_items")).distinct().count() for c in MULTI_COLUMNS})

summary = {
    "bronze_rows": int(bronze_stats["rows"]),
    "bronze_total_reclamos": round(float(bronze_stats["reclamos"]), 3),
    "rejected_rows": int(rejected_stats["rows"]),
    "silver_rows": int(silver_stats["rows"]),
    "silver_total_reclamos": int(silver_stats["reclamos"]),
    "oe1_valid_records_pct": round(valid_rows / bronze_stats["rows"] * 100, 2),
    "oe1_duplicate_variants": int(duplicate_variants),
    "distinct_items_before": distinct_before,
    "distinct_items_after": distinct_after,
    "composite_reclamos_pct": round(
        silver_t.filter("es_compuesto").agg(F.sum("reclamos_resueltos")).first()[0] / silver_stats["reclamos"] * 100, 2
    ),
    "medio_reported_from_year": silver_t.filter("medio_reportado").agg(F.min("anio")).first()[0],
}
# Totals must reconcile: rounding only removes float artifacts (< 1e-6 each)
summary["reconciled"] = summary["silver_total_reclamos"] == round(summary["bronze_total_reclamos"])
if not summary["reconciled"] or summary["oe1_duplicate_variants"] != 0:
    raise AssertionError(f"Silver validation failed: {summary}")

print(json.dumps(summary, indent=2, ensure_ascii=False))
dbutils.notebook.exit(json.dumps(summary, ensure_ascii=False))
