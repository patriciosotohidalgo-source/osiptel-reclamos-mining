"""Build one explained Jupyter notebook per Databricks source notebook.

Usage: python build_ipynb.py [output_dir]

For each notebooks/0N_*.py it writes 0N_*.ipynb next to it (or in output_dir). Databricks cells are kept as is:
markdown stays markdown, code stays code, %pip stays a %pip cell. Before every code cell an explanatory markdown
cell is inserted, and a short header says which phase it is and what it needs to run.

Differences with the .py sources, needed for an interactive run whose outputs are exported:
- dbutils.notebook.exit(...) is dropped. Databricks discards the outputs of the cell that calls it, so the
  exported .ipynb would lose the printed summary with the OE indicators. The .py sources keep it for Jobs.
- 01 gets a %sql setup cell that creates the schema and the volume, so it runs on a fresh workspace.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
SOURCES = ["01_bronze_ingesta.py", "02_silver_limpieza.py", "03_gold_transacciones.py",
           "04_gold_modelado.py", "05_gold_dashboard.py"]

HEADER = """**Trabajo Final · Grupo 4 — 1FIS0299 Data Mining & Big Data (UPC)**
Fase {n} de 5 del pipeline sobre el dataset 10.2 de OSIPTEL, en Databricks con arquitectura Medallion
(`workspace.osiptel`). Antes de cada celda de código hay una explicación de qué hace y por qué.

**Requisito previo:** {req}
**Cómo ejecutarlo:** importar en Databricks (Workspace → Import), elegir cómputo *Serverless* y usar *Run all*.
Todas las escrituras usan `mode("overwrite")`, así que se puede reejecutar sin duplicar datos."""

REQUIREMENTS = {
    "01_bronze_ingesta.py": "el archivo `10.2_reclamos_resueltos.xlsx` subido al volumen "
                            "`/Volumes/workspace/osiptel/raw/` (la celda de preparación crea el esquema y el volumen).",
    "02_silver_limpieza.py": "haber ejecutado `01_bronze_ingesta` (tabla `bronze_reclamos_resueltos`).",
    "03_gold_transacciones.py": "haber ejecutado `02_silver_limpieza` (tabla `silver_reclamos_resueltos`).",
    "04_gold_modelado.py": "haber ejecutado `03_gold_transacciones` (tabla `gold_transacciones`).",
    "05_gold_dashboard.py": "haber ejecutado `02_silver_limpieza` y `04_gold_modelado` "
                            "(tablas Silver, `gold_reglas`, `gold_reglas_por_anio` y `gold_itemsets_frecuentes`).",
}

PIP_EXPLAIN = {
    "01_bronze_ingesta.py": """**Instalación de librerías.** `python-calamine` es un lector de Excel escrito en Rust, unas 40 veces
más rápido que `openpyxl` con un archivo de 811 mil filas. Va en la primera celda porque `%pip` reinicia Python y
borraría cualquier variable creada antes.""",
    "04_gold_modelado.py": """**Instalación de librerías.** `pyfim` es la implementación de referencia de FP-Growth y Apriori de
Christian Borgelt. Admite transacciones con peso, que es lo que permite minar los 20,6 M de reclamos sin expandirlos.
Va al inicio porque `%pip` reinicia Python.""",
}

SETUP_SQL = """CREATE SCHEMA IF NOT EXISTS workspace.osiptel;
CREATE VOLUME IF NOT EXISTS workspace.osiptel.raw;"""

SETUP_SQL_EXPLAIN = """**Preparación del espacio de trabajo.** Crea el esquema `workspace.osiptel`, donde quedan todas las tablas,
y el volumen `raw`, donde va el Excel de origen. `IF NOT EXISTS` hace que no falle si ya existen. Después de
ejecutar esta celda, hay que subir `10.2_reclamos_resueltos.xlsx` al volumen (Catalog → workspace → osiptel → raw →
Upload to this volume) antes de seguir."""

# One explanation per code cell, in source order (the %pip cells are not counted).
EXPLAIN = {
    "01_bronze_ingesta.py": [
        """**Configuración.** Define las rutas de origen (el Excel en un *volumen* de Unity Catalog) y de destino (las dos
tablas Bronze). `COLUMN_MAP` traduce la cabecera original de Punku a `snake_case`, porque Delta no admite espacios
ni tildes en los nombres de columna. Es el único cambio que se permite en Bronze.""",
        """**Lectura del Excel.** Lee la hoja `Dataset` saltando las 3 filas de título (`header=3`) y la columna A vacía
(`usecols="B:I"`). Antes de seguir, comprueba que estén todas las columnas esperadas: si OSIPTEL cambia el formato
del archivo, el notebook falla de inmediato en lugar de cargar datos incorrectos. El conteo de reclamos se guarda
como decimal, tal como viene publicado: el archivo trae 4 conteos vacíos y 11 valores con error de coma flotante, que
se corrigen recién en Silver para no alterar el dato crudo.""",
        """**Escritura de la tabla Bronze.** Convierte el DataFrame de pandas a Spark, agrega dos columnas de auditoría
(`_source_file`, `_ingested_at`) para saber de dónde y cuándo llegó cada fila, y guarda la tabla Delta. Con
`overwrite` la carga es idempotente: reejecutarla reemplaza la tabla en vez de duplicarla.""",
        """**Diccionario de datos.** Guarda también la hoja `Diccionario`, que describe cada campo y sus valores
permitidos. Sirve de referencia para la homologación de la fase 2. `ffill()` repite el nombre del campo en las
filas donde el Excel lo deja en blanco.""",
        """**Conciliación.** Verifica que la tabla Delta tenga exactamente las mismas filas y el mismo total de reclamos
que el archivo de origen. Si no cuadra, el notebook se detiene (`AssertionError`). El resumen también deja medidos
los problemas de calidad que tratará Silver (conteos vacíos, decimales, meses que no empiezan el día 1) y el número
de valores distintos de cada atributo.""",
    ],
    "02_silver_limpieza.py": [
        """**Configuración.** Define las tablas de entrada y de salida y las reglas de limpieza:
- el valor centinela `'-'` se reemplaza por la categoría explícita `No reportado`;
- `|` separa los valores compuestos (por ejemplo, `Infundado|Improcedente`);
- `KEY_ATTRIBUTES` son los atributos que se usan para medir el indicador de OE1. El medio de presentación queda
  fuera porque no se recogía antes de 2023: es una ausencia estructural, no un error;
- `TYPO_FIXES` corrige los errores tipográficos que se encontraron al explorar los datos.""",
        """**Funciones de homologación.** `norm_key` construye una clave sin mayúsculas, tildes ni espacios de más, de
modo que `ENTEL PERÚ S.A.` y `Entel Peru S.A.` den la misma clave. `build_mapping` agrupa las variantes que comparten
clave y elige como etiqueta canónica la variante con más reclamos. El resultado es una tabla de equivalencias
*valor original → valor homologado* que se puede auditar.""",
        """**Registros rechazados y correcciones básicas.** Las filas sin conteo (o con conteo no positivo) no pueden
aportar reclamos: se guardan en `silver_rechazados` con su motivo, en lugar de borrarse sin dejar rastro. Al resto
se le aplican tres correcciones: el conteo se redondea a entero, la fecha se lleva al primer día del mes (desde
2025-12 el archivo usa el último) y `'-'` pasa a `No reportado`.""",
        """**Catálogo de homologación.** Construye las equivalencias de cada atributo. Los atributos simples tienen un
valor por fila. En materia y sentido, que pueden ser compuestos, primero se separa cada ítem y se homologa por
separado. El catálogo se persiste en `silver_catalogo_homologacion` como evidencia de cada cambio aplicado.""",
        """**Aplicación de la homologación.** Reemplaza cada valor original por su etiqueta canónica: en los atributos
simples con un *join* y en los compuestos con un mapa aplicado ítem por ítem. Como dos filas que solo diferían en la
escritura ahora son idénticas, se vuelven a agregar sumando sus reclamos. Se agregan columnas de apoyo (`anio`,
`medio_reportado`, listas de ítems, `es_compuesto`) que usan las fases siguientes.""",
        """**Validación e indicador OE1.** Calcula los dos indicadores del objetivo:
- **% de registros válidos:** filas sin centinelas ni vacíos en los atributos clave. Meta: ≥ 95 %.
- **Variantes duplicadas:** dos etiquetas distintas con la misma clave después de homologar. Meta: 0.

Además, compara la cantidad de valores distintos antes y después de homologar, y verifica que el total de reclamos
siga cuadrando con Bronze. Si algo falla, el notebook se detiene.""",
    ],
    "03_gold_transacciones.py": [
        """**Configuración.** Las reglas de asociación trabajan con *transacciones*, es decir, conjuntos de ítems. Aquí se
define qué atributos aportan un único ítem (empresa, departamento, servicio). El medio de presentación, la materia y
el sentido se tratan aparte en la celda siguiente.""",
        """**Construcción de las transacciones.** Cada fila de Silver se convierte en un conjunto de ítems
`atributo=valor`, por ejemplo `{empresa=INTEGRATEL, departamento=CUSCO, servicio=Telefonía fija,
materia=Facturación y cobro, sentido=Infundado}`. El medio solo se agrega cuando fue reportado; materia y sentido
pueden aportar varios ítems. Luego, las transacciones idénticas del mismo año se agrupan y su **peso** es la suma de
reclamos. Esta es la clave de la solución: una fila que resume 5 000 reclamos cuenta 5 000 veces, sin necesidad de
expandir los 20,6 millones de reclamos uno por uno.""",
        """**Catálogo de ítems.** Calcula, para cada ítem, cuántos reclamos lo contienen y su soporte sobre el total.
Sirve para conocer el vocabulario del modelo (225 ítems) y su frecuencia.""",
        """**Validación e indicador OE2.** El **% de reclamos conciliados** compara el total de reclamos de la base
transaccional con el de Silver. Meta: 100 %. También revisa que cada transacción esté bien formada: un solo ítem de
empresa, departamento y servicio, como máximo un medio y al menos una materia y un sentido. Si algo no se cumple, el
notebook se detiene.""",
    ],
    "04_gold_modelado.py": [
        """**Parámetros del modelo.** Son los umbrales definidos en el informe parcial para OE3:
- soporte mínimo de 0,5 % de los reclamos del período;
- confianza mínima de 60 %;
- lift mayor que 1,2;
- consecuente: siempre un ítem `sentido=…`, porque interesa predecir el sentido de la resolución.

Se minan dos períodos. 2016-2026 es todo el histórico, sin el medio de presentación. 2023-2026 es el único tramo
donde se reporta el medio, así que lo incluye. Mezclar el medio en el histórico completo sesgaría las reglas hacia
2023 en adelante.""",
        """**Carga y matriz binaria.** Trae la base transaccional (unas 148 mil filas, cabe en memoria) y arma una
matriz *transacción × ítem* de verdadero/falso. `weighted_count` usa esa matriz para contar de forma exacta cuántos
reclamos contienen un conjunto de ítems en cualquier año. Se usa para validar el algoritmo y para medir la
estabilidad temporal.""",
        """**Funciones de minado.**
- `weighted_db` entrega a pyfim cada transacción con su peso y, si corresponde, quita los ítems de medio.
- `mine` ejecuta FP-Growth o Apriori y devuelve los itemsets frecuentes con su soporte ponderado.
- `build_rules` genera las reglas *antecedente → sentido*, calcula soporte, confianza y lift, y aplica los umbrales.
  También descarta las reglas **redundantes**: una regla más específica solo se conserva si mejora la confianza de
  todas sus versiones más generales.""",
        """**Minado, benchmark y validación.** Para cada período ejecuta FP-Growth y Apriori, mide el tiempo de cada uno
y exige que ambos obtengan **exactamente el mismo conjunto** de itemsets (indicador de OE3). Además, recalcula el
soporte de cada itemset con la matriz binaria para comprobar que el peso se aplicó bien. Cualquier diferencia
detiene el notebook.""",
        """**Estabilidad temporal.** Una regla útil para supervisar debe repetirse en el tiempo, no ser algo de un solo
año. Cada regla se vuelve a evaluar año por año y se marca como **estable** si mantiene lift > 1,2 en al menos 2
de los años 2023, 2024 y 2025 (los últimos tres años completos).""",
        """**Persistencia.** Guarda cuatro tablas Gold: itemsets frecuentes, reglas, métricas de cada regla por año y el
benchmark FP-Growth vs. Apriori. El dashboard lee estas tablas.""",
        """**Indicador OE3.** Resume, por período, el número de reglas, cuántas son estables, su distribución por
consecuente y las 5 reglas de mayor lift. Resultado: en 2016-2026, 40 reglas y 24 estables (60 %); en 2023-2026,
131 reglas (51 Fundado y 80 Infundado) y 120 estables (91,6 %). Por eso el modelo recomendado es el de 2023-2026.""",
    ],
    "05_gold_dashboard.py": [
        """**Configuración.** Las tablas del dashboard necesitan etiquetas legibles y pocas categorías.
`short_company` quita los sufijos legales (S.A.A., S.A.C., …) para que los nombres entren en los gráficos. Se
conservan las 8 empresas con más reclamos y el resto se agrupa como `OTRAS OPERADORAS`. La tasa de fundados cuenta
*Fundado* y *Parcialmente fundado*, porque en ambos casos se le dio la razón al usuario.""",
        """**Hechos agregados (`gold_dash_reclamos`).** Una fila por mes, empresa, departamento, servicio, medio, materia
y sentido, con los reclamos totales y los fundados. Alimenta los KPI, la tendencia mensual, la tasa de fundados por
empresa y el mapa de calor empresa × departamento. La tasa se calcula en el dashboard como cociente de sumas, por
eso sigue siendo correcta al aplicar filtros.""",
        """**Reglas legibles (`gold_dash_reglas`, `gold_dash_reglas_anio`).** Convierte `empresa=X` en `Empresa: X`,
etiqueta cada regla como *Estable* o *No estable* y marca si incluye Lima y Callao (muchas reglas tienen una
variante con y otra sin esa región). La segunda tabla alimenta el mapa de calor de estabilidad (lift por año).""",
        """**Flujo ítem → sentido (`gold_dash_flujo`).** Para el gráfico de asociaciones (Sankey): cuenta cuántos
reclamos comparten cada ítem del antecedente con cada sentido de la resolución. Solo incluye ítems que aparecen en
alguna regla, para que el gráfico muestre lo que el modelo encontró y no todas las combinaciones posibles.""",
    ],
}


def split_cells(text):
    body = text.split("\n", 1)[1]  # drop "# Databricks notebook source"
    for raw in body.split("\n# COMMAND ----------\n"):
        raw = raw.strip("\n")
        if not raw:
            continue
        lines = raw.split("\n")
        if all(l.startswith("# MAGIC") for l in lines):
            content = [re.sub(r"^# MAGIC ?", "", l) for l in lines]
            if content[0].startswith("%md"):
                yield "markdown", "\n".join(content[1:]).strip("\n")
            elif content[0].startswith("%pip"):
                yield "pip", content[0]
            else:
                raise ValueError(f"Unsupported magic cell: {content[0]}")
        else:
            yield "code", raw


def cell(kind, src):
    lines = src.split("\n")
    source = [l + "\n" for l in lines[:-1]] + [lines[-1]]
    c = {"cell_type": kind, "metadata": {}, "source": source}
    if kind == "code":
        c.update(execution_count=None, outputs=[])
    return c


def build(name, out_dir):
    explanations = iter(EXPLAIN[name])
    cells, header_done = [], False
    for kind, src in split_cells((HERE / name).read_text(encoding="utf-8")):
        if kind == "markdown":
            cells.append(cell("markdown", src))
            if not header_done:  # phase header right after the notebook title cell
                n = int(name[:2])
                cells.append(cell("markdown", HEADER.format(n=n, req=REQUIREMENTS[name])))
                header_done = True
        elif kind == "pip":
            cells.append(cell("markdown", PIP_EXPLAIN[name]))
            cells.append(cell("code", src))
            if name == "01_bronze_ingesta.py":
                cells.append(cell("markdown", SETUP_SQL_EXPLAIN))
                cells.append(cell("code", "%sql\n" + SETUP_SQL))
        else:
            text = next(explanations)
            src = re.sub(r"\n?dbutils\.notebook\.exit\(.*\)\s*$", "", src)
            if "dbutils.notebook.exit" in src:
                raise ValueError(f"{name}: dbutils.notebook.exit left in a code cell")
            cells.append(cell("markdown", text))
            cells.append(cell("code", src))
    left = list(explanations)
    if left:
        raise ValueError(f"{name}: {len(left)} explanations without a code cell")
    nb = {"cells": cells,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}},
          "nbformat": 4, "nbformat_minor": 5}
    for k, c in enumerate(cells):
        c["id"] = f"cell-{k:03d}"
    out = out_dir / name.replace(".py", ".ipynb")
    out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ok {out.name}: {len(cells)} cells ({sum(c['cell_type'] == 'code' for c in cells)} code)")


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    for name in SOURCES:
        build(name, out_dir)


if __name__ == "__main__":
    main()
