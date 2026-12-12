# osiptel-reclamos-mining

Solución de Data Mining y Big Data basada en reglas de asociación (FP-Growth) para el descubrimiento de patrones en los reclamos resueltos en primera instancia de OSIPTEL (dataset 10.2 del portal Punku).

Curso 1FIS0299 – Data Mining & Big Data (UPC). Grupo 4.

## Plataforma

Todo el procesamiento se ejecuta en **Databricks Free Edition** (cómputo serverless, PySpark, Delta Lake), siguiendo la arquitectura Medallion:

| Capa | Contenido |
|---|---|
| Bronze | Dataset 10.2 crudo, tal como se publica en Punku |
| Silver | Datos limpios y homologados (OE1) |
| Gold | Base transaccional y reglas de asociación (OE2, OE3) |

## Estructura

```
notebooks/   Notebooks de Databricks en formato fuente (.py)
eda/         Análisis exploratorio del informe parcial
docs/        Bitácora técnica (decisiones y resultados)
```

Los datos crudos (`Datasets-PUNKU-OSIPTEL/`) no se versionan: se cargan a un Volume de Unity Catalog.

## Flujo de trabajo

Los notebooks se editan localmente y se sincronizan con el workspace mediante un *Git folder* de Databricks o la Databricks CLI.
