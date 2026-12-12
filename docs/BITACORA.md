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
4. [Capa Gold: base transaccional y modelado](#4-capa-gold-base-transaccional-y-modelado) → Informe 2.2 (Modelado), 2.3 (Propuesta visual), OE2, OE3 y OE4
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
| Visualización | AI/BI Dashboards de Databricks | Conexión directa a las tablas Gold, incluido en la Free Edition y definido como código (versionable). Reemplaza a Power BI, previsto en el parcial: Power BI Desktop solo corre en Windows y obligaba a salir de la plataforma. |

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

### 4.1 Base transaccional ponderada (OE2)

**Notebook:** `notebooks/03_gold_transacciones.py`
**Salidas:** `gold_transacciones`, `gold_items`

Cada fila de Silver se convierte en una transacción: el conjunto de ítems `atributo=valor` que describe a un grupo de reclamos, con un **peso** igual al número de reclamos que representa.

| Atributo | Ítem | Regla |
|---|---|---|
| Empresa operadora | `empresa=…` | 1 por transacción |
| Departamento | `departamento=…` | 1 por transacción |
| Servicio involucrado | `servicio=…` | 1 por transacción |
| Medio de presentación | `medio=…` | 0 o 1; se omite cuando no fue reportado (2016–2022) |
| Materia reclamable | `materia=…` | 1 o más (valores compuestos) |
| Sentido de la resolución | `sentido=…` | 1 o más (valores compuestos) |

Las transacciones idénticas del mismo año se agregan sumando su peso.

| Métrica | Valor |
|---|---|
| Transacciones (año × conjunto de ítems) | 148 707 |
| Ítems distintos | 225 |
| Ítems por transacción | 5,71 en promedio; máximo 11 |
| Transacciones mal formadas | 0 |
| **OE2 · % de reclamos conciliados** (meta 100 %) | **100 %** (20 660 031) |

### 4.2 Decisión: FP-Growth ponderado sin expandir los reclamos

Cada transacción representa N reclamos, y el soporte debe medirse en reclamos. Se descartó expandir las filas a 20,6 M de transacciones individuales. En su lugar se usó **FP-Growth ponderado**: el árbol FP almacena un conteo por nodo, por lo que cada transacción distinta se inserta con su peso. El resultado es matemáticamente idéntico a minar los 20,6 M de reclamos, pero sobre unas 29 k a 43 k transacciones distintas por período.

- **Implementación:** `pyfim` (Christian Borgelt), implementación de referencia de FP-Growth y Apriori, que acepta multiplicidades por transacción.
- **Validación de exactitud:** el soporte ponderado de cada itemset frecuente se recalculó por conteo directo sobre la matriz binaria transacción × ítem. Diferencias: **0**.
- **Spark** se usa en las capas de preparación (Bronze, Silver, Gold transaccional). El minado corre en el driver porque, tras la agregación, el volumen ya no requiere distribución: la propia agregación es la técnica de Big Data que reduce el problema unas 420 veces.

### 4.3 Modelado y evaluación (OE3)

**Notebook:** `notebooks/04_gold_modelado.py`
**Salidas:** `gold_itemsets_frecuentes`, `gold_reglas`, `gold_reglas_por_anio`, `gold_benchmark`

| Parámetro | Valor |
|---|---|
| Soporte mínimo | 0,5 % de los reclamos del período |
| Confianza mínima | 60 % |
| Lift mínimo | > 1,2 |
| Consecuente | un único ítem `sentido=…`; el antecedente no contiene ítems de sentido |
| No redundancia | se conserva una regla solo si su confianza supera la de toda regla más general con el mismo consecuente |
| Estabilidad | lift > 1,2 en al menos 2 de los años 2023, 2024 y 2025 |

**Períodos minados:**

- `2016-2026`: todo el histórico, **sin** el atributo medio de presentación (no existía antes de 2023).
- `2023-2026`: único tramo con medio de presentación reportado, que sí lo incluye.

| Período | Transacciones distintas | Reclamos | Itemsets frecuentes | Reglas | Estables | % estables |
|---|---|---|---|---|---|---|
| 2016-2026 | 29 204 | 20 660 031 | 799 | 40 (27 Infundado, 13 Fundado) | 24 | 60,0 % |
| 2023-2026 | 42 781 | 4 749 651 | 1 691 | 131 (80 Infundado, 51 Fundado) | 120 | **91,6 %** |

**Indicador OE3:**

| Meta | 2016-2026 | 2023-2026 |
|---|---|---|
| ≥ 10 reglas no triviales y no redundantes | Cumple (40) | Cumple (131) |
| ≥ 70 % estables | No cumple (60 %) | **Cumple (91,6 %)** |
| FP-Growth y Apriori obtienen el mismo conjunto | Cumple | Cumple |

**Interpretación de la estabilidad:** el histórico completo no alcanza el 70 % porque parte de los patrones de 2016–2022 dejaron de cumplirse desde 2023, año en que además cambió la estructura del reporte (aparece el medio de presentación) y el volumen de reclamos cae a la mitad. Esto constituye un hallazgo en sí mismo: el perfil de los reclamos fundados cambió. Por ello el modelo recomendado para la supervisión actual es el de **2023-2026**.

**Benchmark Apriori vs FP-Growth:** ambos producen exactamente los mismos itemsets. Sobre las transacciones agregadas los dos terminan en milisegundos (FP-Growth entre 1,4 y 1,6 veces más rápido), por lo que la diferencia de rendimiento no es determinante a esta escala: la ganancia principal provino de la agregación ponderada.

**Reglas destacadas (2023-2026, consecuente Fundado):**

| Regla | Soporte | Confianza | Lift |
|---|---|---|---|
| departamento=CAJAMARCA + materia=Calidad e idoneidad + servicio=Televisión de paga → Fundado | 0,52 % | 99,2 % | 3,14 |
| empresa=INTEGRATEL + materia=Calidad e idoneidad + medio=Página web + servicio=Telefonía fija → Fundado | 0,96 % | 97,3 % | 3,08 |
| empresa=INTEGRATEL + materia=Calidad e idoneidad + medio=Página web + servicio=Televisión de paga → Fundado | 0,53 % | 96,8 % | 3,07 |

Patrón general: los reclamos por **calidad e idoneidad en la prestación del servicio** concentran las resoluciones fundadas, especialmente en INTEGRATEL y cuando se presentan por página web.

**Limitaciones a considerar en el informe:**

- Muchas reglas son variantes cercanas (con y sin `departamento=LIMA Y CALLAO`), porque Lima concentra el 63 % de los reclamos.
- La categoría `servicio=Otros servicios` aparece en reglas del histórico y tiene poco valor interpretativo.

### 4.4 Dashboard (OE4)

**Notebook de datos:** `notebooks/05_gold_dashboard.py` → `gold_dash_reclamos`, `gold_dash_reglas`, `gold_dash_reglas_anio`, `gold_dash_flujo`
**Definición:** `dashboard/build_dashboard.py` genera `dashboard/dashboard.json` (AI/BI Dashboard como código)
**Dashboard publicado:** "OSIPTEL · Reclamos y reglas de asociación" (`/sql/dashboardsv3/01f1f5dbcbc41ee78b7b16f917379f6b/published`)

**KPI principal: tasa de fundados** = reclamos fundados o parcialmente fundados / reclamos resueltos. Mide la proporción de reclamos resueltos a favor del usuario y orienta la priorización de la supervisión.

| Página | Vistas | Problema que atiende |
|---|---|---|
| Resumen ejecutivo | KPIs (reclamos resueltos, tasa de fundados, reglas estables, % de reglas estables); reclamos por mes y sentido; tasa de fundados por empresa; reclamos por materia; tasa de fundados por año | Falta de una visión consolidada del comportamiento de los reclamos |
| Reglas de asociación | Dispersión soporte vs confianza coloreada por lift; grafo de asociaciones (Sankey ítem → sentido); tabla de reglas | Patrones multivariables no visibles en los reportes tradicionales |
| Priorización y estabilidad | Mapa de calor empresa × departamento de la tasa de fundados; mapa de calor del lift por año de las 12 reglas estables más fuertes | Priorización de acciones de supervisión y fiscalización |
| Filtros (globales) | Año, empresa, departamento, servicio | Exploración por segmento |

**Decisión sobre el grafo:** AI/BI no tiene gráfico de red nativo. El grafo de asociaciones se representa como un Sankey bipartito ítem → sentido de la resolución, donde el ancho es el número de reclamos que comparten el ítem y el sentido.

**Hallazgos visibles en el dashboard:**

| Empresa | Reclamos | Tasa de fundados |
|---|---|---|
| INTEGRATEL | 13,2 M | 44,4 % |
| AMÉRICA MÓVIL | 4,5 M | 5,8 % |
| ENTEL | 1,6 M | 34,4 % |
| VIETTEL | 0,5 M | 15,6 % |
| TELEFÓNICA MULTIMEDIA | 0,15 M | 75,1 % |
| OTRAS OPERADORAS | 0,4 M | 75,0 % |

La tasa de fundados varía entre 26 % (2023) y 44 % (2022) según el año.

## 5. Reproducción

1. Subir el Excel al Volume: `databricks fs cp "10.2 RECLAMOS RESUELTOS.xlsx" dbfs:/Volumes/workspace/osiptel/raw/10.2_reclamos_resueltos.xlsx`
2. Ejecutar los notebooks en orden sobre cómputo serverless: `01_bronze_ingesta` → `02_silver_limpieza` → `03_gold_transacciones` → `04_gold_modelado` → `05_gold_dashboard`.
3. Desplegar el dashboard: `python dashboard/build_dashboard.py > dashboard/dashboard.json` y `databricks lakeview update <ID> --dataset-catalog workspace --dataset-schema osiptel --serialized-dashboard "$(cat dashboard/dashboard.json)"`, luego `databricks lakeview publish`.
4. Cada notebook valida su propia conciliación y falla si no se cumple.

---

## Registro de cambios

| Fecha | Cambio |
|---|---|
| 2026-12-11 | Estructura del repositorio, esquema `workspace.osiptel` y Volume `raw` |
| 2026-12-11 | Capa Bronze (`01_bronze_ingesta`) |
| 2026-12-11 | Capa Silver (`02_silver_limpieza`) |
| 2026-12-11 | Base transaccional ponderada (`03_gold_transacciones`) |
| 2026-12-11 | Modelado FP-Growth ponderado y evaluación (`04_gold_modelado`) |
| 2026-12-11 | Tablas de dashboard (`05_gold_dashboard`) y AI/BI Dashboard publicado |
