import pptxgen from 'pptxgenjs';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');
const OUT = path.join(__dirname, 'Gmora_Technical_Pitch.pptx');

const pptx = new pptxgen();
pptx.layout = 'LAYOUT_WIDE';
pptx.author = 'Gmora';
pptx.company = 'Gmora';
pptx.subject = 'AI-assisted government services: technical justification and prototype proof';
pptx.title = 'Government services without the uncertainty';
pptx.lang = 'en-US';
pptx.theme = {
  headFontFace: 'Aptos Display',
  bodyFontFace: 'Aptos',
  lang: 'en-US',
};
pptx.defineLayout({ name: 'CUSTOM_WIDE', width: 13.333, height: 7.5 });
pptx.layout = 'CUSTOM_WIDE';

const W = 13.333;
const H = 7.5;
const C = {
  bg: '071321',
  bg2: '0B1E30',
  panel: '0E263B',
  panel2: '123149',
  ink: 'F3F8FC',
  muted: 'A8BDCC',
  cyan: '4AD5DF',
  cyan2: '9BEAF0',
  gold: 'FFC55A',
  pink: 'F17AA7',
  green: '78D5A2',
  red: 'F28C8C',
  line: '24465D',
  darkLine: '173247',
  white: 'FFFFFF',
};

const SHAPE = pptx.ShapeType;
const CHART = pptx.ChartType;

const ASSETS = {
  logo: path.join(ROOT, 'ui/public/logo.png'),
  citizen: path.join(ROOT, 'pitch_assets/interface/citizen-home.png'),
  services: path.join(ROOT, 'pitch_assets/interface/services-checklist.png'),
  documents: path.join(ROOT, 'pitch_assets/interface/documents-guidance.png'),
  admin: path.join(ROOT, 'pitch_assets/interface/admin-analytics.png'),
};

const exists = (file) => fs.existsSync(file);
for (const [name, file] of Object.entries(ASSETS)) {
  if (!exists(file)) throw new Error(`Missing presentation asset ${name}: ${file}`);
}

function addText(slide, text, x, y, w, h, opts = {}) {
  slide.addText(text, {
    x, y, w, h,
    fontFace: opts.fontFace || 'Aptos',
    fontSize: opts.fontSize ?? 16,
    color: opts.color || C.ink,
    bold: opts.bold || false,
    italic: opts.italic || false,
    margin: opts.margin ?? 0,
    breakLine: false,
    fit: opts.fit || 'shrink',
    valign: opts.valign || 'mid',
    align: opts.align || 'left',
    paraSpaceAfterPt: opts.paraSpaceAfterPt,
    bullet: opts.bullet,
    transparency: opts.transparency,
    charSpacing: opts.charSpacing,
    isTextBox: true,
  });
}

function addRect(slide, x, y, w, h, fill, opts = {}) {
  slide.addShape(SHAPE.rect, {
    x, y, w, h,
    fill: { color: fill, transparency: opts.transparency ?? 0 },
    line: { color: opts.line || fill, transparency: opts.lineTransparency ?? 100, width: opts.lineWidth || 0.5 },
    radius: opts.radius,
  });
}

function addRoundRect(slide, x, y, w, h, fill, opts = {}) {
  slide.addShape(SHAPE.roundRect, {
    x, y, w, h,
    rectRadius: opts.rectRadius,
    fill: { color: fill, transparency: opts.transparency ?? 0 },
    line: { color: opts.line || fill, transparency: opts.lineTransparency ?? 100, width: opts.lineWidth || 0.5 },
    shadow: opts.shadow ? { type: 'outer', color: '000000', opacity: 0.18, blur: 2, angle: 45, distance: 1 } : undefined,
  });
}

function addLine(slide, x1, y1, x2, y2, color = C.line, width = 1, transparency = 0, dash = 'solid') {
  slide.addShape(SHAPE.line, {
    x: x1, y: y1, w: x2 - x1, h: y2 - y1,
    line: { color, width, transparency, dashType: dash, beginArrowType: 'none', endArrowType: 'none' },
  });
}

function addDot(slide, x, y, size, color, opts = {}) {
  slide.addShape(SHAPE.ellipse, {
    x, y, w: size, h: size,
    fill: { color, transparency: opts.transparency ?? 0 },
    line: { color: opts.line || color, transparency: opts.lineTransparency ?? 100, width: 0.5 },
  });
}

function addArrow(slide, x, y, w, h, color = C.cyan, transparency = 0) {
  slide.addShape(SHAPE.rightArrow, {
    x, y, w, h,
    fill: { color, transparency },
    line: { color, transparency: 100 },
  });
}

function addPill(slide, text, x, y, w, color = C.cyan, opts = {}) {
  addRoundRect(slide, x, y, w, opts.h || 0.34, color, { transparency: opts.transparency ?? 84, line: color, lineTransparency: 25, lineWidth: 0.8 });
  addText(slide, text, x + 0.09, y + 0.02, w - 0.18, (opts.h || 0.34) - 0.04, { fontSize: opts.fontSize || 9.5, bold: true, color: opts.textColor || color, align: 'center', charSpacing: 0.4 });
}

function addMetric(slide, value, label, x, y, w, accent = C.cyan, foot = '') {
  addRoundRect(slide, x, y, w, 1.18, C.panel, { line: accent, lineTransparency: 48, lineWidth: 1, shadow: true });
  addText(slide, value, x + 0.16, y + 0.13, w - 0.32, 0.48, { fontSize: 28, bold: true, color: accent });
  addText(slide, label, x + 0.16, y + 0.64, w - 0.32, 0.27, { fontSize: 11.2, bold: true, color: C.ink });
  if (foot) addText(slide, foot, x + 0.16, y + 0.93, w - 0.32, 0.16, { fontSize: 8.3, color: C.muted });
}

function addCard(slide, title, body, x, y, w, h, accent = C.cyan, opts = {}) {
  addRoundRect(slide, x, y, w, h, opts.fill || C.panel, { line: accent, lineTransparency: opts.lineTransparency ?? 72, lineWidth: 1, shadow: opts.shadow ?? true });
  addRect(slide, x, y, 0.07, h, accent);
  addText(slide, title, x + 0.21, y + 0.17, w - 0.37, 0.31, { fontSize: opts.titleSize || 14, bold: true, color: C.ink });
  addText(slide, body, x + 0.21, y + 0.55, w - 0.37, h - 0.68, { fontSize: opts.bodySize || 10.4, color: opts.bodyColor || C.muted, valign: 'top', fit: 'shrink' });
}

function addImageContain(slide, imagePath, x, y, w, h, iw, ih, opts = {}) {
  const boxRatio = w / h;
  const imageRatio = iw / ih;
  let drawW = w;
  let drawH = h;
  let drawX = x;
  let drawY = y;
  if (imageRatio > boxRatio) {
    drawH = w / imageRatio;
    drawY = y + (h - drawH) / 2;
  } else {
    drawW = h * imageRatio;
    drawX = x + (w - drawW) / 2;
  }
  if (opts.frame !== false) addRoundRect(slide, x, y, w, h, opts.frameColor || C.panel, { line: opts.line || C.line, lineTransparency: opts.lineTransparency ?? 25, lineWidth: 1, shadow: opts.shadow ?? true });
  slide.addImage({
    path: imagePath,
    x: drawX, y: drawY, w: drawW, h: drawH,
    rounding: false,
    altText: opts.altText || 'Product interface screenshot',
  });
}

function addHeader(slide, section, title, subtitle = '') {
  addPill(slide, section.toUpperCase(), 0.55, 0.34, Math.max(1.2, section.length * 0.09 + 0.5), C.cyan, { fontSize: 8.5 });
  addText(slide, title, 0.55, 0.82, 12.15, 0.56, { fontFace: 'Aptos Display', fontSize: 28, bold: true, color: C.ink });
  if (subtitle) addText(slide, subtitle, 0.57, 1.45, 11.85, 0.32, { fontSize: 11.5, color: C.muted });
}

function addSource(slide, text) {
  addText(slide, text, 0.58, 7.14, 11.8, 0.16, { fontSize: 7.2, color: C.muted, italic: true });
}

function notes(slide, body) {
  slide.addNotes(body.trim());
}

// A reusable master keeps the deck consistent while leaving every meaningful object editable.
pptx.defineSlideMaster({
  title: 'GMORA_DARK',
  background: { color: C.bg },
  objects: [
    { line: { x: 0.55, y: 7.03, w: 12.23, h: 0, line: { color: C.darkLine, width: 0.7 } } },
    { text: { text: 'GMORA  •  GOVERNMENT SERVICES, MADE ACTIONABLE', options: { x: 0.58, y: 7.15, w: 4.7, h: 0.15, fontFace: 'Aptos', fontSize: 7.3, color: C.muted, margin: 0, charSpacing: 0.5 } } },
    { text: { text: 'AGENTRIX 2026  /  TECHNICAL PITCH', options: { x: 8.9, y: 7.15, w: 3.9, h: 0.15, fontFace: 'Aptos', fontSize: 7.3, color: C.muted, margin: 0, align: 'right', charSpacing: 0.5 } } },
  ],
  slideNumber: { x: 12.84, y: 7.13, w: 0.26, h: 0.18, color: C.cyan, fontSize: 8, margin: 0, align: 'right' },
});

// 1 — Cover
{
  const slide = pptx.addSlide('GMORA_DARK');
  addRect(slide, 0, 0, W, H, C.bg);
  addRect(slide, 7.5, 0, 5.83, 7.5, C.bg2);
  slide.addShape(SHAPE.arc, { x: 8.05, y: 0.45, w: 4.6, h: 4.6, adjustPoint: 0.2, rotate: 18, fill: { color: C.cyan, transparency: 100 }, line: { color: C.cyan, transparency: 75, width: 1.2 } });
  slide.addShape(SHAPE.arc, { x: 8.6, y: 1.0, w: 3.5, h: 3.5, adjustPoint: 0.2, rotate: 198, fill: { color: C.gold, transparency: 100 }, line: { color: C.gold, transparency: 78, width: 1.1 } });
  addImageContain(slide, ASSETS.logo, 9.25, 1.4, 2.35, 2.35, 1536, 1024, { frame: false, altText: 'Gmora emblem' });
  addText(slide, 'Gmora', 0.72, 0.74, 2.1, 0.4, { fontSize: 16, bold: true, color: C.gold, charSpacing: 1.8 });
  addPill(slide, 'AI-ASSISTED GOVERNMENT SERVICES', 0.72, 1.74, 3.2, C.cyan, { fontSize: 9 });
  addText(slide, 'Government services\nwithout the uncertainty.', 0.7, 2.25, 7.1, 1.5, { fontFace: 'Aptos Display', fontSize: 39, bold: true, color: C.ink, valign: 'top' });
  addText(slide, 'A technical system that turns a citizen question into a grounded answer, a clear checklist, and a next action.', 0.74, 4.08, 5.95, 0.73, { fontSize: 16, color: C.muted, valign: 'top' });
  addLine(slide, 0.75, 5.35, 6.2, 5.35, C.cyan, 1.2, 35);
  addText(slide, 'PROBLEM  →  EVIDENCE  →  ARCHITECTURE  →  PROOF', 0.75, 5.62, 5.85, 0.25, { fontSize: 9.4, bold: true, color: C.cyan, charSpacing: 0.9 });
  addText(slide, 'Competition final pitch  •  2026', 0.75, 6.35, 3.9, 0.25, { fontSize: 10, color: C.muted });
  notes(slide, `Open with the human problem, not the model names.\n\nA citizen should not need to understand government structure before they can access a service. Our core idea is simple: turn uncertainty into a verified next action.\n\nTechnical thesis: public-service AI must be more than a chat window. It needs evidence, guardrails, workflow state, identity, memory, and operational feedback. That is the system we built as a prototype.`);
}

// 2 — Problem
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '01 / Problem', 'The real problem is not lack of information.', 'It is fragmented action: citizens do not know what to do next, what to bring, or where the journey stands.');
  const stages = [
    ['01', 'Search', 'Scattered guidance'],
    ['02', 'Queue', 'Time and travel'],
    ['03', 'Paperwork', 'Missing requirements'],
    ['04', 'Repeat', 'No clear status'],
  ];
  stages.forEach((stage, i) => {
    const x = 0.62 + i * 2.98;
    addRoundRect(slide, x, 2.14, 2.45, 1.15, C.panel, { line: i === 0 ? C.pink : C.line, lineTransparency: 22, lineWidth: 1, shadow: true });
    addText(slide, stage[0], x + 0.16, 2.27, 0.42, 0.26, { fontSize: 10, bold: true, color: i === 0 ? C.pink : C.cyan });
    addText(slide, stage[1], x + 0.68, 2.24, 1.5, 0.3, { fontSize: 15, bold: true });
    addText(slide, stage[2], x + 0.68, 2.65, 1.55, 0.24, { fontSize: 10, color: C.muted });
    if (i < stages.length - 1) addArrow(slide, x + 2.57, 2.52, 0.28, 0.28, C.pink, 15);
  });
  addMetric(slide, '84.8%', 'reported long waits', 0.64, 4.15, 2.75, C.pink, '89 / 105 responses');
  addMetric(slide, '60.0%', 'reported complex processes', 3.58, 4.15, 2.75, C.gold, '63 / 105 responses');
  addMetric(slide, '59.0%', 'reported unclear requirements', 6.52, 4.15, 2.75, C.cyan, '62 / 105 responses');
  addCard(slide, 'The design implication', 'Information-only answers do not solve a service journey. The product must carry context forward: source → eligibility → documents → task → status.', 9.52, 4.15, 3.2, 1.65, C.green, { bodySize: 11 });
  addSource(slide, 'Early team survey, n=105. Self-selected and youth-heavy sample; directional validation, not a national estimate.');
  notes(slide, `Say: “The failure mode is not that citizens cannot search. It is that a search result does not become a completed government-service journey.”\n\nUse the four-stage strip to make the pain tangible. Every extra visit has a cost in time, travel, uncertainty, and staff attention.\n\nDo not call these national statistics. They are directional findings from 105 early respondents, and they validate our product focus.`);
}

// 3 — Survey evidence
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '02 / Evidence', 'The signal is strong enough to build—and honest enough to measure.', 'We used the survey to prioritize the journey, not to manufacture a market claim.');
  addRoundRect(slide, 0.62, 2.02, 7.35, 4.52, C.panel, { line: C.line, lineTransparency: 15, lineWidth: 1, shadow: true });
  addText(slide, 'Reported friction', 0.9, 2.28, 2.3, 0.28, { fontSize: 14, bold: true });
  slide.addChart(CHART.bar, [{
    name: 'Share of respondents',
    labels: ['Long waits', 'Complex process', 'Unclear requirements', 'Hard to reach offices', 'Long-distance travel'],
    values: [84.8, 60.0, 59.0, 44.8, 34.3],
  }], {
    x: 0.86, y: 2.72, w: 6.8, h: 3.25,
    catAxisLabelFontFace: 'Aptos', catAxisLabelFontSize: 10, catAxisLabelColor: C.muted,
    valAxisLabelFontFace: 'Aptos', valAxisLabelFontSize: 9, valAxisLabelColor: C.muted,
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 20,
    chartColors: [C.cyan], showLegend: false, showTitle: false, showValue: true,
    showCatName: false, showSerName: false, showValAxisTitle: false, showCatAxisTitle: false,
    valGridLine: { color: C.line, transparency: 35, width: 0.7 },
    catAxisLineColor: C.line, valAxisLineColor: C.line,
    showBorder: false, dataLabelColor: C.ink, dataLabelPosition: 'outEnd',
  });
  addMetric(slide, '4.20/5', 'usefulness of one platform', 8.3, 2.08, 2.1, C.green, '79 / 103 chose 4 or 5');
  addMetric(slide, '4.21/5', 'likelihood of official AI help', 10.62, 2.08, 2.1, C.gold, '84 / 105 chose 4 or 5');
  addCard(slide, 'What citizens asked for', 'Document guidance 61.9%\nAI assistance 57.1%\nChecklists + tracking 54.3%\nNotifications 42.9%', 8.3, 3.56, 4.42, 1.7, C.cyan, { bodySize: 11 });
  addCard(slide, 'What we can honestly claim', 'The sample validates the problem and feature direction. A controlled pilot must prove accuracy, time saved, and real adoption.', 8.3, 5.45, 4.42, 1.02, C.pink, { bodySize: 10 });
  addSource(slide, 'Source: AI-Powered Government Services Platform Survey export. Multi-select feature/difficulty percentages do not sum to 100%.');
  notes(slide, `Explain the methodological discipline. The survey is not a population study. It is an early product-validation instrument.\n\nThe important connection is: the strongest pain signals map directly to the features we built. Waiting and unclear requirements map to checklists, document guidance, status, and reminders. The 4.20 and 4.21 scores indicate the direction is worth piloting, not that the product is already proven at national scale.`);
}

// 4 — Solution and reach
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '03 / Solution', 'One access layer. One stateful journey.', 'Citizens can start in the channel they already use; the underlying service state remains connected.');
  const channels = [
    ['WEB', 'Chat + service workspace', C.cyan],
    ['MOBILE', 'Low-friction access', C.gold],
    ['TELEGRAM', 'Bot / webhook adapter', C.green],
    ['WHATSAPP', 'Cloud API adapter', C.pink],
  ];
  channels.forEach(([name, desc, color], i) => {
    const x = 0.62 + i * 3.1;
    addRoundRect(slide, x, 2.15, 2.68, 1.1, C.panel, { line: color, lineTransparency: 30, lineWidth: 1, shadow: true });
    addDot(slide, x + 0.22, 2.46, 0.28, color);
    addText(slide, name, x + 0.62, 2.31, 1.75, 0.25, { fontSize: 13, bold: true, color });
    addText(slide, desc, x + 0.62, 2.68, 1.86, 0.2, { fontSize: 9.7, color: C.muted });
    if (i < 3) addArrow(slide, x + 2.75, 2.52, 0.26, 0.26, C.cyan, 20);
  });
  addRoundRect(slide, 1.25, 3.85, 10.82, 1.72, C.panel2, { line: C.cyan, lineTransparency: 30, lineWidth: 1.2, shadow: true });
  addText(slide, 'Shared orchestration layer', 1.58, 4.12, 2.9, 0.27, { fontSize: 16, bold: true, color: C.cyan });
  const outputs = [
    ['Grounded answer', C.cyan],
    ['Document checklist', C.gold],
    ['Task + reminder', C.green],
    ['Status + feedback', C.pink],
  ];
  outputs.forEach(([label, color], i) => {
    const x = 1.6 + i * 2.45;
    addRoundRect(slide, x, 4.66, 2.15, 0.47, color, { transparency: 84, line: color, lineTransparency: 22, lineWidth: 0.8 });
    addText(slide, label, x + 0.08, 4.72, 1.99, 0.21, { fontSize: 10.4, bold: true, color, align: 'center' });
  });
  addText(slide, 'The channel changes. The citizen’s context, consent, and next action do not.', 2.2, 6.02, 8.8, 0.3, { fontSize: 15, bold: true, color: C.ink, align: 'center' });
  notes(slide, `The differentiator is not “we have four interfaces.” It is that the interfaces converge on one stateful journey.\n\nA citizen can ask in a browser or through a messaging adapter. The orchestration layer returns an answer plus the structured objects needed to act. That avoids rebuilding separate logic for every channel.\n\nFor the competition, describe Telegram and WhatsApp as connected adapters / prototype channels, and be explicit that live provider delivery is a deployment validation gate.`);
}

// 5 — Technical justification
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '04 / Technical case', 'Why this cannot be “just a chatbot”.', 'Government service AI needs deterministic boundaries around probabilistic intelligence.');
  const rows = [
    ['Procedures change', 'Retrieval + provenance', 'Answer points to current official material'],
    ['Requests have different intents', 'Guardrail + router + agents', 'A service query becomes the right workflow'],
    ['Citizens need to act', 'Structured response blocks', 'Checklist, task, reminder, and status are machine-readable'],
    ['Personal context is sensitive', 'Consent-aware memory', 'Useful continuity without unsafe raw-PII accumulation'],
    ['Institutions need feedback', 'Durable events + aggregates', 'Measure friction without ranking individual citizens'],
  ];
  const x0 = 0.62; const y0 = 2.08; const widths = [3.0, 3.15, 6.0];
  ['REAL NEED', 'TECHNICAL DECISION', 'CITIZEN / INSTITUTIONAL VALUE'].forEach((head, i) => {
    addText(slide, head, x0 + widths.slice(0, i).reduce((a, b) => a + b, 0) + 0.12, y0, widths[i] - 0.2, 0.25, { fontSize: 9, bold: true, color: C.cyan, charSpacing: 0.65 });
  });
  addLine(slide, x0, y0 + 0.39, 12.72, y0 + 0.39, C.cyan, 1, 35);
  rows.forEach((row, r) => {
    const y = 2.65 + r * 0.7;
    if (r % 2 === 0) addRect(slide, x0, y - 0.08, 12.1, 0.58, C.panel, { transparency: 12 });
    addText(slide, row[0], x0 + 0.12, y, widths[0] - 0.22, 0.33, { fontSize: 11.2, bold: true, color: C.ink });
    addText(slide, row[1], x0 + widths[0] + 0.12, y, widths[1] - 0.22, 0.33, { fontSize: 11.2, bold: true, color: r === 1 ? C.gold : C.cyan });
    addText(slide, row[2], x0 + widths[0] + widths[1] + 0.12, y, widths[2] - 0.25, 0.33, { fontSize: 10.8, color: C.muted });
  });
  addRoundRect(slide, 0.62, 6.28, 12.1, 0.5, C.cyan, { transparency: 88, line: C.cyan, lineTransparency: 20, lineWidth: 1 });
  addText(slide, 'Architecture principle: keep the model flexible; keep evidence, state, permissions, and delivery truth enforceable.', 0.86, 6.41, 11.62, 0.22, { fontSize: 12.5, bold: true, color: C.cyan, align: 'center' });
  notes(slide, `This is the core technical justification. A normal chatbot optimizes for fluent text. A public-service system must optimize for safe completion of a procedure.\n\nWalk row by row: retrieval handles changing rules; routing handles different intents; structured blocks bridge language to action; memory is consent-aware; durable events give administrators aggregate evidence.\n\nThis is why the architecture is stronger: each model capability is wrapped in a control and connected to a measurable outcome.`);
}

// 6 — Architecture
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '05 / Architecture', 'A layered system that fails safely and improves continuously.', 'The model is one component inside a controlled pipeline—not the source of truth.');
  const layers = [
    { y: 2.05, label: 'CHANNELS', items: ['Web', 'Mobile', 'Telegram', 'WhatsApp'], colors: [C.cyan, C.gold, C.green, C.pink] },
    { y: 2.95, label: 'CONTROL', items: ['Auth / RBAC', 'Guardrails', 'Intent router'], colors: [C.cyan2, C.cyan2, C.cyan2] },
    { y: 3.85, label: 'INTELLIGENCE', items: ['Official KB + Qdrant', 'Citizen memory', 'Model provider / fallback'], colors: [C.gold, C.green, C.pink] },
    { y: 4.75, label: 'ACTION', items: ['Answer blocks', 'Tasks + reminders', 'Status + feedback'], colors: [C.cyan, C.gold, C.green] },
    { y: 5.65, label: 'TRUTH', items: ['Outbox delivery state', 'Durable analytics', 'Audit + retention'], colors: [C.pink, C.cyan, C.gold] },
  ];
  layers.forEach((layer, li) => {
    addText(slide, layer.label, 0.65, layer.y + 0.17, 1.2, 0.22, { fontSize: 8.5, bold: true, color: C.muted, charSpacing: 0.75 });
    const startX = 2.1;
    layer.items.forEach((item, i) => {
      const x = startX + i * 3.32;
      const w = li === 3 ? 2.75 : 2.75;
      addRoundRect(slide, x, layer.y, w, 0.57, C.panel, { line: layer.colors[i], lineTransparency: 35, lineWidth: 1 });
      addDot(slide, x + 0.18, layer.y + 0.19, 0.16, layer.colors[i]);
      addText(slide, item, x + 0.46, layer.y + 0.16, w - 0.58, 0.23, { fontSize: 10.4, bold: true, color: C.ink });
    });
    if (li < layers.length - 1) addLine(slide, 1.82, layer.y + 0.67, 12.0, layer.y + 0.67, C.line, 0.6, 35, 'dash');
  });
  addText(slide, 'Every layer has a reason to exist—and a failure mode we can observe.', 2.25, 6.45, 8.8, 0.26, { fontSize: 13.2, bold: true, color: C.cyan, align: 'center' });
  notes(slide, `Use the architecture as a confidence slide. Start at the top and follow one citizen request downward.\n\nIdentity and guardrails determine what can be answered. Retrieval supplies the evidence. Memory adds only consented continuity. The model synthesizes. Structured blocks create action. The outbox and event layers record what actually happened.\n\nThe model can be swapped or degraded; the surrounding safety and state model remains. This reduces vendor lock-in and makes quality measurable.`);
}

// 7 — Intelligence flow
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '06 / Intelligence', 'Grounded intelligence, not confident invention.', 'The system can abstain, cite, localize, and route a citizen toward a verified action.');
  const steps = [
    ['1', 'Guardrail', 'Reject unsafe or out-of-scope requests', C.pink],
    ['2', 'Route', 'Choose service, document, memory, or status path', C.gold],
    ['3', 'Retrieve', 'Search official knowledge with language + service filters', C.cyan],
    ['4', 'Synthesize', 'Compose answer with provenance and structured blocks', C.green],
    ['5', 'Verify', 'Apply quality checks, fallback, and safe refusal', C.cyan2],
  ];
  steps.forEach(([num, title, body, color], i) => {
    const x = 0.62 + i * 2.54;
    addRoundRect(slide, x, 2.22, 2.2, 2.12, C.panel, { line: color, lineTransparency: 28, lineWidth: 1, shadow: true });
    addDot(slide, x + 0.18, 2.42, 0.36, color);
    addText(slide, num, x + 0.18, 2.46, 0.36, 0.18, { fontSize: 10, bold: true, color: C.bg, align: 'center' });
    addText(slide, title, x + 0.18, 2.95, 1.82, 0.28, { fontSize: 14, bold: true, color });
    addText(slide, body, x + 0.18, 3.39, 1.82, 0.66, { fontSize: 10.1, color: C.muted, valign: 'top' });
    if (i < steps.length - 1) addArrow(slide, x + 2.25, 3.08, 0.23, 0.23, color, 22);
  });
  addRoundRect(slide, 1.1, 4.9, 11.1, 1.12, C.panel2, { line: C.cyan, lineTransparency: 38, lineWidth: 1 });
  addText(slide, 'Evidence contract', 1.42, 5.16, 1.8, 0.25, { fontSize: 14, bold: true, color: C.cyan });
  addText(slide, 'Answer = plain-language guidance  +  source context  +  next action  +  uncertainty when evidence is insufficient', 3.38, 5.1, 8.2, 0.36, { fontSize: 13.2, color: C.ink, bold: true, align: 'center' });
  addText(slide, 'Provider routing can compare Gemini with compatible fallback routes; it never replaces retrieval, guardrails, or verification.', 1.4, 6.34, 10.6, 0.24, { fontSize: 9.6, color: C.muted, align: 'center' });
  notes(slide, `The word “AI” should not be the claim. The claim is controlled usefulness.\n\nA grounded answer is allowed to say “I do not have enough evidence.” This is essential for public services. The retrieval layer can apply service, district, language, freshness, and source metadata. The model is responsible for synthesis, not for inventing policy.\n\nOptional model routing—Gemini or an OpenAI-compatible provider—becomes a measurable quality/latency comparison, not a dependency that owns the product.`);
}

// 8 — Workflow / action
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '07 / Citizen journey', 'An answer becomes a completed action.', 'The value is in the handoff from conversation to a durable, inspectable workflow.');
  const flow = [
    ['Ask', '“How do I renew my passport?”', C.cyan],
    ['Understand', 'Eligibility + official source context', C.gold],
    ['Prepare', 'Documents + checklist', C.green],
    ['Remember', 'Task, reminder, and consented context', C.pink],
    ['Complete', 'Status, feedback, and next step', C.cyan2],
  ];
  flow.forEach(([title, body, color], i) => {
    const x = 0.62 + i * 2.54;
    addRoundRect(slide, x, 2.18, 2.18, 1.53, color, { transparency: 86, line: color, lineTransparency: 25, lineWidth: 1 });
    addText(slide, title, x + 0.18, 2.43, 1.82, 0.25, { fontSize: 15, bold: true, color });
    addText(slide, body, x + 0.18, 2.86, 1.82, 0.53, { fontSize: 10.2, color: C.ink, valign: 'top' });
    if (i < flow.length - 1) addArrow(slide, x + 2.25, 2.83, 0.22, 0.22, C.cyan, 25);
  });
  addCard(slide, 'Why structured objects matter', 'A paragraph disappears into the chat history. A task has an owner, due date, completion state, reminder preference, and audit trail. That is how the system helps a citizen finish—not just read.', 0.62, 4.35, 5.8, 1.45, C.green, { bodySize: 11 });
  addCard(slide, 'What institutions gain', 'Aggregate demand, bottlenecks, feedback, delivery status, and unresolved questions. Admin insight should improve the service—not publicly rank individual officers.', 6.75, 4.35, 5.97, 1.45, C.gold, { bodySize: 11 });
  addText(slide, 'The unit of value is one less uncertain step.', 2.6, 6.29, 8.1, 0.34, { fontSize: 18, bold: true, color: C.cyan, align: 'center' });
  notes(slide, `This is the demo narrative. Ask a service question; show the official-source context; open the checklist; add a task; then show status or feedback.\n\nExplain why the system has durable task and notification endpoints. They are not cosmetic UI. They turn an ephemeral model response into a service journey that can be resumed, measured, and governed.`);
}

// 9 — Product proof screenshots
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '08 / Product proof', 'The prototype already has a citizen-facing surface.', 'The interface is designed around the journey: understand, prepare, act.');
  addImageContain(slide, ASSETS.citizen, 0.62, 2.08, 3.92, 3.8, 1440, 1000, { altText: 'Citizen home interface showing government service assistant' });
  addImageContain(slide, ASSETS.services, 4.72, 2.08, 3.92, 3.8, 1440, 857, { altText: 'Services checklist interface' });
  addImageContain(slide, ASSETS.documents, 8.82, 2.08, 3.9, 3.8, 1440, 857, { altText: 'Documents guidance interface' });
  addPill(slide, 'ASK', 0.92, 6.15, 0.72, C.cyan, { fontSize: 8.5 });
  addPill(slide, 'PREPARE', 5.02, 6.15, 1.05, C.gold, { fontSize: 8.5 });
  addPill(slide, 'ACT', 9.12, 6.15, 0.72, C.green, { fontSize: 8.5 });
  addText(slide, 'Real UI captures from the project prototype; no synthetic screen mockups in this proof slide.', 3.0, 6.52, 7.35, 0.2, { fontSize: 9.2, color: C.muted, align: 'center' });
  notes(slide, `Use this slide for visual credibility. Keep each capture full enough to read; do not linger on every control.\n\nNarrate the progression: citizen home for the question, service checklist for the workflow, document guidance for preparation. The system is useful even before live government API integrations exist because it can reduce uncertainty and prepare the citizen correctly.\n\nBe honest: official application tracking is still a workflow prototype until government systems provide production integrations.`);
}

// 10 — Admin analytics
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '09 / Institutional value', 'Administrators see where journeys stall.', 'Analytics is designed for service improvement: aggregate demand, latency, feedback, and delivery truth.');
  addImageContain(slide, ASSETS.admin, 0.62, 2.0, 7.12, 4.55, 1440, 857, { altText: 'Administrative analytics dashboard with filters and service metrics' });
  // Keep the real analytics evidence while masking the legacy product label embedded in the source capture.
  addRect(slide, 1.27, 2.18, 1.82, 0.34, 'F7F1E7', { lineTransparency: 100 });
  addText(slide, 'Admin analytics', 1.33, 2.22, 1.7, 0.2, { fontSize: 11.5, bold: true, color: '2B2420' });
  addMetric(slide, '500', 'demo chat turns', 8.18, 2.08, 2.1, C.cyan, 'seeded demo mode');
  addMetric(slide, '82%', 'grounded responses', 10.5, 2.08, 2.1, C.green, 'demo metric; pilot threshold next');
  addCard(slide, 'Decision questions', 'Which services create repeated questions?\nWhere does a journey stall?\nWhich sources need updating?\nAre notifications accepted, delivered, or merely attempted?', 8.18, 3.55, 4.42, 1.7, C.gold, { bodySize: 10.8 });
  addCard(slide, 'Governance boundary', 'Aggregate service intelligence is useful. Individual-citizen memory and officer-level data require role scope, audit, purpose, retention, and consent.', 8.18, 5.45, 4.42, 1.03, C.pink, { bodySize: 10 });
  addSource(slide, 'Dashboard image is project prototype evidence. Visible metrics are demo-seeded and must not be presented as government performance claims.');
  notes(slide, `This is the institutional value slide. Explain that analytics is not surveillance or a leaderboard. It is a feedback system for improving service journeys.\n\nPoint to filters and exports if demonstrating live. Emphasize that notification state must distinguish provider-accepted from delivered, and that multi-instance telemetry must be durable before production claims.\n\nIf asked whether 82% is real: say clearly that the visible dashboard is demo-seeded. The prototype has the shape of the analytics contract; a controlled pilot will define and publish operational thresholds.`);
}

// 11 — Responsible engineering
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '10 / Responsible engineering', 'Trust is an engineering feature.', 'A public-facing AI system must make identity, privacy, uncertainty, and failure visible.');
  const cards = [
    ['Identity', 'Keycloak / OIDC seam, RBAC, owner-scoped resources, guest-to-account linking as a release gate', C.cyan],
    ['Privacy', 'Consent-aware memory, PII minimization, masked analytics, retention and delete/export controls', C.green],
    ['Reliability', 'Provider fallback, deterministic local mode, readiness checks, rate limits, idempotent webhooks', C.gold],
    ['Truthful delivery', 'Outbox state separates attempted, provider-accepted, delivered, read, failed, and retrying', C.pink],
    ['Language safety', 'Sinhala/Tamil/English routing, voice confidence gates, held-out STT benchmark before accuracy claims', C.cyan2],
    ['Operational learning', 'Durable event taxonomy, lineage, feedback loop, freshness and citation-quality metrics', C.gold],
  ];
  cards.forEach(([title, body, color], i) => {
    const col = i % 3;
    const row = Math.floor(i / 3);
    addCard(slide, title, body, 0.62 + col * 4.1, 2.1 + row * 1.92, 3.8, 1.45, color, { bodySize: 10.2 });
  });
  addRoundRect(slide, 1.25, 6.35, 10.8, 0.36, C.panel2, { line: C.cyan, lineTransparency: 55, lineWidth: 0.8 });
  addText(slide, 'We are building a prototype that knows what it has not yet proven.', 1.45, 6.43, 10.4, 0.18, { fontSize: 11.3, bold: true, color: C.cyan, align: 'center' });
  notes(slide, `This slide answers the panel’s “what happens when it is wrong?” question before they ask it.\n\nThe technical background is stronger when it includes explicit boundaries. We do not hide the remaining gates: real held-out Sinhala STT, provider delivery validation, browser/mobile E2E, production staff identity, and official application integrations.\n\nThe pitch should frame these as a responsible rollout sequence, not as evidence that the prototype has already reached production certification.`);
}

// 12 — Differentiation / proof
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '11 / Differentiation', 'The advantage is system fit—not a bigger model claim.', 'A fluent chatbot can answer. This platform is designed to help a citizen complete a governed service journey.');
  const tableRows = [
    [
      { text: 'Capability', options: { bold: true, color: C.cyan, fill: C.panel2 } },
      { text: 'Generic chatbot', options: { bold: true, color: C.muted, fill: C.panel2 } },
      { text: 'Gmora prototype', options: { bold: true, color: C.cyan, fill: C.panel2 } },
    ],
    ['Evidence', 'May rely on model memory', 'Retrieval + source context + freshness gate'],
    ['Action', 'Conversation ends at text', 'Checklist, tasks, reminders, status, feedback'],
    ['Continuity', 'Stateless or app-specific', 'Consent-aware citizen memory and sessions'],
    ['Reach', 'One interface', 'Web, mobile, Telegram, WhatsApp adapters'],
    ['Operations', 'Usage counters', 'Durable events, filters, delivery truth, exports'],
    ['Failure', 'Silent confident answer', 'Fallback, abstention, verification, audit path'],
  ];
  slide.addTable(tableRows, {
    x: 0.7, y: 2.1, w: 11.95, h: 3.7,
    colW: [1.85, 3.7, 6.4], rowH: [0.52, 0.55, 0.55, 0.55, 0.55, 0.55, 0.55],
    border: { type: 'solid', color: C.line, pt: 0.7 },
    fill: C.panel, color: C.ink, fontFace: 'Aptos', fontSize: 11,
    margin: 0.12, valign: 'mid', breakLine: false,
    autoFit: false,
  });
  addText(slide, 'That is the technical story: intelligence is useful only when it is grounded, actionable, persistent, and observable.', 1.45, 6.22, 10.4, 0.36, { fontSize: 15, bold: true, color: C.cyan, align: 'center' });
  notes(slide, `Avoid claiming that our team is universally better than every other finalist. Make the defensible claim: our architecture is better aligned with the government-service problem.\n\nThe comparison is deliberately about system properties: evidence, action, continuity, reach, operations, and failure. A model benchmark alone cannot prove those properties.\n\nIf asked what is already verified, cite the project’s test and audit evidence carefully: backend tests, web build, mobile TypeScript, local Compose / Keycloak / Qdrant health checks, and connected prototype flows. Then name the remaining proof gates.`);
}

// 13 — Adoption and measurement
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, '12 / Adoption', 'Free for citizens. Funded by the value created for institutions.', 'A realistic pilot can prove the economics before a national rollout.');
  addCard(slide, 'Pilot customer', 'A ministry, provincial council, municipal authority, or public institution with a high-volume citizen service.', 0.62, 2.1, 3.75, 1.55, C.cyan, { bodySize: 10.8 });
  addCard(slide, 'Adoption model', 'Implementation + training, then annual platform / support / hosting subscription. Citizens access the service without a paywall.', 4.79, 2.1, 3.75, 1.55, C.gold, { bodySize: 10.8 });
  addCard(slide, 'Scale path', 'One service → one institution → cross-department service catalogue → provincial and national interoperability.', 8.96, 2.1, 3.75, 1.55, C.green, { bodySize: 10.8 });
  addText(slide, 'Pilot scorecard', 0.65, 4.25, 2.1, 0.3, { fontSize: 15, bold: true, color: C.ink });
  const measures = [
    ['Time to first correct action', 'Does guidance reduce avoidable uncertainty?'],
    ['Checklist completion', 'Do citizens arrive prepared?'],
    ['Grounded answer rate', 'Can each answer show evidence or abstain?'],
    ['Notification delivery truth', 'Was the message accepted, delivered, read, or failed?'],
    ['Satisfaction + unresolved intents', 'What needs source or process improvement?'],
  ];
  measures.forEach(([a, b], i) => {
    const y = 4.78 + i * 0.38;
    addDot(slide, 0.72, y + 0.08, 0.12, [C.cyan, C.gold, C.green, C.pink, C.cyan2][i]);
    addText(slide, a, 0.98, y, 3.5, 0.22, { fontSize: 10.2, bold: true, color: C.ink });
    addText(slide, b, 4.62, y, 7.8, 0.22, { fontSize: 10.2, color: C.muted });
  });
  addRoundRect(slide, 9.35, 5.95, 3.15, 0.82, C.cyan, { transparency: 86, line: C.cyan, lineTransparency: 20, lineWidth: 1 });
  addText(slide, 'Prove impact\nwith a baseline.', 9.65, 6.12, 2.55, 0.42, { fontSize: 15, bold: true, color: C.cyan, align: 'center' });
  notes(slide, `The commercial question is “who pays?” The answer is institutions, because they gain operational visibility and reduced avoidable workload. Citizens should not be the payer for basic access.\n\nDo not invent a market-size number in the final pitch. Present the licensing idea as a pilot adoption model.\n\nThe scorecard is what turns a good demo into a credible program: define a baseline, run a bounded pilot, and report outcomes with the caveats.`);
}

// 14 — Close
{
  const slide = pptx.addSlide('GMORA_DARK');
  addRect(slide, 0, 0, W, H, C.bg);
  addRect(slide, 8.2, 0, 5.13, H, C.bg2);
  addText(slide, 'The next step\nis not another answer.', 0.75, 1.2, 6.8, 1.25, { fontFace: 'Aptos Display', fontSize: 35, bold: true, color: C.ink, valign: 'top' });
  addText(slide, 'It is a completed citizen journey—grounded in evidence, protected by design, and visible to the institution responsible for improving it.', 0.78, 3.05, 6.2, 0.95, { fontSize: 16, color: C.muted, valign: 'top' });
  addLine(slide, 0.8, 4.45, 6.1, 4.45, C.cyan, 1.3, 28);
  addText(slide, 'One question → one clear next action.', 0.8, 4.82, 5.9, 0.38, { fontSize: 20, bold: true, color: C.cyan });
  addText(slide, 'Gmora  •  Agentrix 2026', 0.8, 6.32, 3.4, 0.25, { fontSize: 11, color: C.gold, bold: true, charSpacing: 0.8 });
  addImageContain(slide, ASSETS.logo, 9.03, 1.42, 3.1, 3.1, 1536, 1024, { frame: false, altText: 'Gmora emblem' });
  addPill(slide, 'QUESTIONS', 9.6, 5.32, 1.85, C.gold, { fontSize: 10 });
  addText(slide, 'Thank you.', 9.55, 5.86, 2.05, 0.45, { fontSize: 23, bold: true, color: C.ink, align: 'center' });
  notes(slide, `Close with the mission and stop.\n\nInvite questions calmly. Listen to the full question, pause, answer the decision behind it, and distinguish verified prototype behavior from the next production gate.\n\nAnchor answer: one question should lead to one clear next action.`);
}

// Appendix A — Q&A defense matrix
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, 'Appendix / Q&A', 'Defensible answers for the panel.', 'Use these as prompts, not as a script.');
  const rows = [
    ['What if the AI is wrong?', 'Retrieval, source context, verification, confidence gates, safe abstention, and a feedback path. It is not allowed to be the final policy authority.'],
    ['Why use AI at all?', 'Because citizens ask in natural language and procedures cross documents. AI provides the interface; rules, sources, and workflows provide control.'],
    ['How do you protect privacy?', 'Keycloak / RBAC, owner-scoped records, consent-aware memory, minimised PII, masked analytics, retention, audit, and delete/export controls.'],
    ['Will it connect to every government system?', 'Not immediately. The prototype proves the orchestration and workflow seam; official API integrations are the bounded rollout phase.'],
    ['How do you prove impact?', 'Baseline a selected service, measure time to correct action, checklist completion, unresolved intents, delivery truth, and satisfaction.'],
    ['Why will institutions adopt it?', 'They gain a shared access layer, lower avoidable support load, clearer demand signals, and measurable process feedback while citizens use it free.'],
  ];
  slide.addTable(rows, {
    x: 0.68, y: 2.04, w: 11.98, h: 4.45,
    colW: [2.65, 9.33], rowH: [0.72, 0.72, 0.72, 0.72, 0.72, 0.72],
    border: { type: 'solid', color: C.line, pt: 0.7 },
    fill: C.panel, color: C.ink, fontFace: 'Aptos', fontSize: 10.5,
    margin: 0.13, valign: 'mid', autoFit: false,
  });
  notes(slide, `Q&A conduct: listen fully; answer the underlying concern; use one concrete technical mechanism and one measurable outcome; state limitations without becoming defensive.\n\nFor any question about production readiness, use the phrase: “The prototype demonstrates the seam; the pilot gate proves it under real operational conditions.”`);
}

// Appendix B — Technical proof ledger
{
  const slide = pptx.addSlide('GMORA_DARK');
  addHeader(slide, 'Appendix / Proof', 'What is verified, and what remains a release gate.', 'Credibility comes from separating evidence from ambition.');
  const rows = [
    ['Verified in prototype', 'FastAPI endpoint surface, agent pipeline, web UI, mobile auth seam, local Compose services, Keycloak discovery, Qdrant health, task / notification / analytics contracts'],
    ['Validated locally', 'Backend tests, web production build, mobile TypeScript, live guest checklist/task flow, admin filters/export, readiness checks'],
    ['Next proof gate', 'Held-out Sinhala/Tamil/English STT benchmark, browser/native E2E, real provider acceptance, production staff Keycloak, durable multi-instance telemetry'],
    ['Not claimed today', 'National impact, production-certified STT, live government application tracking, national market size, or provider delivery beyond accepted/sandbox state'],
  ];
  slide.addTable(rows, {
    x: 0.68, y: 2.08, w: 11.98, h: 3.45,
    colW: [2.65, 9.33], rowH: [0.82, 0.82, 0.82, 0.82],
    border: { type: 'solid', color: C.line, pt: 0.7 },
    fill: C.panel, color: C.ink, fontFace: 'Aptos', fontSize: 10.8,
    margin: 0.14, valign: 'mid', autoFit: false,
  });
  addRoundRect(slide, 1.05, 5.98, 11.2, 0.56, C.gold, { transparency: 87, line: C.gold, lineTransparency: 18, lineWidth: 1 });
  addText(slide, 'The pitch is strongest when the demo is ambitious—and the claims are exact.', 1.3, 6.14, 10.7, 0.22, { fontSize: 13, bold: true, color: C.gold, align: 'center' });
  notes(slide, `Keep this appendix available if a judge presses on readiness. It protects the team from overclaiming while showing that there is a disciplined engineering path to production.\n\nThe most important line is “not claimed today.” A responsible prototype is more persuasive than an inflated production claim.`);
}

await pptx.writeFile({ fileName: OUT, compression: true });
console.log(`Generated ${OUT}`);
