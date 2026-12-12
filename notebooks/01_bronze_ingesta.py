# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Bronze — Ingesta del dataset 10.2 "Reclamos resueltos"
# MAGIC
# MAGIC **Capa Bronze (arquitectura Medallion).** Carga el archivo publicado por OSIPTEL en el portal Punku
# MAGIC tal como se publica, sin limpieza ni homologación, y lo persiste como tabla Delta gobernada por Unity Catalog.
# MAGIC
# MAGIC | Origen | Destino |
# MAGIC |---|---|
# MAGIC | `/Volumes/workspace/osiptel/raw/10.2_reclamos_resueltos.xlsx` (hoja `Dataset`) | `workspace.osiptel.bronze_reclamos_resueltos` |
# MAGIC | mismo archivo (hoja `Diccionario`) | `workspace.osiptel.bronze_diccionario_10_2` |
# MAGIC
# MAGIC Única transformación permitida en Bronze: nombres de columna en `snake_case` (Delta no admite espacios ni tildes)
# MAGIC y columnas de auditoría (`_source_file`, `_ingested_at`). Los valores se conservan intactos, incluidos los
# MAGIC valores centinela como `'-'`, que se tratan en la capa Silver.

# COMMAND ----------

# MAGIC %pip install python-calamine==0.10.0 -q

# COMMAND ----------

import json
from datetime import datetime, timezone

import pandas as pd
from pyspark.sql import functions as F

CATALOG = "workspace"
SCHEMA = "osiptel"
SOURCE_FILE = f"/Volumes/{CATALOG}/{SCHEMA}/raw/10.2_reclamos_resueltos.xlsx"
TABLE_DATA = f"{CATALOG}.{SCHEMA}.bronze_reclamos_resueltos"
TABLE_DICT = f"{CATALOG}.{SCHEMA}.bronze_diccionario_10_2"

# Original Punku header -> snake_case column name
COLUMN_MAP = {
    "Empresa operadora": "empresa_operadora",
    "Mes": "mes",
    "Departamento": "departamento",
    "Servicio involucrado": "servicio_involucrado",
    "Medio de presentación": "medio_presentacion",
    "Materia reclamable": "materia_reclamable",
    "Sentido de la resolución": "sentido_resolucion",
    "Reclamos Resueltos": "reclamos_resueltos",
}

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Lectura de la hoja `Dataset`
# MAGIC El archivo trae 3 filas de título antes de la cabecera (fila 4) y la columna A vacía, por eso `header=3` y `usecols="B:I"`.

# COMMAND ----------

pdf = pd.read_excel(
    SOURCE_FILE,
    sheet_name="Dataset",
    header=3,
    usecols="B:I",
    engine="calamine",  # Rust-based reader, ~40x faster than openpyxl on this file
)

missing = set(COLUMN_MAP) - set(pdf.columns)
if missing:
    raise ValueError(f"Unexpected source layout, missing columns: {sorted(missing)}")

pdf = pdf.rename(columns=COLUMN_MAP)[list(COLUMN_MAP.values())]
pdf = pdf.dropna(how="all")  # trailing blank rows of the sheet

text_cols = [c for c in pdf.columns if c not in ("mes", "reclamos_resueltos")]
pdf[text_cols] = pdf[text_cols].astype("string")
pdf["mes"] = pd.to_datetime(pdf["mes"]).dt.date
# Kept as DOUBLE, exactly as published: the source has 4 empty counts (DIRECTV, 2024-06) and 11 float
# artifacts (ENTEL, 2016, e.g. 44.0000001). Silver casts to integer and documents both issues.
pdf["reclamos_resueltos"] = pdf["reclamos_resueltos"].astype("float64")

print(f"Rows read: {len(pdf):,}")
pdf.head()

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Escritura de la tabla Delta Bronze

# COMMAND ----------

ingested_at = datetime.now(timezone.utc)

df = (
    spark.createDataFrame(pdf)
    .withColumn("_source_file", F.lit(SOURCE_FILE))
    .withColumn("_ingested_at", F.lit(ingested_at))
)

(
    df.write.format("delta")
    .mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(TABLE_DATA)
)

spark.sql(f"""
COMMENT ON TABLE {TABLE_DATA} IS
'Bronze: dataset 10.2 Reclamos resueltos en primera instancia (OSIPTEL Punku), cargado sin transformaciones. Cada fila agrega N reclamos (columna reclamos_resueltos).'
""")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Hoja `Diccionario`
# MAGIC Se conserva como catálogo de referencia (valores permisibles) para la homologación en Silver.

# COMMAND ----------

pdf_dict = pd.read_excel(
    SOURCE_FILE,
    sheet_name="Diccionario",
    header=1,
    usecols="B:D",
    engine="calamine",
    dtype="string",
)
pdf_dict.columns = ["nombre_campo", "descripcion_campo", "valores_permisibles"]
pdf_dict = pdf_dict.dropna(how="all")
pdf_dict["nombre_campo"] = pdf_dict["nombre_campo"].ffill()  # field name is only on its first row

(
    spark.createDataFrame(pdf_dict)
    .withColumn("_source_file", F.lit(SOURCE_FILE))
    .withColumn("_ingested_at", F.lit(ingested_at))
    .write.format("delta")
    .mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(TABLE_DICT)
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Conciliación
# MAGIC La tabla Delta debe contener exactamente las mismas filas y el mismo total de reclamos que el archivo de origen.

# COMMAND ----------

bronze = spark.table(TABLE_DATA)
stats = bronze.agg(
    F.count("*").alias("rows"),
    F.sum("reclamos_resueltos").alias("total_reclamos"),
    F.min("mes").alias("mes_min"),
    F.max("mes").alias("mes_max"),
).first()

summary = {
    "source_rows": int(len(pdf)),
    "source_total_reclamos": round(float(pdf["reclamos_resueltos"].sum()), 3),
    "bronze_rows": int(stats["rows"]),
    "bronze_total_reclamos": round(float(stats["total_reclamos"]), 3),
    "mes_min": str(stats["mes_min"]),
    "mes_max": str(stats["mes_max"]),
    "null_reclamos_rows": int(pdf["reclamos_resueltos"].isna().sum()),
    "non_integer_reclamos_rows": int((pdf["reclamos_resueltos"].dropna() % 1 != 0).sum()),
    "mes_not_first_day_rows": int((pd.to_datetime(pdf["mes"]).dt.day != 1).sum()),
    "dictionary_rows": int(len(pdf_dict)),
    "distinct_values": {
        c: bronze.select(c).distinct().count()
        for c in ["empresa_operadora", "departamento", "servicio_involucrado",
                  "medio_presentacion", "materia_reclamable", "sentido_resolucion"]
    },
}
summary["reconciled"] = (
    summary["source_rows"] == summary["bronze_rows"]
    and summary["source_total_reclamos"] == summary["bronze_total_reclamos"]
)
if not summary["reconciled"]:
    raise AssertionError(f"Bronze does not reconcile with source: {summary}")

print(json.dumps(summary, indent=2, ensure_ascii=False))
dbutils.notebook.exit(json.dumps(summary, ensure_ascii=False))
