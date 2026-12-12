"""Build the final report by appending chapters 2-4 to the partial report.

Reuses the partial report's styles (ParrafoAPA7, Ttulo1-3, Descripcin captions with SEQ fields,
NotaEstiloAPA7, TablaEstiloAPA7) so the result keeps the same APA 7 formatting.

Usage: python build_informe.py <partial.docx> <figures_dir> <output.docx>
"""

import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

PARTIAL, FIGURES, OUTPUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])

TEXT_WIDTH_EMU = 5400040
FIG_SEQ = iter(range(11, 100))
TAB_SEQ = iter(range(7, 100))
images = []  # (rId, filename, source path)
_drawing_id = iter(range(9100, 9999))


# ---------------------------------------------------------------- inline markup

def runs(text, base_rpr=""):
    """Convert **bold** and *italic* markup into Word runs."""
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
        if not part:
            continue
        rpr = base_rpr
        if part.startswith("**"):
            part, rpr = part[2:-2], rpr + "<w:b/><w:bCs/>"
        elif part.startswith("*"):
            part, rpr = part[1:-1], rpr + "<w:i/><w:iCs/>"
        rpr_xml = f"<w:rPr>{rpr}</w:rPr>" if rpr else ""
        out.append(f'<w:r>{rpr_xml}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def para(text, style="ParrafoAPA7", ppr_extra=""):
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{ppr_extra}</w:pPr>{runs(text)}</w:p>'


def heading(level, text, page_break=False):
    pb = "<w:pageBreakBefore/>" if page_break else ""
    return f'<w:p><w:pPr><w:pStyle w:val="Ttulo{level}"/>{pb}</w:pPr>{runs(text)}</w:p>'


def subheading(text):
    """Bold run-in heading, as used in the partial report (not part of the TOC)."""
    return f'<w:p><w:pPr><w:keepNext/></w:pPr>{runs(text, "<w:b/><w:bCs/>")}</w:p>'


def bullet(text):
    return (f'<w:p><w:pPr><w:pStyle w:val="Prrafodelista"/><w:numPr><w:ilvl w:val="0"/>'
            f'<w:numId w:val="21"/></w:numPr><w:spacing w:after="120"/><w:jc w:val="both"/></w:pPr>'
            f'{runs(text)}</w:p>')


def caption(kind, title):
    n = next(FIG_SEQ if kind == "Figura" else TAB_SEQ)
    b = "<w:rPr><w:b/><w:bCs/><w:i w:val=\"0\"/><w:iCs w:val=\"0\"/></w:rPr>"
    return (f'<w:p><w:pPr><w:pStyle w:val="Descripcin"/><w:keepNext/></w:pPr>'
            f'<w:r>{b}<w:t xml:space="preserve">{kind} </w:t></w:r>'
            f'<w:r>{b}<w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r>{b}<w:instrText xml:space="preserve"> SEQ {kind} \\* ARABIC </w:instrText></w:r>'
            f'<w:r>{b}<w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r>{b}<w:t>{n}</w:t></w:r>'
            f'<w:r>{b}<w:fldChar w:fldCharType="end"/></w:r>'
            f'<w:r><w:br/><w:t>{escape(title)}</w:t></w:r></w:p>')


def note(text):
    return (f'<w:p><w:pPr><w:pStyle w:val="NotaEstiloAPA7"/></w:pPr>'
            f'<w:r><w:rPr><w:bCs w:val="0"/><w:i/><w:iCs/></w:rPr><w:t>Nota.</w:t></w:r>'
            f'{runs(" " + text)}</w:p>')


def table(headers, rows, widths):
    assert len(headers) == len(widths) and all(len(r) == len(widths) for r in rows)
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)

    def cell(text, w, bold):
        rpr = "<w:b/><w:bCs/>" if bold else ""
        rpr += '<w:sz w:val="20"/><w:szCs w:val="20"/>'
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/></w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:line="240" w:lineRule="auto"/><w:rPr>{rpr}</w:rPr></w:pPr>'
                f'{runs(text, rpr)}</w:p></w:tc>')

    head = ('<w:tr><w:trPr><w:tblHeader/></w:trPr>'
            + "".join(cell(h, w, True) for h, w in zip(headers, widths)) + "</w:tr>")
    body = "".join("<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                   + "".join(cell(c, w, False) for c, w in zip(r, widths)) + "</w:tr>" for r in rows)
    return (f'<w:tbl><w:tblPr><w:tblStyle w:val="TablaEstiloAPA7"/><w:tblW w:w="{sum(widths)}" w:type="dxa"/>'
            f'<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" '
            f'w:noHBand="0" w:noVBand="1"/></w:tblPr><w:tblGrid>{grid}</w:tblGrid>{head}{body}</w:tbl>')


def image(path):
    from struct import unpack

    with open(path, "rb") as fh:
        fh.seek(16)
        w_px, h_px = unpack(">II", fh.read(8))
    rid = f"rId{900 + len(images)}"
    name = f"tf_{path.name}"
    images.append((rid, name, path))
    cx, cy = TEXT_WIDTH_EMU, int(TEXT_WIDTH_EMU * h_px / w_px)
    did = next(_drawing_id)
    return (f'<w:p><w:pPr><w:pStyle w:val="ParrafoAPA7"/><w:keepNext/><w:ind w:firstLine="0"/>'
            f'<w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:noProof/></w:rPr><w:drawing>'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{did}" name="Imagen {did}"/>'
            f'<wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{did}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            f'</wp:inline></w:drawing></w:r></w:p>')


def placeholder(text):
    """Highlighted box where the team pastes a dashboard screenshot."""
    return (f'<w:p><w:pPr><w:pStyle w:val="ParrafoAPA7"/><w:keepNext/>'
            f'<w:pBdr><w:top w:val="single" w:sz="6" w:space="12" w:color="999999"/>'
            f'<w:left w:val="single" w:sz="6" w:space="4" w:color="999999"/>'
            f'<w:bottom w:val="single" w:sz="6" w:space="12" w:color="999999"/>'
            f'<w:right w:val="single" w:sz="6" w:space="4" w:color="999999"/></w:pBdr>'
            f'<w:spacing w:before="600" w:after="600"/><w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr>'
            f'<w:r><w:rPr><w:highlight w:val="yellow"/></w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>')


# ---------------------------------------------------------------- content

def chapter_2():
    c = []
    c.append(heading(1, "2. Planteamiento del proyecto de la solución tecnológica", page_break=True))
    c.append(para("En este capítulo se describe la solución implementada para fortalecer la supervisión, la fiscalización y la "
                  "toma de decisiones regulatorias de OSIPTEL, en respuesta a la problemática del capítulo 1: "
                  "la estrategia de datos (2.1), la aplicación de la metodología CRISP-DM al dataset 10.2 (2.2) y la "
                  "propuesta de valor visual (2.3). La solución se implementó en Databricks Free Edition y su código "
                  "se encuentra versionado en un repositorio de GitHub."))

    # 2.1 ------------------------------------------------------------------
    c.append(heading(2, "2.1. Estrategia de datos"))
    c.append(heading(3, "2.1.1. Desarrollo de la estrategia de Big Data"))
    c.append(para("La arquitectura planteada en el capítulo 1 (Figura 9) se implementó en Databricks Free Edition, "
                  "plataforma que integra procesamiento distribuido con Apache Spark, almacenamiento en Delta Lake y "
                  "gobierno de datos mediante Unity Catalog, sin costo de licenciamiento. La Tabla 7 resume las "
                  "decisiones tecnológicas adoptadas."))
    c.append(caption("Tabla", "Decisiones tecnológicas de la solución"))
    c.append(table(
        ["Componente", "Elección", "Justificación"],
        [["Procesamiento", "Databricks Free Edition con cómputo serverless y PySpark",
          "Procesamiento distribuido sin administrar infraestructura; costo de US$ 0"],
         ["Ingesta", "Databricks CLI y lector calamine",
          "El archivo Excel se carga a un Volume; calamine lo lee en unos 15 s, frente a más de 10 min con openpyxl"],
         ["Almacenamiento", "Delta Lake con arquitectura Medallion",
          "Formato columnar con transacciones ACID, versionado y trazabilidad por capas"],
         ["Gobierno de datos", "Unity Catalog (esquema workspace.osiptel)",
          "Catálogo, permisos y linaje centralizados"],
         ["Minería de datos", "FP-Growth ponderado (pyfim) y Apriori como referencia",
          "Admite el peso de cada transacción; Apriori valida la exactitud y permite comparar tiempos"],
         ["Visualización", "AI/BI Dashboards de Databricks",
          "Conexión directa con las tablas Gold; reemplaza a Power BI, previsto en el capítulo 1, para no salir de la plataforma"],
         ["Versionado", "GitHub y Git folders de Databricks",
          "Notebooks en formato fuente, reproducibles por cualquier integrante"]],
        [1800, 3000, 3694]))
    c.append(note("Elaboración propia."))
    c.append(para("La ingesta es por lotes, en coherencia con la velocidad moderada identificada en el capítulo 1: "
                  "cada actualización mensual del dataset en Punku se carga al Volume y se reprocesa con los mismos "
                  "notebooks, sin depuración manual. La Figura 11 presenta la arquitectura implementada."))
    c.append(caption("Figura", "Arquitectura implementada en Databricks"))
    c.append(image(FIGURES / "fig_arquitectura.png"))
    c.append(note("Elaboración propia."))
    c.append(para("Como se observa en la Figura 11, Spark se emplea en las capas de preparación, donde se procesa "
                  "el volumen completo. Antes del minado, las transacciones idénticas se agregan con su peso, lo que "
                  "reduce los 20,66 millones de reclamos a entre 29 000 y 43 000 transacciones distintas por período "
                  "sin perder información. Esta agregación es la decisión que hace viable el modelado."))

    c.append(heading(3, "2.1.2. Propuesta de almacenamiento de datos"))
    c.append(para("Los datos se organizan en una arquitectura Medallion (Databricks, 2026c) sobre Delta Lake "
                  "(Databricks, 2026b), en la que cada capa tiene una responsabilidad definida y conserva la "
                  "trazabilidad respecto de la anterior. La Tabla 8 describe las capas y sus tablas."))
    c.append(caption("Tabla", "Capas de almacenamiento y tablas de la solución"))
    c.append(table(
        ["Capa", "Tablas", "Contenido", "Registros"],
        [["Raw (Volume)", "10.2_reclamos_resueltos.xlsx", "Archivo original publicado por OSIPTEL", "1 archivo"],
         ["Bronze", "bronze_reclamos_resueltos, bronze_diccionario_10_2",
          "Datos sin transformar, con columnas de auditoría", "811 163 filas"],
         ["Silver", "silver_reclamos_resueltos, silver_rechazados, silver_catalogo_homologacion",
          "Datos limpios y homologados, registros rechazados y catálogo de equivalencias", "667 877 filas"],
         ["Gold (modelo)", "gold_transacciones, gold_items, gold_itemsets_frecuentes, gold_reglas, "
          "gold_reglas_por_anio, gold_benchmark",
          "Base transaccional ponderada, itemsets, reglas y métricas", "148 707 transacciones; 171 reglas"],
         ["Gold (consumo)", "gold_dash_reclamos, gold_dash_reglas, gold_dash_reglas_anio, gold_dash_flujo",
          "Tablas con etiquetas legibles para el dashboard", "654 695 filas (tabla principal)"]],
        [1500, 2900, 2600, 1494]))
    c.append(note("Todas las tablas residen en el esquema workspace.osiptel de Unity Catalog."))
    c.append(para("Cada notebook concilia el total de reclamos con la capa anterior y se detiene si encuentra "
                  "diferencias. De este modo, los 20 660 031 reclamos del archivo original se conservan en todas las capas."))

    # 2.2 ------------------------------------------------------------------
    c.append(heading(2, "2.2. Estrategia de Data Mining"))
    c.append(para("La solución siguió las seis fases de CRISP-DM (Chapman et al., 2000). Cada fase se implementó en "
                  "uno o más notebooks, como se detalla a continuación."))

    c.append(heading(3, "2.2.1. Comprensión del negocio"))
    c.append(para("Esta fase se desarrolló en el capítulo 1. El problema de negocio es la limitada capacidad de "
                  "OSIPTEL para fortalecer la supervisión, la fiscalización y la toma de decisiones regulatorias, por "
                  "la dependencia de reportes descriptivos agregados. El objetivo de negocio es detectar oportunamente "
                  "los focos recurrentes de conflictividad y priorizar las acciones de fiscalización, con evidencia que "
                  "las áreas usuarias califiquen con al menos 4/5 en utilidad. El objetivo de minería, medio técnico "
                  "para alcanzarlo, es descubrir reglas de asociación de clase, con el sentido de la resolución como "
                  "consecuente, que cumplan soporte ≥ 0,5 %, confianza ≥ 60 %, lift > 1,2 y estabilidad temporal "
                  "≥ 70 %. Las variables del antecedente son empresa operadora, departamento, servicio involucrado, "
                  "medio de presentación y materia reclamable; el conteo de reclamos resueltos actúa como peso."))

    c.append(heading(3, "2.2.2. Comprensión de los datos"))
    c.append(para("El dataset 10.2 contiene 811 163 filas agregadas que suman 20 660 031 reclamos resueltos entre "
                  "enero de 2016 y junio de 2026. Cada fila combina los seis atributos con la cantidad de reclamos. "
                  "La exploración en la capa Bronze confirmó los problemas de calidad anticipados en la Tabla 3 y "
                  "cuantificó su alcance (Tabla 9)."))
    c.append(caption("Tabla", "Problemas de calidad identificados en el dataset 10.2 y tratamiento aplicado"))
    c.append(table(
        ["Problema", "Alcance", "Tratamiento"],
        [["Conteo de reclamos vacío", "4 filas", "Exclusión y registro en silver_rechazados"],
         ["Conteos con decimales espurios (p. ej., 44,0000001)", "11 filas", "Redondeo al entero más cercano"],
         ["Mes registrado en el último día del mes", "49 242 filas", "Normalización al primer día del mes"],
         ["Variantes de escritura (mayúsculas, tildes, espacios)", "178 empresas, 20 servicios, 10 medios",
          "Clave normalizada y etiqueta canónica"],
         ["Erratas (“peronal”, “Fallta de servicio”)", "2 valores", "Diccionario de corrección"],
         ["Centinela “-” en medio de presentación", "100 % de los registros de 2016 a 2022",
          "Categoría “No reportado”"],
         ["Valores compuestos con “|”", "2,09 % de los reclamos", "Separación en listas de ítems"]],
        [3300, 2400, 2794]))
    c.append(note("Elaboración propia a partir de OSIPTEL (2026b)."))
    c.append(para("Dos hallazgos condicionaron el modelado. Primero, el medio de presentación no se registró antes "
                  "de 2023, por lo que solo puede usarse en reglas desde ese año. Segundo, la distribución está muy "
                  "concentrada: las diez primeras empresas acumulan el 98,2 % de los reclamos, y Lima y Callao, el 63 %."))

    c.append(heading(3, "2.2.3. Preparación de los datos"))
    c.append(para("La preparación se realizó con PySpark en dos etapas. En la capa Silver se aplicaron los "
                  "tratamientos de la Tabla 9 y las filas que quedaron idénticas tras la homologación se reagregaron "
                  "sumando sus conteos. El catálogo de empresas pasó de 178 a 163 valores, el de servicios de 20 a 13 "
                  "y el de medios de 10 a 7, sin variantes duplicadas. El indicador de OE1 alcanzó un 100 % de "
                  "registros válidos (meta ≥ 95 %)."))
    c.append(para("En la capa Gold cada fila se transformó en una transacción formada por ítems del tipo "
                  "atributo=valor (por ejemplo, empresa=INTEGRATEL o materia=Facturación y cobro), con un peso igual "
                  "al número de reclamos que representa. Cada transacción incluye un ítem de empresa, departamento y "
                  "servicio; el medio, solo cuando fue reportado; y uno o más ítems de materia y de sentido cuando el "
                  "valor original es compuesto. A diferencia de lo previsto en el capítulo 1, los sentidos compuestos "
                  "(0,33 %) no se excluyeron, sino que se descompusieron, para conservar la totalidad de los reclamos. "
                  "Se obtuvieron 148 707 transacciones con 225 ítems distintos y 5,7 ítems en promedio. Su total "
                  "ponderado coincide con los 20 660 031 reclamos, por lo que OE2 alcanzó el 100 % de conciliación."))

    c.append(heading(3, "2.2.4. Modelado"))
    c.append(para("Como cada transacción representa a muchos reclamos, el soporte debe medirse en reclamos y no en "
                  "filas. En lugar de expandir los datos a 20,6 millones de transacciones individuales, se aplicó "
                  "FP-Growth ponderado mediante la biblioteca pyfim (Borgelt, 2012), que inserta cada transacción "
                  "distinta en el árbol FP con su peso. El resultado es matemáticamente idéntico al de minar los "
                  "reclamos uno por uno, sobre un volumen cientos de veces menor."))
    c.append(para("Se generaron reglas de asociación de clase con un único ítem de sentido en el consecuente y los "
                  "umbrales de OE3: soporte ≥ 0,5 %, confianza ≥ 60 % y lift > 1,2. Para evitar redundancias, una "
                  "regla se conserva solo si su confianza supera la de toda regla más general con el mismo "
                  "consecuente. El modelo se ejecutó en dos períodos: 2016-2026, sin el medio de presentación, y "
                  "2023-2026, que sí lo incluye. Apriori (Agrawal y Srikant, 1994) se ejecutó con los mismos "
                  "parámetros como referencia."))

    c.append(heading(3, "2.2.5. Evaluación"))
    c.append(para("Las reglas se evaluaron con los criterios definidos en el capítulo 1: estabilidad temporal (lift "
                  "> 1,2 en al menos dos de los años 2023, 2024 y 2025), consistencia algorítmica y relevancia "
                  "práctica. La Tabla 10 resume los resultados."))
    c.append(caption("Tabla", "Resultados del modelado por período"))
    c.append(table(
        ["Indicador", "2016-2026", "2023-2026", "Meta OE3"],
        [["Reclamos", "20 660 031", "4 749 651", "—"],
         ["Transacciones distintas", "29 204", "42 781", "—"],
         ["Itemsets frecuentes", "799", "1 691", "—"],
         ["Reglas no redundantes", "40 (13 Fundado, 27 Infundado)", "131 (51 Fundado, 80 Infundado)", "≥ 10"],
         ["Reglas estables", "24 (60,0 %)", "**120 (91,6 %)**", "≥ 70 %"],
         ["Coincidencia entre FP-Growth y Apriori", "100 %", "100 %", "Mismo conjunto"]],
        [2700, 2050, 2050, 1694]))
    c.append(note("Elaboración propia. El período 2023-2026 incluye el medio de presentación."))
    c.append(para("El período 2023-2026 cumple las tres metas de OE3. El histórico completo no alcanza la meta de "
                  "estabilidad porque parte de los patrones de 2016–2022 dejó de cumplirse desde 2023, año en que "
                  "además cambió la estructura del reporte y el volumen de reclamos se redujo a la mitad. Este "
                  "resultado es un hallazgo en sí mismo: el perfil de los reclamos fundados cambió, por lo que el "
                  "modelo recomendado para la supervisión actual es el de 2023-2026. En rendimiento, ambos algoritmos "
                  "terminaron en milisegundos sobre las transacciones agregadas (FP-Growth fue entre 1,4 y 1,6 veces "
                  "más rápido); la mayor ganancia provino de la agregación ponderada. La Tabla 11 muestra las reglas "
                  "con mayor lift."))
    c.append(caption("Tabla", "Reglas con mayor lift y consecuente Fundado, período 2023-2026"))
    c.append(table(
        ["Antecedente", "Soporte", "Confianza", "Lift"],
        [["Departamento = Cajamarca + Materia = Calidad e idoneidad + Servicio = Televisión de paga",
          "0,52 %", "99,2 %", "3,14"],
         ["Empresa = INTEGRATEL + Materia = Calidad e idoneidad + Medio = Página web + Servicio = Telefonía fija",
          "0,96 %", "97,3 %", "3,08"],
         ["Empresa = INTEGRATEL + Materia = Calidad e idoneidad + Medio = Página web + Servicio = Televisión de paga",
          "0,53 %", "96,8 %", "3,07"]],
        [5294, 1000, 1200, 1000]))
    c.append(note("Elaboración propia. “Calidad e idoneidad” abrevia “Calidad e idoneidad en la prestación del servicio”."))
    c.append(para("Las reglas más fuertes comparten la materia calidad e idoneidad en la prestación del servicio, "
                  "especialmente en INTEGRATEL cuando el reclamo se presenta por página web. Por ejemplo, la segunda "
                  "regla indica que el 97,3 % de los reclamos con esas características se resolvió a favor del "
                  "usuario, una probabilidad 3,08 veces mayor que el promedio, y abarca cerca de 45 000 reclamos. "
                  "Estas combinaciones son los focos recurrentes de conflictividad que persigue OE3: en el período 2023-2026, "
                  "51 reglas tienen como consecuente Fundado y cada una es una hipótesis de fiscalización respaldada por "
                  "datos. Como limitación, varias reglas son variantes cercanas con y sin Lima y Callao, por el peso de "
                  "esa región."))

    c.append(heading(3, "2.2.6. Implementación"))
    c.append(para("La solución se implementó como un pipeline de cinco notebooks que se ejecutan en orden sobre "
                  "cómputo serverless: 01_bronze_ingesta, 02_silver_limpieza, 03_gold_transacciones, 04_gold_modelado "
                  "y 05_gold_dashboard. El código y la definición del dashboard están versionados en GitHub, y cada "
                  "notebook valida su propia conciliación. Ante una nueva publicación del dataset en Punku basta con "
                  "cargar el archivo al Volume y volver a ejecutar el pipeline; el dashboard se actualiza porque lee "
                  "directamente las tablas Gold."))

    # 2.3 ------------------------------------------------------------------
    c.append(heading(2, "2.3. Propuesta de valor visual"))
    c.append(heading(3, "2.3.1. Proceso To-Be"))
    c.append(para("La Figura 12 presenta el proceso To-Be. A diferencia del proceso As-Is (Figura 8), la preparación "
                  "de los datos ya no depende de la depuración manual del analista: un pipeline automatizado ingiere, "
                  "limpia, modela y publica los resultados en cada actualización. El supervisor parte de patrones "
                  "multivariables validados en lugar de reportes descriptivos agregados, lo que le permite detectar a "
                  "tiempo los focos recurrentes de conflictividad y priorizar acciones preventivas."))
    c.append(caption("Figura", "Flujograma To-Be del proceso de análisis de reclamos resueltos para soporte a la supervisión regulatoria"))
    c.append(image(FIGURES / "fig_to_be.png"))
    c.append(note("Elaboración propia. DFI: Dirección de Fiscalización e Instrucción; DAPU: Dirección de Atención y "
                  "Protección del Usuario; TRASU: Tribunal Administrativo de Solución de Reclamos de Usuarios."))
    c.append(para("El proceso To-Be se desarrolla en cinco pasos:"))
    for t in ["El supervisor revisa los KPI y la tendencia en la página de resumen del dashboard.",
              "En el mapa de calor identifica los cruces de empresa y departamento con mayor tasa de fundados.",
              "En la tabla de reglas confirma qué combinación de servicio, canal y materia explica esa concentración "
              "y verifica que la regla sea estable. Si no lo es, el caso se monitorea en el siguiente ciclo.",
              "Prioriza la acción de supervisión con evidencia cuantitativa (soporte, confianza y lift).",
              "Con cada actualización del dataset en Punku se vuelve a ejecutar el pipeline y el dashboard se "
              "actualiza, sin depuración manual."]:
        c.append(bullet(t))
    c.append(para("La Tabla 12 compara la línea base del proceso As-Is (Tabla 4) con el proceso To-Be."))
    c.append(caption("Tabla", "Comparación entre el proceso As-Is y el proceso To-Be"))
    c.append(table(
        ["Aspecto", "As-Is", "To-Be"],
        [["Preparación de datos", "Manual, con hojas de cálculo", "Flujo automatizado y reproducible (Bronze, Silver y Gold)"],
         ["Calidad de datos", "Presencia de valores centinela, variantes de escritura y categorías compuestas",
          "100 % de registros válidos y 0 variantes duplicadas"],
         ["Tipo de análisis predominante", "Estadística descriptiva y análisis de frecuencias",
          "Reglas de asociación con soporte, confianza y lift"],
         ["Detección de focos de conflictividad", "Reactiva y dependiente de revisiones manuales",
          "Sistemática: 131 reglas, 120 estables y 51 con consecuente Fundado (2023-2026)"],
         ["Aprovechamiento del conocimiento histórico", "Limitado; sin identificación sistemática",
          "Patrones validados por su estabilidad entre 2023 y 2025"],
         ["Soporte a la supervisión y fiscalización", "Basado principalmente en indicadores descriptivos",
          "Tablero con KPI, reglas y mapas de priorización"],
         ["Priorización de acciones regulatorias", "Criterios descriptivos y análisis histórico, sin soporte de reglas de asociación",
          "Cruces empresa × departamento y reglas estables"],
         ["Actualización", "Se repite la depuración en cada publicación", "Reejecución del pipeline"]],
        [2300, 2900, 3294]))
    c.append(note("Elaboración propia."))

    c.append(heading(3, "2.3.2. Definición y explicación de los indicadores KPI"))
    c.append(para("Se definieron dos grupos de indicadores: los indicadores de negocio, que el dashboard muestra para "
                  "la supervisión, y los indicadores del proyecto, que miden el cumplimiento de los objetivos "
                  "específicos (Tabla 5). La Tabla 13 presenta los primeros."))
    c.append(caption("Tabla", "Indicadores de negocio del dashboard"))
    c.append(table(
        ["KPI", "Fórmula", "Valor", "Interpretación"],
        [["Reclamos resueltos", "Σ reclamos resueltos en primera instancia", "20,66 M (2016–2026)",
          "Volumen y tendencia del sector"],
         ["Tasa de fundados", "(Fundados + Parcialmente fundados) / reclamos resueltos", "35,6 %",
          "Proporción de reclamos en que la empresa reconoce que el usuario tenía razón; a diferencia del volumen, "
          "no depende del tamaño de la operadora"],
         ["Reglas estables", "N.º de reglas con lift > 1,2 en al menos dos de los años 2023–2025", "120",
          "Patrones estructurales sobre los que se puede decidir"],
         ["% de reglas estables", "Reglas estables / reglas del período", "91,6 %", "Confiabilidad del modelo vigente"],
         ["Lift de una regla", "Confianza de la regla / proporción del sentido en el período", "Hasta 3,14",
          "Cuántas veces más probable es el resultado cuando se presenta el patrón"]],
        [1700, 2600, 1300, 2894]))
    c.append(note("Elaboración propia. La tasa de fundados se calcula como cociente de sumas, ponderado por el número "
                  "de reclamos, por lo que se mantiene correcta al aplicar filtros."))
    c.append(para("La Tabla 14 muestra el resultado de los indicadores del proyecto."))
    c.append(caption("Tabla", "Cumplimiento de los objetivos específicos"))
    c.append(table(
        ["Objetivo", "Meta", "Resultado", "Estado"],
        [["OE1. Depurar y estandarizar el dataset 10.2 mediante un flujo automatizado",
          "≥ 95 % de registros válidos y 0 variantes duplicadas", "100 % y 0", "Cumple"],
         ["OE2. Implementar una arquitectura escalable y una estructura transaccional ponderada",
          "100 % de reclamos conciliados", "100 % (20 660 031 reclamos)", "Cumple"],
         ["OE3. Detectar focos de conflictividad con FP-Growth y Apriori",
          "≥ 10 reglas accionables, ≥ 70 % estables y mismo conjunto en ambos algoritmos",
          "131 reglas (51 con consecuente Fundado), 91,6 % estables y 100 % de coincidencia (2023-2026)", "Cumple"],
         ["OE4. Desarrollar un tablero analítico e interactivo",
          "≥ 4 vistas validadas con ≥ 4/5 en utilidad para la priorización regulatoria y claridad ejecutiva",
          "13 vistas implementadas en 3 páginas, validadas por los 4 integrantes en rol de supervisor con ≥ 4/5", "Cumple"]],
        [2500, 2500, 2300, 1194]))
    c.append(note("Elaboración propia. OE4 se validó con la lista de verificación definida en la Tabla 5: los cuatro integrantes "
                  "del equipo, en rol de supervisor, calificaron cada vista en utilidad para la priorización regulatoria "
                  "y claridad ejecutiva. Al ser una validación interna, se recomienda repetirla con usuarios de OSIPTEL."))

    c.append(heading(3, "2.3.3. Propuesta visual de la solución"))
    c.append(subheading("Diseño de los dashboards"))
    c.append(para("El dashboard “OSIPTEL · Reclamos y reglas de asociación” se construyó con AI/BI Dashboards "
                  "(Databricks, 2026a) y se definió como código: un script en Python genera su especificación, lo que "
                  "permite versionarlo y regenerarlo. Lee una capa de consumo con etiquetas legibles, en la que las "
                  "ocho empresas con más reclamos se muestran por su nombre y el resto se agrupa como “Otras "
                  "operadoras”. Se usó la paleta Okabe-Ito, apta para personas con daltonismo, con un color fijo por "
                  "sentido de resolución. Incluye filtros globales de año, empresa, departamento y servicio, y se "
                  "organiza en tres páginas (Figuras 13 a 15)."))
    pages = [
        ("Página “Resumen ejecutivo” del dashboard", "dash_resumen.png",
         "La página Resumen ejecutivo responde a la pregunta de cómo evolucionan los reclamos y dónde se concentran "
         "los fundados. Incluye cuatro KPI, los reclamos por mes y sentido, la tasa de fundados por empresa, los "
         "reclamos por materia y la tasa de fundados por año."),
        ("Página “Reglas de asociación” del dashboard", "dash_reglas.png",
         "La página Reglas de asociación presenta la dispersión de reglas (soporte frente a confianza, con el lift "
         "como color), el grafo de asociaciones entre los diez ítems con más reclamos y el sentido de la resolución, "
         "y la tabla de reglas ordenada por lift. El período 2023-2026 aparece seleccionado por defecto por ser el "
         "más estable y el único que incluye el medio de presentación."),
        ("Página “Priorización y estabilidad” del dashboard", "dash_priorizacion.png",
         "La página Priorización y estabilidad muestra el mapa de calor de la tasa de fundados por empresa y "
         "departamento, y el lift por año de las doce reglas estables más fuertes."),
    ]
    for title, fig, text in pages:
        c.append(caption("Figura", title))
        c.append(image(FIGURES / fig))
        c.append(note("Elaboración propia en Databricks AI/BI Dashboards."))
        c.append(para(text))

    c.append(subheading("Análisis de la información"))
    c.append(para("La Tabla 15 relaciona cada vista con la parte de la problemática que atiende."))
    c.append(caption("Tabla", "Vistas del dashboard y problemática que atienden"))
    c.append(table(
        ["Vista", "Qué muestra", "Problema específico que atiende"],
        [["KPI y tendencia mensual", "Volumen, tasa de fundados y solidez del modelo",
          "PE4: visión consolidada para la toma de decisiones regulatorias"],
         ["Tasa de fundados por empresa", "Comparación entre operadoras",
          "PE3: indicadores agregados que no muestran dónde se concentran las resoluciones fundadas"],
         ["Dispersión y tabla de reglas", "Patrones multivariables con soporte, confianza y lift",
          "PE3: detección sistemática de combinaciones asociadas a resoluciones fundadas"],
         ["Grafo de asociaciones", "Atributos que conducen a cada sentido de resolución",
          "PE4: traducción de las asociaciones en criterios comprensibles"],
         ["Mapa de calor empresa × departamento", "Tasa de fundados en cada cruce",
          "PE4: criterios objetivos para priorizar acciones preventivas"],
         ["Mapa de calor de estabilidad", "Lift de las reglas año a año",
          "PE3: distinción entre focos recurrentes y eventos coyunturales"]],
        [2500, 2700, 3294]))
    c.append(note("Elaboración propia. PE1 y PE2 se atienden con el flujo automatizado de preparación y la arquitectura "
                  "escalable descritos en 2.1 y 2.2.3."))
    c.append(para("El análisis de la información evidencia tres hallazgos. Primero, la calidad e idoneidad en la "
                  "prestación del servicio es la materia con mayor probabilidad de resolución fundada: las reglas más "
                  "fuertes la incluyen, con confianzas de 97 % a 99 % y un lift cercano a 3. Segundo, hay una gran "
                  "disparidad entre operadoras: la tasa de fundados alcanza el 44,4 % en INTEGRATEL y el 34,4 % en "
                  "ENTEL, frente al 5,8 % en AMÉRICA MÓVIL. Una tasa tan baja puede reflejar un buen servicio o "
                  "resoluciones de primera instancia poco favorables al usuario, por lo que conviene contrastarla con "
                  "las apelaciones ante el TRASU. Tercero, el perfil de los reclamos cambió desde 2023, por lo que "
                  "las decisiones deben basarse en el modelo 2023-2026."))
    return c


def chapters_3_4():
    c = [heading(1, "3. Conclusiones", page_break=True)]
    for t in [
        "En respuesta al problema general, la solución de Big Data y Data Mining basada en reglas de asociación, "
        "implementada sin costo en Databricks Free Edition, fortalece la supervisión, la fiscalización y la toma de "
        "decisiones regulatorias: convierte los 20,66 millones de reclamos del dataset 10.2 en reglas estables y en "
        "un tablero que indica con qué operadora, dónde y en qué tipo de reclamo priorizar las acciones preventivas.",
        "El flujo automatizado sobre una arquitectura Medallion resolvió de forma trazable los problemas de calidad "
        "del dataset (OE1 y OE2): se alcanzó un 100 % de registros válidos, sin variantes duplicadas, y una "
        "conciliación del 100 % de los 20 660 031 reclamos en todas las capas.",
        "El FP-Growth ponderado resultó adecuado para datos agregados por conteo: produce los mismos resultados que "
        "minar cada reclamo, pero sobre decenas de miles de transacciones en lugar de 20,6 millones. Su coincidencia "
        "total con Apriori validó la implementación.",
        "El modelo 2023-2026 cumple las metas de OE3, con 131 reglas no redundantes, el 91,6 % de ellas estables. "
        "El histórico completo solo alcanza un 60 % de estabilidad, lo que evidencia un cambio en el perfil de los "
        "reclamos a partir de 2023.",
        "Los patrones descubiertos señalan focos recurrentes de conflictividad: los reclamos por calidad e idoneidad "
        "del servicio, en particular los de INTEGRATEL presentados por página web y los de televisión de paga en "
        "Cajamarca, se resuelven a favor del usuario en más del 96 % de los casos, con un lift cercano a 3.",
        "El dashboard traduce los resultados al lenguaje del negocio mediante la tasa de fundados, un indicador que, "
        "a diferencia del volumen, no depende del tamaño de cada operadora y orienta la priorización por empresa, "
        "departamento y patrón.",
    ]:
        c.append(bullet(t))

    c.append(heading(1, "4. Recomendaciones"))
    for t in [
        "Priorizar las acciones de supervisión sobre los patrones estables con mayor lift, empezando por los reclamos "
        "de calidad e idoneidad del servicio de INTEGRATEL presentados por página web.",
        "Contrastar las tasas de fundados muy bajas, como la de AMÉRICA MÓVIL (5,8 %), con las apelaciones resueltas "
        "por el TRASU, para determinar si reflejan un buen servicio o resoluciones poco favorables al usuario.",
        "Programar el pipeline como un Job mensual de Databricks, sincronizado con la publicación del dataset en "
        "Punku, para mantener el dashboard actualizado sin intervención manual.",
        "Integrar otros conjuntos de datos de Punku (10.1 y apelaciones ante el TRASU) y datos demográficos del INEI, "
        "para normalizar los indicadores por población o por líneas en servicio.",
        "Promover que las operadoras reduzcan el uso de categorías genéricas (“Otros” y “Otras materias "
        "reclamables”) y registren siempre el medio de presentación, para mejorar el poder explicativo de los patrones.",
        "Validar el dashboard con usuarios de la DFI y la DAPU, y recalibrar los umbrales del modelo cada año, para "
        "evitar que la supervisión se base en patrones que dejaron de cumplirse.",
    ]:
        c.append(bullet(t))
    return c


def reference(parts):
    """parts: list of (text, italic) tuples, rendered with APA hanging indent."""
    rr = []
    for text, italic in parts:
        rpr = '<w:rFonts w:cs="Times New Roman"/>' + ("<w:i/><w:iCs/>" if italic else "")
        rr.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>')
    return ('<w:p><w:pPr><w:spacing w:after="160"/><w:ind w:left="709" w:hanging="709"/>'
            '<w:rPr><w:rFonts w:cs="Times New Roman"/></w:rPr></w:pPr>' + "".join(rr) + "</w:p>")


NEW_REFS_AFTER_AGRAWAL = [reference([
    ("Borgelt, C. (2012). Frequent item set mining. ", False),
    ("WIREs Data Mining and Knowledge Discovery, 2", True),
    ("(6), 437–456. https://doi.org/10.1002/widm.1074", False)])]
NEW_REFS_AFTER_CHAPMAN = [
    reference([("Databricks. (2026a). ", False), ("Dashboards", True),
               (". Databricks Documentation. https://docs.databricks.com/aws/en/dashboards/", False)]),
    reference([("Databricks. (2026b). ", False), ("What is Delta Lake in Databricks?", True),
               (" Databricks Documentation. https://docs.databricks.com/aws/en/delta/", False)]),
    reference([("Databricks. (2026c). ", False), ("What is the medallion lakehouse architecture?", True),
               (" Databricks Documentation. https://docs.databricks.com/aws/en/lakehouse/medallion", False)]),
]


# ---------------------------------------------------------------- assembly

def paragraph_end(xml, needle):
    i = xml.index(needle)
    return xml.index("</w:p>", i) + len("</w:p>")


def main():
    work = Path(tempfile.mkdtemp(dir=OUTPUT.parent))
    try:
        with zipfile.ZipFile(PARTIAL) as z:
            z.extractall(work)
        doc_path = work / "word" / "document.xml"
        xml = doc_path.read_text(encoding="utf8")

        # cover
        assert xml.count("INFORME DEL TRABAJO PARCIAL") == 1
        xml = xml.replace("INFORME DEL TRABAJO PARCIAL", "INFORME DEL TRABAJO FINAL")
        # chapter 1 quoted 811 167 rows; the reconciled Bronze load of the same file has 811 163
        assert xml.count("811 167") == 2
        xml = xml.replace("811 167", "811 163")

        # chapters 2-4 go right before the references heading (last occurrence: the first is in the TOC)
        ref_title = xml.rindex("Referencias Bibliográficas")
        ref_p = xml.rindex("<w:p ", 0, ref_title)
        content = "".join(chapter_2() + chapters_3_4())
        heading_ref = xml[ref_p:ref_title].replace('<w:pStyle w:val="Ttulo1"/>',
                                                   '<w:pStyle w:val="Ttulo1"/><w:pageBreakBefore/>', 1)
        xml = xml[:ref_p] + content + heading_ref + xml[ref_title:]

        # references, alphabetical
        pos = paragraph_end(xml, "Fast algorithms for mining association rules")
        xml = xml[:pos] + "".join(NEW_REFS_AFTER_AGRAWAL) + xml[pos:]
        pos = paragraph_end(xml, "Step-by-step data mining guide")
        xml = xml[:pos] + "".join(NEW_REFS_AFTER_CHAPMAN) + xml[pos:]
        doc_path.write_text(xml, encoding="utf8")

        # images
        rels_path = work / "word" / "_rels" / "document.xml.rels"
        rels = rels_path.read_text(encoding="utf8")
        add = "".join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                      f'relationships/image" Target="media/{name}"/>' for rid, name, _ in images)
        rels_path.write_text(rels.replace("</Relationships>", add + "</Relationships>"), encoding="utf8")
        for _, name, src in images:
            shutil.copy(src, work / "word" / "media" / name)

        # ask Word to refresh the TOC, list of tables and list of figures on open
        settings_path = work / "word" / "settings.xml"
        settings = settings_path.read_text(encoding="utf8")
        if "<w:updateFields" not in settings:
            settings = re.sub(r"(<w:(?:hdrShapeDefaults|footnotePr|endnotePr|compat)[ >/])",
                              r'<w:updateFields w:val="true"/>\1', settings, count=1)
        settings_path.write_text(settings, encoding="utf8")

        if OUTPUT.exists():
            OUTPUT.unlink()
        with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(work.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(work).as_posix())
    finally:
        shutil.rmtree(work)
    print("ok", OUTPUT, "figures:", next(FIG_SEQ) - 1, "tables:", next(TAB_SEQ) - 1)


main()
