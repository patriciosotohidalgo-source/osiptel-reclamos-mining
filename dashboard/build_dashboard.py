"""Build the AI/BI (Lakeview) dashboard definition for the OSIPTEL association-rule project.

Usage: python build_dashboard.py > dashboard.json
Queries use bare table names; catalog/schema are supplied at deploy time
(--dataset-catalog workspace --dataset-schema osiptel).
"""

import json

# Okabe-Ito (colour-blind safe) palette
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#D55E00", "#56B4E9", "#F0E442", "#999999"]
SENTIDO_COLORS = [
    {"value": "Fundado", "color": "#D55E00"},
    {"value": "Parcialmente fundado", "color": "#E69F00"},
    {"value": "Infundado", "color": "#0072B2"},
    {"value": "Improcedente", "color": "#56B4E9"},
    {"value": "Inadmisible", "color": "#009E73"},
    {"value": "Otros", "color": "#999999"},
    {"value": "Múltiple", "color": "#CC79A7"},
]
PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 1}}
COMPACT = {"type": "number", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 1}}


# Value-sorted category orders (full dataset). AI/BI ignores custom sort on the y axis of horizontal bars,
# so these charts are vertical bars with the order pinned on the x axis.
EMPRESA_ORDER = ["TELEFÓNICA MULTIMEDIA", "OTRAS OPERADORAS", "WOW TEL", "WIN TELECOM", "DIRECTV",
                 "INTEGRATEL", "ENTEL", "VIETTEL", "AMÉRICA MÓVIL"]
MATERIA_ORDER = ["Facturación y cobro", "Calidad e idoneidad en la prestación del servicio",
                 "Incumplimiento de condiciones contractuales, ofertas y promociones", "Otras materias reclamables",
                 "Contratación no solicitada", "Otros", "Falta de ejecución de baja o suspensión del servicio",
                 "Múltiples materias", "Instalación, activación o traslado del servicio", "Migración",
                 "Falta de servicio", "Portabilidad", "Recargas", "No es materia de reclamo"]
TOP_FLOW_ITEMS = 10


def lines(sql):
    return [line + "\n" for line in sql.strip().splitlines()]


DATASETS = [
    {
        "name": "ds_reclamos",
        "displayName": "Reclamos resueltos",
        "queryLines": lines("""
SELECT mes, anio, empresa, departamento, servicio, medio, materia, sentido, reclamos, reclamos_fundados
FROM gold_dash_reclamos
"""),
        "columns": [
            {"displayName": "Reclamos resueltos", "description": "Total de reclamos resueltos en primera instancia",
             "expression": "SUM(`reclamos`)"},
            {"displayName": "Tasa de fundados", "description": "Reclamos fundados o parcialmente fundados / reclamos resueltos",
             "expression": "SUM(`reclamos_fundados`) * 1.0 / SUM(`reclamos`)"},
        ],
    },
    {
        "name": "ds_modelo_kpi",
        "displayName": "KPIs del modelo (2023-2026)",
        "queryLines": lines("""
SELECT COUNT(*) AS reglas,
       SUM(CASE WHEN estabilidad = 'Estable' THEN 1 ELSE 0 END) AS reglas_estables,
       SUM(CASE WHEN estabilidad = 'Estable' THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS pct_estables,
       MAX(lift) AS lift_max
FROM gold_dash_reglas
WHERE periodo = '2023-2026'
"""),
    },
    {
        "name": "ds_reglas",
        "displayName": "Reglas de asociación",
        "queryLines": lines("""
SELECT periodo, regla_id, antecedente, consecuente, n_antecedente, reclamos, soporte, confianza, lift,
       mejora, anios_estables, estabilidad,
       CASE WHEN incluye_lima THEN 'Sí' ELSE 'No' END AS incluye_lima
FROM gold_dash_reglas
ORDER BY lift DESC
"""),
    },
    {
        "name": "ds_estabilidad",
        "displayName": "Estabilidad temporal (top 12 reglas estables)",
        "queryLines": lines("""
WITH top AS (
  SELECT periodo, regla_id,
         ROW_NUMBER() OVER (PARTITION BY periodo ORDER BY lift DESC) AS rk
  FROM gold_dash_reglas
  WHERE estabilidad = 'Estable' AND NOT incluye_lima
)
SELECT a.periodo, CONCAT(a.regla_id, ' → ', a.consecuente) AS regla, CAST(a.anio AS STRING) AS anio, a.lift
FROM gold_dash_reglas_anio a
JOIN top t ON a.periodo = t.periodo AND a.regla_id = t.regla_id
WHERE t.rk <= 12 AND a.lift IS NOT NULL
"""),
    },
    {
        "name": "ds_flujo",
        "displayName": "Flujo ítem → sentido (top ítems)",
        "queryLines": lines(f"""
WITH ranked AS (
  SELECT periodo, item, DENSE_RANK() OVER (PARTITION BY periodo ORDER BY SUM(reclamos) DESC) AS rk
  FROM gold_dash_flujo
  GROUP BY periodo, item
)
SELECT f.periodo, f.atributo, f.item, f.consecuente, f.reclamos
FROM gold_dash_flujo f
JOIN ranked r ON f.periodo = r.periodo AND f.item = r.item
WHERE r.rk <= {TOP_FLOW_ITEMS}
"""),
    },
]


# ---------- widget helpers ----------

def text(name, md_lines, x, y, w, h):
    return {"widget": {"name": name, "multilineTextboxSpec": {"lines": md_lines}},
            "position": {"x": x, "y": y, "width": w, "height": h}}


def widget(name, dataset, fields, spec, x, y, w, h, disaggregated=False, filters=None):
    query = {"datasetName": dataset, "fields": [{"name": n, "expression": e} for n, e in fields],
             "disaggregated": disaggregated}
    if filters:
        query["filters"] = [{"expression": f} for f in filters]
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": query}], "spec": spec},
            "position": {"x": x, "y": y, "width": w, "height": h}}


def frame(title, description=None):
    f = {"showTitle": True, "title": title}
    if description:
        f.update({"showDescription": True, "description": description})
    return f


def counter(name, dataset, field, expr, title, fmt, x, y, disaggregated=False, description=None):
    value = {"fieldName": field, "displayName": title}
    if fmt:
        value["format"] = fmt
    spec = {"version": 2, "widgetType": "counter", "encodings": {"value": value}, "frame": frame(title, description)}
    return widget(name, dataset, [(field, expr)], spec, x, y, 3, 3, disaggregated)


def filt(name, wtype, bindings, title, x, y, w=4, h=2, default=None):
    """bindings: list of (dataset, field). One query per dataset so the filter applies to all of them."""
    queries, fields = [], []
    for ds, field in bindings:
        qn = f"{name}_{ds}"
        queries.append({"name": qn, "query": {"datasetName": ds, "fields": [{"name": field, "expression": f"`{field}`"}],
                                              "disaggregated": False}})
        fields.append({"fieldName": field, "displayName": title, "queryName": qn})
    spec = {"version": 2, "widgetType": wtype, "encodings": {"fields": fields}, "frame": frame(title)}
    if default is not None:
        spec["selection"] = {"defaultSelection": {"values": {"dataType": "STRING", "values": [{"value": default}]}}}
    return {"widget": {"name": name, "queries": queries, "spec": spec},
            "position": {"x": x, "y": y, "width": w, "height": h}}


M_RECLAMOS = ("measure(Reclamos resueltos)", "MEASURE(`Reclamos resueltos`)")
M_TASA = ("measure(Tasa de fundados)", "MEASURE(`Tasa de fundados`)")

# ---------- page 1: executive summary ----------

page_resumen = [
    text("titulo-resumen", [
        "# Reclamos de usuarios de telecomunicaciones — OSIPTEL\n", "\n",
        "Reclamos resueltos en primera instancia (dataset 10.2, portal Punku), 2016–2026. "
        "La **tasa de fundados** mide la proporción de reclamos resueltos a favor del usuario: "
        "es el indicador que orienta la priorización de la supervisión.",
    ], 0, 0, 12, 2),
    counter("kpi-reclamos", "ds_reclamos", *M_RECLAMOS, "Reclamos resueltos", COMPACT, 0, 2),
    counter("kpi-tasa", "ds_reclamos", *M_TASA, "Tasa de fundados", PCT, 3, 2,
            description="Fundados + parcialmente fundados / reclamos resueltos"),
    counter("kpi-reglas", "ds_modelo_kpi", "reglas_estables", "`reglas_estables`", "Reglas estables (2023-2026)",
            None, 6, 2, disaggregated=True, description="Reglas con lift > 1,2 en al menos 2 de 2023, 2024 y 2025"),
    counter("kpi-estables", "ds_modelo_kpi", "pct_estables", "`pct_estables`", "% de reglas estables", PCT, 9, 2,
            disaggregated=True, description="Meta OE3: ≥ 70 %"),
    widget("tendencia-sentido", "ds_reclamos",
           [("monthly(mes)", 'DATE_TRUNC("MONTH", `mes`)'), ("sentido", "`sentido`"), M_RECLAMOS],
           {"version": 3, "widgetType": "bar", "frame": frame("Reclamos resueltos por mes y sentido de la resolución"),
            "encodings": {
                "x": {"fieldName": "monthly(mes)", "scale": {"type": "temporal"}, "axis": {"hideTitle": True}},
                "y": {"fieldName": M_RECLAMOS[0], "scale": {"type": "quantitative"}, "displayName": "Reclamos",
                      "format": COMPACT},
                "color": {"fieldName": "sentido", "scale": {"type": "categorical", "mappings": SENTIDO_COLORS},
                          "displayName": "Sentido"}}},
           0, 5, 8, 6),
    widget("tasa-empresa", "ds_reclamos", [("empresa", "`empresa`"), M_TASA],
           {"version": 3, "widgetType": "bar",
            "frame": frame("Tasa de fundados por empresa", "Proporción de reclamos resueltos a favor del usuario"),
            "encodings": {
                "x": {"fieldName": "empresa", "scale": {"type": "categorical", "sort": {"by": "custom-order", "orderedValues": EMPRESA_ORDER}},
                      "axis": {"hideTitle": True}},
                "y": {"fieldName": M_TASA[0], "scale": {"type": "quantitative"}, "displayName": "Tasa de fundados",
                      "format": PCT}}},
           8, 5, 4, 6),
    widget("reclamos-materia", "ds_reclamos", [("materia", "`materia`"), M_RECLAMOS],
           {"version": 3, "widgetType": "bar", "frame": frame("Reclamos por materia reclamable"),
            "encodings": {
                "x": {"fieldName": "materia", "scale": {"type": "categorical", "sort": {"by": "custom-order", "orderedValues": MATERIA_ORDER}},
                      "axis": {"hideTitle": True}},
                "y": {"fieldName": M_RECLAMOS[0], "scale": {"type": "quantitative"}, "displayName": "Reclamos",
                      "format": COMPACT}}},
           0, 11, 6, 6),
    widget("tasa-anio", "ds_reclamos", [("anio", "`anio`"), M_TASA],
           {"version": 3, "widgetType": "bar",
            "frame": frame("Tasa de fundados por año", "Desde 2023 se reporta el medio de presentación"),
            "encodings": {
                "x": {"fieldName": "anio", "scale": {"type": "categorical"}, "axis": {"hideTitle": True}},
                "y": {"fieldName": M_TASA[0], "scale": {"type": "quantitative"}, "displayName": "Tasa de fundados",
                      "format": PCT}}},
           6, 11, 6, 6),
]

# ---------- page 2: association rules ----------

page_reglas = [
    text("titulo-reglas", [
        "## Reglas de asociación (FP-Growth ponderado)\n", "\n",
        "Soporte ≥ 0,5 %, confianza ≥ 60 %, lift > 1,2, consecuente = sentido de la resolución. "
        "El período **2023-2026** incluye el medio de presentación y es el modelo recomendado.",
    ], 0, 0, 12, 2),
    filt("f-periodo-reglas", "filter-single-select",
         [("ds_reglas", "periodo"), ("ds_flujo", "periodo")], "Período", 0, 2, default="2023-2026"),
    filt("f-consecuente", "filter-multi-select", [("ds_reglas", "consecuente"), ("ds_flujo", "consecuente")],
         "Sentido (consecuente)", 4, 2),
    filt("f-estabilidad", "filter-multi-select", [("ds_reglas", "estabilidad")], "Estabilidad", 8, 2),
    widget("dispersion-reglas", "ds_reglas",
           [("soporte", "`soporte`"), ("confianza", "`confianza`"), ("lift", "`lift`"), ("regla_id", "`regla_id`")],
           {"version": 3, "widgetType": "scatter",
            "frame": frame("Dispersión de reglas: soporte vs confianza (color = lift)",
                           "Arriba a la derecha: reglas frecuentes y confiables; más intenso = asociación más fuerte"),
            "encodings": {
                "x": {"fieldName": "soporte", "scale": {"type": "quantitative"}, "displayName": "Soporte", "format": PCT},
                "y": {"fieldName": "confianza", "scale": {"type": "quantitative"}, "displayName": "Confianza",
                      "format": PCT},
                "color": {"fieldName": "lift", "displayName": "Lift",
                          "scale": {"type": "quantitative",
                                    "colorRamp": {"mode": "custom-sequential",
                                                  "colors": {"start": "#56B4E9", "end": "#D55E00"}}}}}},
           0, 4, 7, 9, disaggregated=True),
    widget("grafo-flujo", "ds_flujo", [("item", "`item`"), ("consecuente", "`consecuente`"), ("sum(reclamos)", "SUM(`reclamos`)")],
           {"version": 1, "widgetType": "sankey",
            "frame": frame("Grafo de asociaciones: ítem → sentido",
                           f"Los {TOP_FLOW_ITEMS} ítems de las reglas con más reclamos; ancho = reclamos que comparten ítem y sentido"),
            "encodings": {"value": {"fieldName": "sum(reclamos)", "displayName": "Reclamos"},
                          "stages": [{"fieldName": "item", "displayName": "Ítem del antecedente"},
                                     {"fieldName": "consecuente", "displayName": "Sentido"}]}},
           7, 4, 5, 9),
    widget("tabla-reglas", "ds_reglas",
           [(c, f"`{c}`") for c in ["regla_id", "antecedente", "consecuente", "soporte", "confianza", "lift",
                                    "reclamos", "estabilidad", "anios_estables", "incluye_lima"]],
           {"version": 2, "widgetType": "table", "frame": frame("Reglas descubiertas (ordenadas por lift)"),
            "encodings": {"columns": [
                {"fieldName": "regla_id", "displayName": "ID"},
                {"fieldName": "antecedente", "displayName": "Antecedente (SI…)"},
                {"fieldName": "consecuente", "displayName": "Consecuente (ENTONCES…)"},
                {"fieldName": "soporte", "displayName": "Soporte", "format": {"type": "number-percent", "decimalPlaces": {"type": "exact", "places": 2}}},
                {"fieldName": "confianza", "displayName": "Confianza", "format": PCT},
                {"fieldName": "lift", "displayName": "Lift", "format": {"type": "number", "decimalPlaces": {"type": "exact", "places": 2}},
                 "style": {"type": "basic", "rules": [
                     {"condition": {"operand": {"type": "data-value", "value": "2.5"}, "operator": ">="},
                      "backgroundColor": {"hex": "#F6C6A8"}}]}},
                {"fieldName": "reclamos", "displayName": "Reclamos", "format": COMPACT},
                {"fieldName": "estabilidad", "displayName": "Estabilidad"},
                {"fieldName": "anios_estables", "displayName": "Años estables (2023-25)"},
                {"fieldName": "incluye_lima", "displayName": "Incluye Lima"},
            ]}},
           0, 13, 12, 8, disaggregated=True),
]

# ---------- page 3: prioritisation and stability ----------

page_prioridad = [
    text("titulo-prioridad", [
        "## Priorización regulatoria y estabilidad\n", "\n",
        "Dónde se concentran los reclamos fundados (empresa × departamento) y qué reglas se sostienen en el tiempo.",
    ], 0, 0, 12, 2),
    filt("f-periodo-estab", "filter-single-select", [("ds_estabilidad", "periodo")], "Período (estabilidad)",
         8, 2, default="2023-2026"),
    text("nota-prioridad", [
        "Use la página de **filtros globales** para acotar años, empresas o departamentos en el mapa de calor.",
    ], 0, 2, 8, 2),
    widget("calor-empresa-depto", "ds_reclamos", [("empresa", "`empresa`"), ("departamento", "`departamento`"), M_TASA],
           {"version": 3, "widgetType": "heatmap",
            "frame": frame("Mapa de calor: tasa de fundados por empresa y departamento",
                           "Más intenso = mayor proporción de reclamos resueltos a favor del usuario"),
            "encodings": {
                "x": {"fieldName": "empresa", "scale": {"type": "categorical"}, "axis": {"hideTitle": True}},
                "y": {"fieldName": "departamento", "scale": {"type": "categorical"}, "axis": {"hideTitle": True}},
                "color": {"fieldName": M_TASA[0], "displayName": "Tasa de fundados", "format": PCT,
                          "scale": {"type": "quantitative",
                                    "colorRamp": {"mode": "custom-sequential",
                                                  "colors": {"start": "#F7F7F7", "end": "#D55E00"}}}}}},
           0, 4, 7, 12),
    widget("calor-estabilidad", "ds_estabilidad", [("anio", "`anio`"), ("regla", "`regla`"), ("avg(lift)", "AVG(`lift`)")],
           {"version": 3, "widgetType": "heatmap",
            "frame": frame("Estabilidad: lift por año de las 12 reglas estables más fuertes",
                           "Lift > 1,2 = la asociación se mantiene ese año (excluye variantes con Lima y Callao)"),
            "encodings": {
                "x": {"fieldName": "anio", "scale": {"type": "categorical"}, "axis": {"hideTitle": True}},
                "y": {"fieldName": "regla", "scale": {"type": "categorical"}, "axis": {"hideTitle": True}},
                "color": {"fieldName": "avg(lift)", "displayName": "Lift",
                          "format": {"type": "number", "decimalPlaces": {"type": "exact", "places": 2}},
                          "scale": {"type": "quantitative",
                                    "colorRamp": {"mode": "custom-sequential",
                                                  "colors": {"start": "#F7F7F7", "end": "#0072B2"}}}},
                "label": {"show": True}}},
           7, 4, 5, 12),
]

# ---------- global filters ----------

page_filtros = [
    filt("g-anio", "filter-multi-select", [("ds_reclamos", "anio")], "Año", 0, 0),
    filt("g-empresa", "filter-multi-select", [("ds_reclamos", "empresa")], "Empresa", 0, 2),
    filt("g-departamento", "filter-multi-select", [("ds_reclamos", "departamento")], "Departamento", 0, 4),
    filt("g-servicio", "filter-multi-select", [("ds_reclamos", "servicio")], "Servicio", 0, 6),
]


def page(name, title, layout, ptype="PAGE_TYPE_CANVAS"):
    return {"name": name, "displayName": title, "pageType": ptype, "layoutVersion": "GRID_V1", "layout": layout}


DASHBOARD = {
    "datasets": DATASETS,
    "pages": [
        page("resumen", "Resumen ejecutivo", page_resumen),
        page("reglas", "Reglas de asociación", page_reglas),
        page("prioridad", "Priorización y estabilidad", page_prioridad),
        page("filtros", "Filtros", page_filtros, "PAGE_TYPE_GLOBAL_FILTERS"),
    ],
    "uiSettings": {
        "theme": {
            "canvasBackgroundColor": {"light": "#FAFAF9", "dark": "#1F272D"},
            "widgetBackgroundColor": {"light": "#FFFFFF", "dark": "#11171C"},
            "widgetBorderColor": {"light": "#FFFFFF", "dark": "#11171C"},
            "fontColor": {"light": "#1D2B36", "dark": "#E8ECF0"},
            "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
            "visualizationColors": PALETTE,
            "widgetHeaderAlignment": "LEFT",
        }
    },
}

if __name__ == "__main__":
    print(json.dumps(DASHBOARD, ensure_ascii=False, indent=1))
