// Final presentation deck (chapter 2 focus). Same palette and typography as the partial deck.
// Usage: NODE_PATH=<dir with pptxgenjs> node build_deck.js <figures_dir> <logo.jpeg> <apply_theme.js> <out.pptx>
const path = require("path");
const pptxgen = require("pptxgenjs");

const [FIG, LOGO, APPLY_THEME, OUT] = process.argv.slice(2);
const { applyTheme } = require(APPLY_THEME);

const THEME = {
  name: "OSIPTEL Grupo 4",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "262626", lt1: "FFFFFF", dk2: "1F3864", lt2: "DCE6F2",
    accent1: "1F3864", accent2: "E46C0A", accent3: "2E75B6", accent4: "595959",
    accent5: "A6A6A6", accent6: "009E73", hlink: "2E75B6", folHlink: "595959",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in, same as the partial deck
pres.title = "Trabajo final Grupo 4 - Reglas de asociación en reclamos de OSIPTEL";
pres.author = "Grupo 4";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const FOOTER = "Grupo 4 · Data Mining &amp; Big Data";

// ------------------------------------------------------------------ layouts
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 1.25, w: 9, h: 1.2, fontSize: 28, bold: true,
      color: C.background1, align: "center", valign: "middle" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.5, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.4, y: 0.22, w: 9.2, h: 0.62, fontSize: 26, bold: true,
      color: C.text2, align: "center", valign: "middle" }, text: "" } },
    { text: { text: "Grupo 4 · Data Mining & Big Data", options: { x: 0.4, y: 5.25, w: 5, h: 0.25, fontSize: 9,
      color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 9.1, y: 5.25, w: 0.5, h: 0.25, fontSize: 9, color: HEX.accent4, align: "right" },
});
pres.defineSlideMaster({
  title: "SECTION",
  background: { color: C.background2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.0, w: 8.4, h: 0.9, fontSize: 32, bold: true,
      color: C.text2, align: "left", valign: "middle" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 2.9, w: 8.4, h: 0.8, fontSize: 16,
      color: C.accent4, align: "left", valign: "top" }, text: "" } },
  ],
  slideNumber: { x: 9.1, y: 5.25, w: 0.5, h: 0.25, fontSize: 9, color: HEX.accent4, align: "right" },
});

// ------------------------------------------------------------------ helpers
const txt = (slide, text, o) => slide.addText(text, { isTextBox: true, margin: 0, ...o });

function card(slide, x, y, w, h, name, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill },
    line: { color: fill }, objectName: name });
}

function stat(slide, x, y, w, big, label, color = C.text2, bigSize = 30) {
  txt(slide, big, { x, y, w, h: 0.55, fontSize: bigSize, bold: true, color, objectName: `stat ${big}` });
  txt(slide, label, { x, y: y + 0.55, w, h: 0.5, fontSize: 12, color: C.accent4, valign: "top" });
}

function circleNum(slide, x, y, d, label, fill = C.text2) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill },
    objectName: `circle ${label}` });
  txt(slide, String(label), { x, y, w: d, h: d, fontSize: d > 0.5 ? 18 : 14, bold: true, color: C.background1,
    align: "center", valign: "middle" });
}

function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}

function section(title, sub, sectionTitle) {
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle });
  s.addText(title, { placeholder: "title" });
  s.addText(sub, { placeholder: "body" });
  return s;
}

function arrowRight(slide, x, y, w = 0.3) {
  slide.addShape(pres.shapes.RIGHT_ARROW, { x, y, w, h: 0.28, fill: { color: C.accent5 }, line: { color: C.accent5 },
    objectName: "arrow" });
}

function simpleTable(slide, headers, rows, opts) {
  const head = headers.map((h) => ({ text: h, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }));
  const body = rows.map((r, i) => r.map((c) => (typeof c === "object" ? c :
    { text: c, options: { fill: { color: i % 2 ? HEX.lt1 : "F2F6FB" } } })));
  slide.addTable([head, ...body], { fontSize: 12, color: HEX.dk1, border: { type: "solid", pt: 0.5, color: "BFBFBF" },
    valign: "middle", margin: 0.05, ...opts });
}

// ------------------------------------------------------------------ 1. title
pres.addSection({ title: "Introducción" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Introducción" });
card(s, 0.4, 0.3, 0.62, 0.62, "logo frame", C.background1);
s.addImage({ path: LOGO, x: 0.46, y: 0.35, w: 0.5, h: 0.51, altText: "Logo UPC" });
txt(s, "Universidad Peruana de Ciencias Aplicadas · 1FIS0299 – Data Mining & Big Data",
  { x: 1.2, y: 0.45, w: 8, h: 0.3, fontSize: 11, color: C.background1 });
s.addText("Reglas de asociación para fortalecer la supervisión y fiscalización regulatoria de OSIPTEL",
  { placeholder: "title" });
txt(s, "Trabajo final · Planteamiento del proyecto de la solución tecnológica",
  { x: 0.5, y: 2.55, w: 9, h: 0.4, fontSize: 16, italic: true, color: C.accent2, align: "center" });
txt(s, [
  { text: "Renzo Ivan Matos Cuba (u202517343)", options: { breakLine: true } },
  { text: "Alvaro Patricio Soto Hidalgo (u202120981)", options: { breakLine: true } },
  { text: "Fabian Enrrique Sebastian Mendoza (u202413790)", options: { breakLine: true } },
  { text: "Neil Marco Antonio Hilario Ponce (u202315853)" },
], { x: 0.5, y: 3.75, w: 5, h: 1.2, fontSize: 12, bold: true, color: C.background1, valign: "top" });
txt(s, [
  { text: "Profesor: Roberto Elías Montero Flores", options: { breakLine: true } },
  { text: "Lima, 12 de diciembre de 2026" },
], { x: 5.5, y: 3.75, w: 4, h: 0.6, fontSize: 12, bold: true, color: C.background1, align: "right", valign: "top" });
s.addNotes("Saludar y presentar al equipo. En el parcial definimos el problema; hoy mostramos la solución construida: "
  + "la estrategia de datos, la aplicación de CRISP-DM y el dashboard, con los resultados medidos contra los objetivos.");

// ------------------------------------------------------------------ 2. problem recap
s = content("El punto de partida: muchos datos, pocos patrones", "Introducción");
stat(s, 0.6, 1.2, 3.2, "20,66 M", "reclamos resueltos en primera instancia (2016 – jun. 2026)");
stat(s, 0.6, 2.4, 3.2, "811 163", "filas agregadas en el dataset 10.2 de Punku");
stat(s, 0.6, 3.6, 3.2, "35,6 %", "se resuelven a favor del usuario (fundados)", C.accent2);
card(s, 4.3, 1.2, 5.1, 3.6, "problem card");
txt(s, "Problema", { x: 4.6, y: 1.4, w: 4.5, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
txt(s, "La supervisión depende de reportes descriptivos agregados: no permiten detectar a tiempo los focos "
  + "recurrentes de conflictividad ni priorizar la fiscalización con evidencia.",
  { x: 4.6, y: 1.8, w: 4.5, h: 1.2, fontSize: 14, color: C.text1, valign: "top" });
txt(s, "Solución propuesta", { x: 4.6, y: 3.05, w: 4.5, h: 0.35, fontSize: 16, bold: true, color: C.accent2 });
txt(s, "Descubrir con reglas de asociación (FP-Growth) qué combinaciones llevan a resoluciones fundadas y "
  + "llevarlas a un tablero para priorizar acciones preventivas.", { x: 4.6, y: 3.45, w: 4.5, h: 1.1, fontSize: 14, color: C.text1, valign: "top" });
s.addNotes("Recordatorio rápido del parcial. OSIPTEL publica en Punku los reclamos resueltos: más de 20 millones. "
  + "Hoy se analizan con tablas dinámicas y frecuencias. Eso dice cuántos reclamos hay, pero no qué combinación de "
  + "factores hace que el usuario tenga la razón. Ese es el vacío que atacamos.");

// ------------------------------------------------------------------ 3. objectives
s = content("Cuatro objetivos, cuatro metas medibles", "Introducción");
const oes = [
  ["OE1", "Depurar los datos con un flujo automatizado", "≥ 95 % de registros válidos y 0 variantes duplicadas"],
  ["OE2", "Arquitectura escalable y ponderada", "100 % de reclamos conciliados"],
  ["OE3", "Detectar focos de conflictividad", "≥ 10 reglas accionables, ≥ 70 % estables, FP-Growth = Apriori"],
  ["OE4", "Tablero para priorizar acciones", "≥ 4 vistas con ≥ 4/5 en utilidad y claridad"],
];
oes.forEach(([code, name, goal], i) => {
  const x = 0.5 + i * 2.3;
  card(s, x, 1.25, 2.1, 3.0, `card ${code}`);
  circleNum(s, x + 0.75, 1.45, 0.6, code.slice(2));
  txt(s, code, { x: x + 0.15, y: 2.15, w: 1.8, h: 0.3, fontSize: 14, bold: true, color: C.accent2, align: "center" });
  txt(s, name, { x: x + 0.15, y: 2.5, w: 1.8, h: 0.7, fontSize: 14, bold: true, color: C.text2, align: "center", valign: "top" });
  txt(s, goal, { x: x + 0.15, y: 3.25, w: 1.8, h: 0.9, fontSize: 12, color: C.accent4, align: "center", valign: "top" });
});
txt(s, "Al final mostramos el cumplimiento de cada meta.", { x: 0.5, y: 4.5, w: 9, h: 0.35, fontSize: 14,
  italic: true, color: C.text2, align: "center" });
s.addNotes("Estos son los cuatro objetivos del parcial con sus metas. Todo lo que mostramos a continuación responde "
  + "a alguno de ellos; al cierre volvemos a esta lista con los resultados.");

// ------------------------------------------------------------------ 2.1
pres.addSection({ title: "2.1 Estrategia de datos" });
section("2.1 Estrategia de datos", "Big Data en Databricks y almacenamiento por capas", "2.1 Estrategia de datos");

s = content("Toda la solución corre en Databricks, con costo US$\u00A00", "2.1 Estrategia de datos");
s.addImage({ path: path.join(FIG, "fig_arquitectura.png"), x: 0.6, y: 1.0, w: 8.8, h: 4.0,
  altText: "Arquitectura implementada: Punku, Volume raw, Bronze, Silver, Gold, modelado y dashboard en Databricks" });
s.addNotes("Usamos Databricks Free Edition: Spark para procesar, Delta Lake para guardar, Unity Catalog para gobernar "
  + "y AI/BI Dashboards para visualizar. Cambiamos Power BI por AI/BI para no salir de la plataforma. La ingesta es "
  + "por lotes porque OSIPTEL publica mensualmente. Todo el código está versionado en GitHub.");

s = content("Arquitectura Medallion: cada capa con una responsabilidad", "2.1 Estrategia de datos");
const layers = [
  ["Bronze", "811 163 filas", "Dato tal cual se publica, con auditoría", "F3E1CF"],
  ["Silver", "667 877 filas", "Limpio, homologado y sin duplicados", "E6EBEF"],
  ["Gold · modelo", "148 707 transacciones", "Transacciones ponderadas, itemsets y reglas", "F8EBC2"],
  ["Gold · consumo", "4 tablas", "Etiquetas legibles para el dashboard", "FBE0D2"],
];
layers.forEach(([name, n, desc, fill], i) => {
  const x = 0.5 + i * 2.35;
  card(s, x, 1.2, 2.0, 2.4, `layer ${name}`, fill);
  txt(s, name, { x: x + 0.1, y: 1.35, w: 1.8, h: 0.4, fontSize: 16, bold: true, color: C.text1, align: "center" });
  txt(s, n, { x: x + 0.1, y: 1.85, w: 1.8, h: 0.5, fontSize: 15, bold: true, color: C.text2, align: "center" });
  txt(s, desc, { x: x + 0.1, y: 2.45, w: 1.8, h: 1.0, fontSize: 12, color: C.accent4, align: "center", valign: "top" });
  if (i < 3) arrowRight(s, x + 2.03, 2.25);
});
card(s, 0.5, 3.95, 9.0, 0.95, "reconciliation card");
txt(s, [
  { text: "20 660 031 reclamos ", options: { bold: true, color: C.accent2 } },
  { text: "conciliados en todas las capas: cada notebook se detiene si el total no cuadra con la capa anterior." },
], { x: 0.75, y: 4.05, w: 8.5, h: 0.75, fontSize: 14, color: C.text1, valign: "middle" });
s.addNotes("Bronze guarda el archivo tal como se publica. Silver aplica la limpieza. Gold tiene la base para el modelo "
  + "y una capa de consumo para el dashboard. Lo importante: ningún reclamo se pierde entre capas; lo verificamos "
  + "automáticamente en cada paso.");

// ------------------------------------------------------------------ 2.2
pres.addSection({ title: "2.2 Estrategia de Data Mining" });
section("2.2 Estrategia de Data Mining", "Las seis fases de CRISP-DM aplicadas al dataset 10.2", "2.2 Estrategia de Data Mining");

s = content("CRISP-DM aplicado al caso", "2.2 Estrategia de Data Mining");
const phases = [
  ["Negocio", "Reglas con el sentido de la resolución como consecuente"],
  ["Datos", "811 163 filas y 7 problemas de calidad"],
  ["Preparación", "Limpieza, homologación y transacciones"],
  ["Modelado", "FP-Growth ponderado en dos períodos"],
  ["Evaluación", "Estabilidad, Apriori y relevancia"],
  ["Implementación", "Pipeline de 5 notebooks y dashboard"],
];
phases.forEach(([name, desc], i) => {
  const x = 0.45 + i * 1.53;
  circleNum(s, x + 0.43, 1.45, 0.6, i + 1, i === 3 ? C.accent2 : C.text2);
  if (i < 5) s.addShape(pres.shapes.LINE, { x: x + 1.08, y: 1.75, w: 0.88, h: 0, line: { color: HEX.accent5, width: 1.5 },
    objectName: "timeline" });
  txt(s, name, { x, y: 2.25, w: 1.45, h: 0.35, fontSize: 14, bold: true, color: C.text2, align: "center" });
  txt(s, desc, { x, y: 2.65, w: 1.45, h: 1.2, fontSize: 12, color: C.accent4, align: "center", valign: "top" });
});
txt(s, "Cada fase es un notebook versionado: la solución se puede volver a ejecutar completa ante cada publicación.",
  { x: 0.5, y: 4.3, w: 9, h: 0.5, fontSize: 14, italic: true, color: C.text2, align: "center" });
s.addNotes("Seguimos CRISP-DM. La comprensión del negocio viene del parcial. A continuación detallamos preparación, "
  + "modelado y evaluación, que son el núcleo del trabajo.");

s = content("Preparación: de datos sucios a catálogos limpios", "2.2 Estrategia de Data Mining");
simpleTable(s, ["Problema", "Alcance", "Tratamiento"], [
  ["Variantes de escritura", "178 empresas", "Clave normalizada"],
  ["Centinela “-” en medio", "100 % en 2016–2022", "“No reportado”"],
  ["Valores compuestos “|”", "2,09 %", "Lista de ítems"],
  ["Mes en el último día", "49 242 filas", "Primer día del mes"],
  ["Conteo vacío o decimal", "15 filas", "Exclusión o redondeo"],
], { x: 0.5, y: 1.15, w: 5.6, colW: [2.1, 1.7, 1.8], rowH: 0.42 });
stat(s, 6.6, 1.15, 2.9, "178 → 163", "empresas tras homologar (servicios: 20 → 13)");
stat(s, 6.6, 2.35, 2.9, "100 %", "registros válidos · OE1 cumplido (meta ≥ 95 %)", C.accent2);
txt(s, "El medio de presentación solo existe desde 2023: las reglas con canal se limitan a ese período.",
  { x: 0.5, y: 4.0, w: 9, h: 0.6, fontSize: 14, italic: true, color: C.text2 });
s.addNotes("Estos son los problemas que encontramos y cómo los tratamos. El hallazgo más importante: el medio de "
  + "presentación no se registraba antes de 2023, así que no es un error, es un campo que no existía. Por eso "
  + "minamos dos períodos. Resultado de OE1: 100 % de registros válidos.");

s = content("La clave técnica: FP-Growth ponderado", "2.2 Estrategia de Data Mining");
txt(s, "Una fila del dataset = una transacción con peso", { x: 0.5, y: 1.1, w: 4.6, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
const items = ["empresa = INTEGRATEL", "departamento = LIMA Y CALLAO", "servicio = Telefonía fija",
  "medio = Página web", "materia = Calidad e idoneidad", "sentido = Fundado"];
items.forEach((it, i) => {
  const fill = i === 5 ? C.accent2 : C.background2;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 1.55 + i * 0.42, w: 3.3, h: 0.34, rectRadius: 0.08,
    fill: { color: fill }, line: { color: fill }, objectName: `item ${i}` });
  txt(s, it, { x: 0.65, y: 1.55 + i * 0.42, w: 3.1, h: 0.34, fontSize: 12, bold: i === 5,
    color: i === 5 ? C.background1 : C.text1, valign: "middle" });
});
txt(s, "peso = N reclamos", { x: 3.95, y: 2.6, w: 1.4, h: 0.6, fontSize: 14, bold: true, color: C.accent2, valign: "middle" });
stat(s, 5.7, 1.15, 3.8, "20,66 M → 148 707", "reclamos representados como transacciones ponderadas", C.text2, 26);
stat(s, 5.7, 2.35, 3.8, "29 – 43 mil", "transacciones distintas por período: se mina en segundos", C.text2, 26);
stat(s, 5.7, 3.55, 3.8, "100 %", "conciliado · OE2 cumplido. Resultado idéntico a minar cada reclamo", C.accent2, 26);
s.addNotes("Cada fila del 10.2 resume muchos reclamos. En vez de expandirla a 20 millones de filas, insertamos cada "
  + "transacción en el árbol FP con su peso. Matemáticamente es lo mismo, pero sobre decenas de miles de "
  + "transacciones. Esta agregación es la técnica de Big Data que hizo viable el modelado.");

s = content("Modelado: reglas de clase con umbrales exigentes", "2.2 Estrategia de Data Mining");
[["Soporte", "≥ 0,5 %", "del total de reclamos del período"],
 ["Confianza", "≥ 60 %", "probabilidad del resultado ante el patrón"],
 ["Lift", "> 1,2", "fuerza real frente al promedio"]].forEach(([n, v, d], i) => {
  const x = 0.5 + i * 3.05;
  card(s, x, 1.15, 2.85, 1.6, `threshold ${n}`);
  txt(s, n, { x: x + 0.2, y: 1.25, w: 2.5, h: 0.3, fontSize: 14, color: C.accent4 });
  txt(s, v, { x: x + 0.2, y: 1.55, w: 2.5, h: 0.6, fontSize: 30, bold: true, color: C.text2 });
  txt(s, d, { x: x + 0.2, y: 2.15, w: 2.5, h: 0.5, fontSize: 12, color: C.accent4, valign: "top" });
});
txt(s, [
  { text: "Consecuente fijo: ", options: { bold: true, color: C.text2 } },
  { text: "el sentido de la resolución (Fundado, Infundado…), para evitar reglas triviales.", options: { breakLine: true } },
  { text: "Sin redundancia: ", options: { bold: true, color: C.text2 } },
  { text: "una regla queda solo si supera la confianza de sus versiones más generales.", options: { breakLine: true } },
  { text: "Dos períodos: ", options: { bold: true, color: C.text2 } },
  { text: "2016-2026 (sin canal) y 2023-2026 (con canal). Apriori como referencia." },
], { x: 0.5, y: 3.05, w: 9, h: 1.7, fontSize: 14, color: C.text1, valign: "top", paraSpaceAfter: 8 });
s.addNotes("Usamos los umbrales comprometidos en el parcial. La tasa base de fundados es 35,6 %, así que una "
  + "confianza de 60 % ya implica un lift cercano a 1,7: es un filtro exigente. Además fijamos el consecuente y "
  + "eliminamos reglas redundantes.");

s = content("Evaluación: el modelo 2023-2026 es el estable", "2.2 Estrategia de Data Mining");
s.addChart(pres.charts.BAR, [{ name: "% de reglas estables", labels: ["2016-2026", "2023-2026"], values: [60.0, 91.6] }], {
  x: 0.5, y: 1.05, w: 4.4, h: 3.6, barDir: "col", chartColors: [HEX.accent5, HEX.dk2], invertedColors: [HEX.accent5],
  showTitle: true, title: "% de reglas estables (meta ≥ 70 %)", titleFontSize: 13, titleColor: HEX.dk2, titleFontFace: "+mn-lt",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelColor: HEX.dk1, dataLabelFormatCode: '0.0"%"',
  dataLabelFontFace: "+mn-lt", valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 100,
  valGridLine: { style: "none" }, catGridLine: { style: "none" }, catAxisLabelColor: HEX.accent4,
  catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt", showLegend: false, barGapWidthPct: 80,
});
simpleTable(s, ["", "2016-2026", "2023-2026"], [
  ["Reglas", "40", "131"],
  ["Reglas estables", "24", "120"],
  ["FP-Growth = Apriori", "Sí", "Sí"],
], { x: 5.2, y: 1.15, w: 4.3, colW: [1.9, 1.2, 1.2], rowH: 0.42 });
txt(s, "El histórico no alcanza la meta porque el perfil de los reclamos cambió desde 2023. Para supervisar hoy se usa el modelo 2023-2026.",
  { x: 5.2, y: 3.0, w: 4.3, h: 1.4, fontSize: 14, color: C.text2, valign: "top" });
s.addNotes("Estabilidad: una regla es estable si mantiene lift mayor a 1,2 en al menos dos de los años 2023 a 2025. "
  + "El modelo 2023-2026 llega a 91,6 %. El histórico se queda en 60 %, y eso es un hallazgo: los patrones de "
  + "2016-2022 dejaron de cumplirse. FP-Growth y Apriori dieron exactamente los mismos itemsets; FP-Growth fue "
  + "entre 1,4 y 1,6 veces más rápido.");

s = content("Cómo se lee una regla", "2.2 Estrategia de Data Mining");
card(s, 0.5, 1.1, 9.0, 1.35, "rule card");
txt(s, [
  { text: "SI ", options: { bold: true, color: C.accent2 } },
  { text: "empresa = INTEGRATEL  +  materia = Calidad e idoneidad  +  medio = Página web  +  servicio = Telefonía fija", options: { breakLine: true } },
  { text: "ENTONCES ", options: { bold: true, color: C.accent2 } },
  { text: "el reclamo se resuelve Fundado", options: { bold: true } },
], { x: 0.75, y: 1.2, w: 8.5, h: 1.15, fontSize: 15, color: C.text1, valign: "middle" });
[["97,3 %", "Confianza", "97 de cada 100 reclamos así se resuelven a favor del usuario"],
 ["3,08", "Lift", "3 veces más probable que el promedio del período"],
 ["0,96 %", "Soporte", "cerca de 45 000 reclamos: no es una anécdota"]].forEach(([v, n, d], i) => {
  const x = 0.5 + i * 3.05;
  txt(s, v, { x, y: 2.75, w: 2.85, h: 0.6, fontSize: 32, bold: true, color: i === 1 ? C.accent2 : C.text2 });
  txt(s, n, { x, y: 3.35, w: 2.85, h: 0.3, fontSize: 14, bold: true, color: C.text1 });
  txt(s, d, { x, y: 3.65, w: 2.85, h: 0.7, fontSize: 12, color: C.accent4, valign: "top" });
});
txt(s, "Regla más fuerte: Cajamarca + calidad e idoneidad + televisión de paga → Fundado (confianza 99,2 %, lift 3,14).",
  { x: 0.5, y: 4.55, w: 9, h: 0.45, fontSize: 12, italic: true, color: C.text2 });
s.addNotes("Así se traduce una regla al negocio. Cada regla es una hipótesis de fiscalización respaldada por datos. "
  + "Las reglas más fuertes comparten la materia calidad e idoneidad del servicio.");

// ------------------------------------------------------------------ 2.3
pres.addSection({ title: "2.3 Propuesta de valor visual" });
section("2.3 Propuesta de valor visual", "Proceso To-Be, indicadores y dashboard", "2.3 Propuesta de valor visual");

s = content("Proceso To-Be: del reporte manual a la evidencia", "2.3 Propuesta de valor visual");
s.addImage({ path: path.join(FIG, "fig_to_be.png"), x: 0.75, y: 1.0, w: 8.5, h: 4.1,
  altText: "Flujograma To-Be: pipeline automatizado y decisiones del supervisor" });
s.addNotes("Arriba, el pipeline automatizado reemplaza la depuración manual del As-Is. Abajo, el supervisor revisa "
  + "los KPI, identifica los cruces críticos y confirma con una regla estable antes de priorizar la acción. Si "
  + "ninguna regla estable lo explica, se monitorea en el siguiente ciclo.");

s = content("KPI central: la tasa de fundados", "2.3 Propuesta de valor visual");
card(s, 0.5, 1.15, 4.4, 3.5, "kpi definition");
txt(s, "Tasa de fundados", { x: 0.75, y: 1.3, w: 4.0, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
txt(s, "(Fundados + Parcialmente fundados) ÷ reclamos resueltos", { x: 0.75, y: 1.8, w: 4.0, h: 0.7,
  fontSize: 14, italic: true, color: C.accent2, valign: "top" });
txt(s, "Mide cuántas veces la propia empresa reconoce que el usuario tenía razón. A diferencia del volumen, no "
  + "depende del tamaño de la operadora.", { x: 0.75, y: 2.6, w: 4.0, h: 1.8, fontSize: 14, color: C.text1, valign: "top" });
stat(s, 5.3, 1.15, 2.1, "20,66 M", "reclamos resueltos");
stat(s, 7.5, 1.15, 2.1, "35,6 %", "tasa de fundados", C.accent2);
stat(s, 5.3, 2.75, 2.1, "120", "reglas estables (2023-2026)");
stat(s, 7.5, 2.75, 2.1, "91,6 %", "de reglas estables");
s.addNotes("El volumen engaña: la empresa con más clientes siempre tiene más reclamos. La tasa de fundados sí compara "
  + "operadoras de distinto tamaño. Se calcula como cociente de sumas, así que sigue siendo correcta al filtrar.");

s = content("Dashboard: tres páginas para decidir", "2.3 Propuesta de valor visual");
[["Resumen ejecutivo", "¿Cómo evolucionan los reclamos y dónde se concentran los fundados?",
  "4 KPI · reclamos por mes y sentido · tasa por empresa, materia y año"],
 ["Reglas de asociación", "¿Qué combinaciones predicen una resolución fundada?",
  "Dispersión soporte–confianza · grafo de asociaciones · tabla de reglas"],
 ["Priorización y estabilidad", "¿Dónde actuar primero y en qué patrones confiar?",
  "Mapa de calor empresa × departamento · lift por año"]].forEach(([n, q, w], i) => {
  const x = 0.5 + i * 3.05;
  card(s, x, 1.15, 2.85, 3.3, `page ${n}`);
  circleNum(s, x + 0.2, 1.3, 0.5, i + 1, C.accent2);
  txt(s, n, { x: x + 0.8, y: 1.3, w: 1.95, h: 0.5, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
  txt(s, q, { x: x + 0.2, y: 2.0, w: 2.5, h: 1.0, fontSize: 14, italic: true, color: C.text1, valign: "top" });
  txt(s, w, { x: x + 0.2, y: 3.1, w: 2.5, h: 1.2, fontSize: 12, color: C.accent4, valign: "top" });
});
txt(s, "AI/BI Dashboards de Databricks · definido como código · filtros de año, empresa, departamento y servicio",
  { x: 0.5, y: 4.65, w: 9, h: 0.35, fontSize: 12, italic: true, color: C.text2, align: "center" });
s.addNotes("El dashboard tiene tres páginas, cada una responde una pregunta del supervisor. Está definido como "
  + "código, así que se versiona y se regenera igual. Paleta apta para daltonismo y colores fijos por sentido.");

const DASH = [
  ["Resumen ejecutivo: estado general y tasa de fundados", "dash_resumen.png", 2400, 1106,
   "Página 1. KPI arriba; luego reclamos por mes y sentido, tasa de fundados por empresa, por materia y por año. "
   + "Señalar que el volumen cae desde 2023 y la disparidad entre operadoras."],
  ["Reglas de asociación: qué predice “Fundado”", "dash_reglas.png", 2400, 1225,
   "Página 2. La dispersión separa reglas frecuentes y confiables; el color es el lift. El grafo muestra qué ítems "
   + "alimentan cada sentido. La tabla, ordenada por lift, es la lista de hipótesis de fiscalización."],
  ["Priorización y estabilidad: dónde actuar y en qué confiar", "dash_priorizacion.png", 2400, 1059,
   "Página 3. Mapa de calor empresa × departamento: las celdas más intensas son candidatas a supervisión focalizada. "
   + "A la derecha, el lift año a año: las reglas que se sostienen son focos recurrentes, no coyunturales. "
   + "2026 es un año incompleto (hasta junio), por eso algunos lifts bajan."],
];
DASH.forEach(([title, file, wpx, hpx, notes]) => {
  const sl = content(title, "2.3 Propuesta de valor visual");
  const maxW = 9.2, maxH = 4.15;
  let w = maxW, h = maxW * hpx / wpx;
  if (h > maxH) { h = maxH; w = maxH * wpx / hpx; }
  sl.addImage({ path: path.join(FIG, file), x: (10 - w) / 2, y: 0.98, w, h,
    altText: `Captura del dashboard: ${title}` });
  sl.addNotes(notes);
});

s = content("Hallazgo: gran disparidad entre operadoras", "2.3 Propuesta de valor visual");
const emp = [["AMÉRICA MÓVIL", 5.79], ["VIETTEL", 15.63], ["ENTEL", 34.38], ["INTEGRATEL", 44.37], ["DIRECTV", 46.7],
  ["WIN TELECOM", 59.69], ["WOW TEL", 60.06], ["OTRAS OPERADORAS", 74.95], ["TELEFÓNICA MULTIMEDIA", 75.09]];
s.addChart(pres.charts.BAR, [{ name: "Tasa de fundados", labels: emp.map((e) => e[0]), values: emp.map((e) => e[1]) }], {
  x: 0.4, y: 1.0, w: 5.4, h: 4.05, barDir: "bar", chartColors: [HEX.dk2],
  showTitle: true, title: "Tasa de fundados por empresa, 2016–2026 (%)", titleFontSize: 13, titleColor: HEX.dk2,
  titleFontFace: "+mn-lt", showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: HEX.dk1,
  dataLabelFormatCode: '0.0', dataLabelFontFace: "+mn-lt", valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 90,
  valGridLine: { style: "none" }, catGridLine: { style: "none" }, catAxisLabelColor: HEX.accent4, catAxisLabelFontSize: 11,
  catAxisLabelFontFace: "+mn-lt", showLegend: false, barGapWidthPct: 50,
});
txt(s, [
  { text: "INTEGRATEL: 44,4 % con 13,2\u00A0M de reclamos", options: { bullet: true, breakLine: true } },
  { text: "AMÉRICA MÓVIL: 5,8 % con 4,5\u00A0M → contrastar con las apelaciones ante el TRASU", options: { bullet: true, breakLine: true } },
  { text: "Calidad e idoneidad del servicio concentra las reglas con lift cercano a 3", options: { bullet: true, breakLine: true } },
  { text: "La tasa anual va de 26 % (2023) a 42 % (2025)", options: { bullet: true } },
], { x: 6.0, y: 1.2, w: 3.6, h: 3.6, fontSize: 14, color: C.text1, valign: "top", paraSpaceAfter: 10 });
s.addNotes("Las dos operadoras más grandes muestran comportamientos opuestos: el 44 % de los reclamos contra "
  + "INTEGRATEL se resuelve a favor del usuario, frente al 5,8 % de AMÉRICA MÓVIL. Una tasa tan baja puede ser buen "
  + "servicio o resoluciones poco favorables; por eso recomendamos cruzarla con las apelaciones del TRASU.");

s = content("Cumplimiento de objetivos", "2.3 Propuesta de valor visual");
const ok = { text: "Cumple", options: { bold: true, color: HEX.accent6 } };
simpleTable(s, ["Objetivo", "Meta", "Resultado", "Estado"], [
  ["OE1 · Depuración", "≥ 95 % válidos, 0 duplicados", "100 % y 0", ok],
  ["OE2 · Arquitectura", "100 % conciliado", "100 % (20 660 031)", ok],
  ["OE3 · Focos", "≥ 10 reglas accionables, ≥ 70 % estables, FP-Growth = Apriori", "131 reglas (51 Fundado), 91,6 %, coincidencia total", ok],
  ["OE4 · Tablero", "≥ 4 vistas con ≥ 4/5 en utilidad y claridad", "13 vistas validadas por el equipo (≥\u00A04/5)", ok],
], { x: 0.5, y: 1.2, w: 9.0, colW: [1.9, 3.0, 2.7, 1.4], rowH: 0.6, fontSize: 13 });
txt(s, "OE4: los 4 integrantes, en rol de supervisor, evaluaron cada vista con la lista de verificación",
  { x: 0.5, y: 4.4, w: 9, h: 0.4, fontSize: 14, italic: true, color: C.text2 });
s.addNotes("Volvemos a los cuatro objetivos. Los tres primeros se cumplen con evidencia medida en los notebooks. OE4 se "
  + "validó con la lista de verificación del parcial: los cuatro integrantes, en rol de supervisor, calificaron "
  + "cada vista con al menos 4/5 en utilidad y claridad. Es una validación interna; el siguiente paso es "
  + "repetirla con usuarios de OSIPTEL.");

// ------------------------------------------------------------------ closing
pres.addSection({ title: "Cierre" });
s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Cierre" });
txt(s, "Conclusiones y recomendaciones", { x: 0.5, y: 0.35, w: 9, h: 0.6, fontSize: 28, bold: true, color: C.background1, align: "center" });
txt(s, "Conclusiones", { x: 0.6, y: 1.15, w: 4.2, h: 0.4, fontSize: 16, bold: true, color: C.accent2 });
txt(s, [
  { text: "Fortalece la supervisión con evidencia, con costo US$\u00A00", options: { bullet: true, breakLine: true } },
  { text: "FP-Growth ponderado: mismo resultado que minar 20,6\u00A0M de reclamos", options: { bullet: true, breakLine: true } },
  { text: "Modelo 2023-2026: 131 reglas, 91,6 % estables", options: { bullet: true, breakLine: true } },
  { text: "Calidad e idoneidad del servicio: foco recurrente de conflictividad", options: { bullet: true } },
], { x: 0.6, y: 1.6, w: 4.2, h: 2.6, fontSize: 14, color: C.background1, valign: "top", paraSpaceAfter: 8 });
txt(s, "Recomendaciones", { x: 5.2, y: 1.15, w: 4.2, h: 0.4, fontSize: 16, bold: true, color: C.accent2 });
txt(s, [
  { text: "Priorizar la supervisión con las reglas estables de mayor lift", options: { bullet: true, breakLine: true } },
  { text: "Contrastar tasas muy bajas con las apelaciones del TRASU", options: { bullet: true, breakLine: true } },
  { text: "Programar el pipeline como Job mensual", options: { bullet: true, breakLine: true } },
  { text: "Integrar los datasets 10.1, TRASU e INEI", options: { bullet: true } },
], { x: 5.2, y: 1.6, w: 4.2, h: 2.6, fontSize: 14, color: C.background1, valign: "top", paraSpaceAfter: 8 });
txt(s, "¡Gracias! ¿Preguntas?", { x: 0.5, y: 4.45, w: 9, h: 0.6, fontSize: 24, bold: true, color: C.accent2, align: "center" });
s.addNotes("Cerrar con el valor para OSIPTEL: pasar de contar reclamos a saber dónde, con qué empresa y en qué tipo "
  + "de reclamo el usuario termina teniendo la razón. Abrir preguntas.");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("ok", OUT);
})();
