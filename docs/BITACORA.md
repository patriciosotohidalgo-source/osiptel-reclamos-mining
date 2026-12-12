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
5. [Propuesta de valor visual: dashboard](#5-propuesta-de-valor-visual-dashboard-oe4) → Informe 2.3, OE4
6. [Reproducción](#6-reproducción)
7. [Entregables: informe y presentación](#7-entregables-informe-y-presentación)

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

## 5. Propuesta de valor visual: dashboard (OE4)

**Dashboard publicado:** "OSIPTEL · Reclamos y reglas de asociación"
**URL:** `https://dbc-fa44f6fc-f4ec.cloud.databricks.com/sql/dashboardsv3/01f1f5dbcbc41ee78b7b16f917379f6b/published`

Esta sección tiene dos partes: **5.1** explica cómo se construyó (detalle técnico, paso a paso) y **5.2** explica qué aporta cada vista al negocio y por qué se diseñó así.

---

### 5.1 Construcción técnica, paso a paso

#### Paso 1 · Elección de la herramienta

Se evaluaron cuatro alternativas:

| Alternativa | Resultado |
|---|---|
| Power BI Desktop (prevista en el parcial) | Descartada: solo corre en Windows, obliga a salir de Databricks y el `.pbix` no se puede generar como código |
| Databricks App (Streamlit/Dash) | Descartada: mayor esfuerzo de desarrollo para un tablero de solo lectura |
| Tableau Public / Looker Studio | Descartadas: trabajan sobre CSV exportados y pierden la conexión viva con los datos |
| **AI/BI Dashboards de Databricks** | **Elegida**: lee directamente las tablas Gold, viene incluida en la Free Edition y se puede definir como código (JSON) |

#### Paso 2 · Capa de consumo (tablas Gold para el dashboard)

**Notebook:** `notebooks/05_gold_dashboard.py`. Las tablas del modelo no son cómodas para graficar (nombres técnicos como `empresa=INTEGRATEL PERÚ S.A.A.`, 163 empresas, arreglos). Se creó una capa de consumo con etiquetas legibles y cardinalidad acotada:

| Tabla | Filas | Contenido | Transformaciones |
|---|---|---|---|
| `gold_dash_reclamos` | 654 695 | Reclamos por mes, empresa, departamento, servicio, medio, materia y sentido, con `reclamos` y `reclamos_fundados` | Empresas fuera del top 8 → `OTRAS OPERADORAS`; nombres sin sufijo legal (`INTEGRATEL`); materias o sentidos compuestos → `Múltiples materias` / `Múltiple`; `reclamos_fundados` = reclamos con sentido Fundado o Parcialmente fundado |
| `gold_dash_reglas` | 171 | Reglas de ambos períodos con métricas | Antecedente legible (`Empresa: …  + Materia: …`), consecuente sin prefijo, estabilidad como texto, marca `incluye_lima` |
| `gold_dash_reglas_anio` | 1 881 | Lift, confianza y soporte de cada regla en cada año | Unión con la etiqueta de la regla |
| `gold_dash_flujo` | 62 | Pares ítem → sentido para el grafo | Soporte del par tomado de `gold_itemsets_frecuentes`, solo para ítems que aparecen en antecedentes de reglas |

#### Paso 3 · Validación de los datos antes de diseñar

Se ejecutó en el SQL warehouse (Serverless Starter Warehouse, 2X-Small) cada consulta prevista: totales por año, tasa de fundados por empresa, distribución por sentido y materia, conteo de reglas por período, flujo ítem → sentido y lift por año. Esto confirmó que los datos cuentan una historia (no son planos ni vacíos) y definió el diseño. Por ejemplo, la tasa de fundados va del 5,8 % (AMÉRICA MÓVIL) al 75 % (TELEFÓNICA MULTIMEDIA), así que vale la pena compararla entre empresas.

#### Paso 4 · Diseño de datasets y medidas

El dashboard usa 5 datasets SQL sobre la capa de consumo. Las métricas de negocio se definen **una sola vez** como medidas del dataset y todos los widgets las reutilizan con `MEASURE()`:

| Dataset | Origen | Medidas / notas |
|---|---|---|
| `ds_reclamos` | `gold_dash_reclamos` | `Reclamos resueltos = SUM(reclamos)`; `Tasa de fundados = SUM(reclamos_fundados) / SUM(reclamos)` |
| `ds_modelo_kpi` | `gold_dash_reglas` (2023-2026) | 1 fila: reglas, reglas estables, % estables, lift máximo |
| `ds_reglas` | `gold_dash_reglas` | Reglas ordenadas por lift |
| `ds_estabilidad` | `gold_dash_reglas_anio` | Top 12 reglas estables por lift de cada período, sin variantes con Lima y Callao |
| `ds_flujo` | `gold_dash_flujo` | Pares ítem → sentido |

La tasa se calcula como **cociente de sumas** y no como promedio de tasas. Así, al filtrar por año, empresa o departamento, el resultado sigue ponderado por el número real de reclamos.

#### Paso 5 · Dashboard como código

El dashboard no se armó a mano en la interfaz: se definió en `dashboard/build_dashboard.py`, que genera `dashboard/dashboard.json`. Esto permite:

- versionarlo en GitHub junto con los notebooks;
- regenerarlo de forma idéntica;
- revisar cambios como cualquier otro código.

El script usa funciones auxiliares (`widget`, `counter`, `filt`) que garantizan que cada campo de un gráfico coincida con el campo de su consulta, que es la causa más frecuente de widgets rotos. Antes del despliegue se verifica automáticamente esa correspondencia.

#### Paso 6 · Estructura de páginas y widgets

| Página | Widget | Tipo |
|---|---|---|
| Resumen ejecutivo | Reclamos resueltos, Tasa de fundados, Reglas estables, % de reglas estables | `counter` |
| | Reclamos por mes y sentido | `bar` apilado temporal |
| | Tasa de fundados por empresa | `bar` horizontal |
| | Reclamos por materia | `bar` horizontal |
| | Tasa de fundados por año | `bar` |
| Reglas de asociación | Filtros de período (por defecto 2023-2026), sentido y estabilidad | `filter-single-select`, `filter-multi-select` |
| | Dispersión soporte vs confianza, color = lift | `scatter` |
| | Grafo de asociaciones ítem → sentido | `sankey` |
| | Tabla de reglas (resalta lift ≥ 2,5) | `table` |
| Priorización y estabilidad | Filtro de período | `filter-single-select` |
| | Tasa de fundados por empresa × departamento | `heatmap` |
| | Lift por año de las 12 reglas estables más fuertes | `heatmap` con etiquetas |
| Filtros (globales) | Año, empresa, departamento, servicio | `filter-multi-select` |

Decisiones de diseño:

- **Paleta Okabe-Ito**, apta para daltonismo.
- **Colores fijos por sentido**, iguales en todos los gráficos: Fundado en bermellón, Parcialmente fundado en naranja, Infundado en azul.
- **Escalas de color de claro a intenso** para los mapas de calor.
- **Orden fijo de categorías:** las barras de empresa y materia usan un orden explícito, de mayor a menor valor sobre el total. AI/BI ignora el orden personalizado en el eje Y de las barras horizontales (verificado en las capturas), por eso ambos gráficos son barras verticales con el orden fijado en el eje X.
- **Grafo limitado a los 10 ítems con más reclamos por período:** con todos los ítems, las etiquetas del Sankey se superponían.
- **Filtros de período por página:** la página de reglas no se ve afectada por los filtros globales de año, porque las reglas ya están calculadas por período.

#### Paso 7 · Despliegue y publicación (Databricks CLI)

```bash
python dashboard/build_dashboard.py > dashboard/dashboard.json
databricks lakeview create --display-name "OSIPTEL · Reclamos y reglas de asociación" \
  --warehouse-id <WAREHOUSE_ID> --dataset-catalog workspace --dataset-schema osiptel \
  --serialized-dashboard "$(cat dashboard/dashboard.json)" \
  --json '{"parent_path": "/Workspace/Users/<usuario>/osiptel-dev/dashboards"}'
databricks lakeview publish <DASHBOARD_ID> --warehouse-id <WAREHOUSE_ID>
```

Las consultas usan nombres de tabla sin catálogo; `--dataset-catalog` y `--dataset-schema` los completan. Así el dashboard es portable a otro catálogo. Para modificarlo se usa `lakeview update` sobre el mismo ID, seguido de `publish`, lo que conserva el enlace.

---

### 5.2 Explicación para el negocio: qué responde cada vista y por qué

#### Usuarios y propósito

**Usuarios objetivo:** Dirección de Fiscalización e Instrucción, Dirección de Atención y Protección del Usuario y TRASU.
**Propósito:** pasar de reportes descriptivos ("cuántos reclamos hubo") a **evidencia para priorizar la supervisión**: dónde, con qué empresa y en qué tipo de reclamo el usuario termina teniendo la razón.

#### El indicador central: tasa de fundados

> **Tasa de fundados** = reclamos resueltos a favor del usuario (Fundado o Parcialmente fundado) / reclamos resueltos.

**Por qué este indicador y no el número de reclamos.** El volumen depende del tamaño de cada empresa: una operadora con más clientes siempre tendrá más reclamos. La tasa de fundados, en cambio, mide **cuántas veces la propia empresa reconoce que el usuario tenía razón**. Una tasa alta en un segmento señala una falla real del servicio en ese segmento. Una tasa muy baja también es una señal: puede indicar buen servicio o resoluciones de primera instancia que no favorecen al usuario, y vale la pena contrastarla con las apelaciones ante el TRASU.

#### Página 1 · Resumen ejecutivo

**Pregunta que responde:** ¿cómo evolucionan los reclamos y dónde se concentran los reclamos fundados?

| Vista | Qué muestra | Por qué le sirve al negocio | Problema que atiende |
|---|---|---|---|
| KPIs | 20,7 M de reclamos, la tasa de fundados global y la solidez del modelo (120 reglas estables, 91,6 %) | Lectura en 5 segundos del estado general y de cuánto se puede confiar en los patrones | Falta de una visión consolidada |
| Reclamos por mes y sentido | Volumen mensual separado por resultado | Detecta picos y cambios de tendencia; muestra que el volumen bajó desde 2023 | Seguimiento del comportamiento sectorial |
| Tasa de fundados por empresa | Comparación entre operadoras | Ranking directo para priorizar la fiscalización: INTEGRATEL 44 %, ENTEL 34 %, AMÉRICA MÓVIL 5,8 % | Priorización por operadora |
| Reclamos por materia | Qué se reclama | Facturación y cobro domina en volumen (10,3 M), y calidad del servicio es la segunda (4,5 M) | Focalización temática |
| Tasa de fundados por año | Evolución del indicador | Permite ver si la situación mejora o empeora; varía entre 26 % y 44 % | Medición de impacto en el tiempo |

#### Página 2 · Reglas de asociación

**Pregunta que responde:** ¿qué combinaciones de empresa, lugar, servicio, canal y materia predicen que un reclamo se resolverá a favor del usuario?

**Cómo leer una regla.** Ejemplo real:

> **SI** empresa = INTEGRATEL **Y** materia = Calidad e idoneidad del servicio **Y** medio = Página web **Y** servicio = Telefonía fija **ENTONCES** Fundado.
> Confianza 97,3 % · Lift 3,08 · Soporte 0,96 %

En lenguaje de negocio:

- **Confianza 97,3 %:** de cada 100 reclamos con esas características, 97 se resolvieron a favor del usuario.
- **Lift 3,08:** esa combinación hace 3 veces más probable un resultado fundado que el promedio del período. Mientras más alto el lift, más fuerte es la asociación; 1 significa que no hay relación.
- **Soporte 0,96 %:** el patrón abarca casi el 1 % de todos los reclamos del período, unos 45 000 casos. No es una anécdota.

| Vista | Qué muestra | Por qué le sirve al negocio |
|---|---|---|
| Dispersión soporte vs confianza | Cada punto es una regla; arriba a la derecha están las frecuentes y confiables, y el color intenso indica lift alto | Separa los patrones accionables (frecuentes y fuertes) de los marginales |
| Grafo de asociaciones (Sankey) | Qué características alimentan cada resultado y con qué volumen | Muestra de un vistazo qué atributos "empujan" hacia Fundado o Infundado, sin leer reglas una por una |
| Tabla de reglas | Detalle completo, ordenado por lift, con indicador de estabilidad | Base para las acciones de supervisión: cada fila es una hipótesis de fiscalización respaldada por datos |

**Por qué el período 2023-2026 viene seleccionado por defecto.** Es el único tramo que incluye el canal de presentación y su modelo es el más estable (91,6 % de las reglas se sostienen en el tiempo). Es el que describe la situación actual.

#### Página 3 · Priorización y estabilidad

**Pregunta que responde:** ¿dónde actuar primero, y en qué patrones se puede confiar para decidir?

| Vista | Qué muestra | Por qué le sirve al negocio |
|---|---|---|
| Mapa de calor empresa × departamento | Tasa de fundados en cada cruce; más intenso = más reclamos resueltos a favor del usuario | Convierte el análisis en una **lista de prioridades geográficas por operadora**: las celdas más intensas son candidatas a supervisión focalizada |
| Mapa de calor de estabilidad | Lift año a año de las reglas más fuertes | Evita decidir sobre patrones coyunturales: una regla que mantiene lift > 1,2 varios años refleja un problema estructural y no un evento puntual |

#### Hallazgos que el dashboard pone en evidencia

1. **Calidad e idoneidad del servicio es la materia con mayor probabilidad de resolución fundada:** las reglas más fuertes (confianza de 97 a 99 %, lift cercano a 3) la incluyen, especialmente en INTEGRATEL vía página web y en Cajamarca con televisión de paga.
2. **Gran disparidad entre operadoras:** los usuarios obtienen resolución favorable en el 44 % de los reclamos contra INTEGRATEL y en solo el 5,8 % contra AMÉRICA MÓVIL. Esto amerita contrastarlo con las apelaciones y quejas ante el TRASU.
3. **El perfil de los reclamos cambió desde 2023:** solo el 60 % de las reglas del histórico completo se mantiene en 2023–2025. Las decisiones deben basarse en el modelo 2023-2026.

#### Cómo se usa en la operación (proceso To-Be)

1. El supervisor revisa los KPIs y la tendencia en la página de resumen.
2. En el mapa de calor identifica los cruces empresa × departamento con mayor tasa de fundados.
3. En la tabla de reglas confirma qué combinación de servicio, canal y materia explica esa concentración, y verifica que la regla sea estable.
4. Prioriza la acción de supervisión o fiscalización con evidencia cuantitativa (soporte, confianza y lift).
5. Con cada actualización del dataset en Punku se vuelve a ejecutar el pipeline (Bronze → Silver → Gold) y el dashboard se actualiza solo, sin depuración manual.

## 6. Reproducción

1. Subir el Excel al Volume: `databricks fs cp "10.2 RECLAMOS RESUELTOS.xlsx" dbfs:/Volumes/workspace/osiptel/raw/10.2_reclamos_resueltos.xlsx`
2. Ejecutar los notebooks en orden sobre cómputo serverless: `01_bronze_ingesta` → `02_silver_limpieza` → `03_gold_transacciones` → `04_gold_modelado` → `05_gold_dashboard`.
3. Desplegar el dashboard: `python dashboard/build_dashboard.py > dashboard/dashboard.json` y `databricks lakeview update <ID> --dataset-catalog workspace --dataset-schema osiptel --serialized-dashboard "$(cat dashboard/dashboard.json)"`, luego `databricks lakeview publish`.
4. Cada notebook valida su propia conciliación y falla si no se cumple.


## 7. Entregables: informe y presentación

### Informe final (Word)

**Archivo:** `docs/informe/Informe Final Grupo 4.docx` · **Generador:** `docs/informe/build_informe.py`

- Se parte del informe parcial **corregido con las observaciones del profesor** (`Informe_Parcial_Grupo_4_corregido.docx`) y se agregan los capítulos 2 a 4 antes de las referencias, reutilizando sus estilos APA 7: párrafo APA7, títulos, leyendas con numeración automática, notas y tabla APA7.
- **Capítulo 2:** 2.1 estrategia de datos (Tablas 7 y 8, Figura 11 de arquitectura); 2.2 las seis fases de CRISP-DM (Tablas 9 a 11); 2.3 proceso To-Be (Figura 12, Tabla 12), KPI (Tablas 13 y 14) y dashboards (Figuras 13 a 15, Tabla 15).
- **Capítulos 3 y 4:** seis conclusiones y seis recomendaciones.
- **Referencias nuevas:** Borgelt (2012) y Databricks (2026a, 2026b, 2026c).
- La portada pasa a "Trabajo final" con fecha 11 de diciembre de 2026. Word actualiza el índice y las listas de tablas y figuras al abrir el archivo.
- **Capturas del dashboard:** las Figuras 13 a 15 usan `docs/figures/dash_resumen.png`, `dash_reglas.png` y `dash_priorizacion.png`.
- **Diferencias con el parcial, explicadas en el texto:** se usa AI/BI en lugar de Power BI, y los sentidos compuestos (0,33 %) se descomponen en lugar de excluirse.

**Ajustes tras la corrección del parcial (2026-12-12).** El profesor reorientó el capítulo 1 al valor regulatorio: "fortalecer la supervisión, fiscalización y toma de decisiones regulatorias", "focos recurrentes de conflictividad" y "acciones preventivas". También cambiaron el título, el problema general, PE1 a PE4, OE1 a OE4 y la Tabla 4. El capítulo 2 se alineó con esos cambios:

- **2.2.1:** separa problema de negocio, objetivo de negocio (criterio ≥ 4/5) y objetivo de minería (incluye estabilidad ≥ 70 %).
- **Tabla 12:** la columna As-Is replica las filas de la nueva Tabla 4.
- **Tabla 14:** usa los nuevos enunciados de OE1 a OE4 y sus metas; en OE3, 51 reglas con consecuente Fundado.
- **Tabla 15:** cada vista se mapea a PE3 o PE4; PE1 y PE2 los atiende el pipeline.
- **Conclusión 1:** responde de forma explícita el problema general.
- **Conteo de filas:** el capítulo 1 citaba 811 167 filas y se corrigió a 811 163, la carga Bronze conciliada.
- **Presentación:** se actualizaron el título, el problema y los objetivos.

**Diagramas:** `docs/figures/make_figures.py` genera `fig_arquitectura.png` y `fig_to_be.png` (matplotlib).

### Presentación (PowerPoint)

**Archivo:** `docs/presentacion/Presentacion_Final_Grupo4.pptx` · **Generador:** `docs/presentacion/build_deck.js` (pptxgenjs)

- 23 diapositivas con la paleta y la tipografía del parcial (azul 1F3864, naranja E46C0A, Calibri), organizadas por secciones: introducción, 2.1, 2.2, 2.3 y cierre.
- Cada diapositiva tiene notas del expositor.
- Gráficos nativos con datos reales de las tablas Gold: % de reglas estables por período y tasa de fundados por empresa.
- Las diapositivas 18 a 20 muestran una captura de cada página del dashboard (23 diapositivas en total).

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
| 2026-12-11 | Dashboard revisado visualmente: orden de barras por valor y grafo limitado a 10 ítems |
| 2026-12-11 | Informe final (capítulos 2 a 4) y presentación final |
| 2026-12-12 | Informe y presentación alineados con el parcial corregido por el profesor |
| 2026-12-12 | Capturas del dashboard en el informe (Figuras 13 a 15) y en la presentación (diapositivas 18 a 20) |
| 2026-12-12 | Barras de empresa y materia pasadas a verticales para respetar el orden por valor |
| 2026-12-12 | Captura nueva de "Resumen ejecutivo" (barras ordenadas) en Figura 13 y diapositiva 18 |
| 2026-12-12 | OE4 marcado como cumplido: validación interna de los 4 integrantes en rol de supervisor (lista de verificación de la Tabla 5) |
| 2026-12-12 | Notebook único explicado `notebooks/TF_Grupo4_pipeline_explicado.ipynb` (generado con `build_ipynb.py` desde los 5 notebooks) |
| 2026-12-12 | Notebook único reemplazado por un `.ipynb` explicado por cada notebook (`notebooks/01…05_*.ipynb`, generados con `build_ipynb.py`) |
| 2026-12-12 | Notebooks .ipynb sin `dbutils.notebook.exit` (Databricks descartaba la salida del resumen al exportar) y con celda de preparación de esquema y volumen en 01 |
| 2026-12-12 | Guion de la presentación por integrante con glosario y preguntas probables (`docs/presentacion/guion_presentacion.html`) |
