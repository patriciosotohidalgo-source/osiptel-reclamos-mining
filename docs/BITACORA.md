# Bitácora técnica del proyecto

Registro de decisiones, procedimientos y resultados del Trabajo Final. Cada sección indica a qué apartado del informe alimenta, para facilitar la redacción del capítulo 2.

**Proyecto:** Solución de Data Mining y Big Data basada en reglas de asociación para el descubrimiento de patrones en reclamos de usuarios de OSIPTEL.
**Dataset:** 10.2 "Reclamos resueltos en primera instancia" (portal Punku, OSIPTEL).
**Metodología:** CRISP-DM.

---

## Índice

1. [Decisiones de plataforma](#1-decisiones-de-plataforma) → Informe 2.1
2. [Capa Bronze: ingesta](#2-capa-bronze-ingesta) → Informe 2.1 y 2.2 (Comprensión de datos)
3. [Capa Silver: limpieza y homologación](#3-capa-silver-limpieza-y-homologación) → Informe 2.2 (Preparación de datos), OE1
4. [Capa Gold: base transaccional y modelado](#4-capa-gold-base-transaccional-y-modelado) → Informe 2.2 (Modelado), OE2 y OE3
5. [Reproducción](#5-reproducción)

---

## 1. Decisiones de plataforma

| Decisión | Elección | Justificación |
|---|---|---|
| Plataforma de procesamiento | Databricks Free Edition | Plataforma de Big Data con PySpark y Delta Lake sin costo; cómputo serverless. Suficiente para el volumen del dataset (811 163 filas, 20,6 M de reclamos). |
| Formato de almacenamiento | Delta Lake | Formato por defecto de Databricks: Parquet columnar (compresión, preservación de tipos) más registro transaccional (ACID, versionado, *time travel*). |
| Organización de los datos | Arquitectura Medallion (Bronze → Silver → Gold) | Separa el dato crudo, el dato limpio y el dato listo para el modelo; cada capa es trazable y reprocesable. Corresponde a las etapas de la arquitectura propuesta en el informe parcial (Figura 9). |
| Gobierno de datos | Unity Catalog (`workspace.osiptel`) | Catálogo, permisos y linaje centralizados. Los archivos crudos se guardan en el Volume `workspace.osiptel.raw`. |
| Algoritmo principal | FP-Growth (`pyspark.ml.fpm.FPGrowth`) | Distribuido en Spark y más eficiente que Apriori al no generar candidatos. |
| Rol de Apriori | Benchmark de rendimiento sobre una muestra (`mlxtend`) | Apriori y FP-Growth son algoritmos exactos: con el mismo soporte producen los mismos itemsets. Su coincidencia valida la implementación, no las reglas; la comparación útil es de tiempo y memoria. Spark no incluye Apriori. |
| Control de versiones | GitHub + Git folders de Databricks | Los notebooks se escriben en formato fuente (`.py`) y se versionan; cada integrante sincroniza desde su Git folder. Los datos crudos no se versionan. |
| Visualización | Power BI (conector nativo de Databricks) | Previsto en el informe parcial. Alternativa: AI/BI Dashboards de Databricks. |

**Costo estimado:** US$ 0 (Free Edition).

---

## 2. Capa Bronze: ingesta

**Notebook:** `notebooks/01_bronze_ingesta.py`
**Entrada:** `/Volumes/workspace/osiptel/raw/10.2_reclamos_resueltos.xlsx`
**Salidas:** `workspace.osiptel.bronze_reclamos_resueltos`, `workspace.osiptel.bronze_diccionario_10_2`

### Procedimiento

1. El archivo publicado por OSIPTEL se cargó al Volume `raw` mediante la Databricks CLI.
2. Se leyó la hoja `Dataset` omitiendo las 3 filas de título y la columna A vacía (cabecera en la fila 4).
3. Única transformación permitida en Bronze: nombres de columna en `snake_case` y columnas de auditoría (`_source_file`, `_ingested_at`). Los valores se conservan tal como se publican.
4. La hoja `Diccionario` se guardó como tabla de referencia de valores permisibles.
5. Conciliación automática: el notebook falla si las filas o el total de reclamos difieren del archivo de origen.

### Decisión técnica: motor de lectura

La lectura con `openpyxl` superó los 10 minutos. Se reemplazó por `calamine` (lector en Rust), que lee el mismo archivo en unos 15 segundos. Esto justifica convertir el Excel a Delta una sola vez: las etapas posteriores leen la tabla Delta en segundos.

### Resultados

| Métrica | Valor |
|---|---|
| Filas | 811 163 (conciliado con el origen) |
| Total de reclamos resueltos | 20 660 031 (conciliado con el origen) |
| Período | enero 2016 – junio 2026 |
| Columnas | empresa_operadora, mes, departamento, servicio_involucrado, medio_presentacion, materia_reclamable, sentido_resolucion, reclamos_resueltos |

### Problemas de calidad detectados (Comprensión de datos)

| Problema | Alcance | Ejemplo |
|---|---|---|
| Conteo de reclamos vacío | 4 filas | DIRECTV PERÚ S.R.L., junio 2024 |
| Conteos con artefactos de coma flotante | 11 filas | ENTEL PERÚ S.A., 2016: 44.0000001 |
| Mes registrado en el último día del mes | 49 242 filas, desde diciembre 2025 | `2026-06-30` en lugar de `2026-06-01` |
| Valor centinela `'-'` en medio de presentación | 77 % de los reclamos | 100 % de 2016 a 2022, 0 % desde 2023 |
| Variantes de escritura en empresa operadora | 178 valores distintos | `ENTEL PERÚ S.A.` / `Entel Perú S.A.` |
| Variantes en servicio involucrado | 20 valores distintos | `Servicios Móviles` / `Servicios móviles` |
| Variantes y erratas en medio de presentación | 10 valores distintos | `Página web` / `Página Web`, `peronal` |
| Valores compuestos con `\|` | 2,09 % de los reclamos | `Infundado\|Improcedente` |
| Errata en materia reclamable | 6 reclamos | `Fallta de servicio` |

Distribución del sentido de la resolución (reclamos): Infundado 10,8 M; Fundado 7,1 M; Otros 1,4 M; Improcedente 1,0 M; Parcialmente fundado 0,3 M; Inadmisible 0,02 M.

Concentración: las 10 primeras empresas acumulan el 98,23 % de los reclamos; Lima y Callao concentra el 63 %.

---

## 3. Capa Silver: limpieza y homologación

**Notebook:** `notebooks/02_silver_limpieza.py`
**Entrada:** `bronze_reclamos_resueltos`
**Salidas:** `silver_reclamos_resueltos`, `silver_rechazados`, `silver_catalogo_homologacion`

### Tratamientos aplicados

| Problema | Tratamiento |
|---|---|
| Conteo vacío (4 filas) | Excluidas y registradas en `silver_rechazados` con su motivo |
| Artefactos de coma flotante (11 filas) | Redondeo al entero más cercano |
| Mes en el último día | Normalización al primer día del mes |
| Variantes por mayúsculas, tildes y espacios | Clave normalizada (mayúsculas, sin tildes, espacios colapsados); todas las variantes con la misma clave reciben como etiqueta canónica la variante original con más reclamos |
| Erratas | Diccionario explícito: `peronal` → `Presencial`, `Fallta de servicio` → `Falta de servicio` |
| Centinela `'-'` en medio de presentación | Categoría explícita `No reportado` y columna booleana `medio_reportado` |
| Valores compuestos en materia y sentido | Se separan en arreglos de ítems (`materia_items`, `sentido_items`) y se marca `es_compuesto` |
| Filas idénticas tras homologar | Re-agregación sumando el conteo de reclamos |

### Decisión: medio de presentación fuera de los atributos clave

El centinela `'-'` cubre el 100 % de los registros de 2016 a 2022 y desaparece desde 2023. Se interpreta como un campo **no recolectado** antes de 2023 (ausencia estructural), no como un error de carga. Por eso:

- se excluye de los atributos clave del indicador de OE1;
- se conserva como categoría `No reportado`;
- **las reglas de asociación que involucren el canal de presentación solo son válidas para 2023 en adelante.**

### Resultados

| Métrica | Valor |
|---|---|
| Filas Silver | 667 877 (de 811 163, por re-agregación tras homologar) |
| Filas rechazadas | 4 |
| Total de reclamos | 20 660 031 (conciliado con Bronze) |
| Reclamos con valores compuestos | 2,09 % |

| Atributo | Valores distintos antes | Valores distintos después |
|---|---|---|
| Empresa operadora | 178 | 163 |
| Departamento | 24 | 24 |
| Servicio involucrado | 20 | 13 |
| Medio de presentación | 10 | 7 |
| Materia reclamable (ítems) | 14 | 13 |
| Sentido de la resolución (ítems) | 6 | 6 |

Las 15 empresas unificadas son todas variantes de mayúsculas y minúsculas de la misma razón social. Los nombres similares restantes (p. ej. `ECONOCABLE S.A.C.` / `ECONOCABLE MEDIA S.A.C.`) corresponden a empresas distintas y no se unificaron.

### Indicador OE1

| Indicador | Meta | Resultado |
|---|---|---|
| % de registros válidos (sin centinelas en atributos clave y con categorías homologadas) | ≥ 95 % | **100 %** |
| Variantes duplicadas en los catálogos | 0 | **0** |

---

## 4. Capa Gold: base transaccional y modelado

*Pendiente.*

### Decisión abierta: ponderación por conteo

Cada fila de Silver resume N reclamos; el soporte de las reglas debe medirse en reclamos, no en filas. Alternativas evaluadas:

1. Expandir cada fila según su conteo (20,6 M de transacciones) y ejecutar FP-Growth. Fiel al planteamiento del parcial, pero costoso para la Free Edition.
2. Ejecutar FP-Growth sobre las filas agregadas y recalcular soporte, confianza y lift ponderados por el conteo. Exacto y liviano, porque cada transacción tiene a lo sumo un ítem por atributo; requiere un umbral de soporte bajo en la primera pasada para no perder patrones con pocas filas y muchos reclamos.

---

## 5. Reproducción

1. Subir el Excel al Volume: `databricks fs cp "10.2 RECLAMOS RESUELTOS.xlsx" dbfs:/Volumes/workspace/osiptel/raw/10.2_reclamos_resueltos.xlsx`
2. Ejecutar los notebooks en orden sobre cómputo serverless: `01_bronze_ingesta` → `02_silver_limpieza`.
3. Cada notebook valida su propia conciliación y falla si no se cumple.

---

## Registro de cambios

| Fecha | Cambio |
|---|---|
| 2026-12-11 | Estructura del repositorio, esquema `workspace.osiptel` y Volume `raw` |
| 2026-12-11 | Capa Bronze (`01_bronze_ingesta`) |
| 2026-12-11 | Capa Silver (`02_silver_limpieza`) |
