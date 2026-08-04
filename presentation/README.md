# Gmora technical pitch deck

This directory contains a self-contained PptxGenJS presentation generator for the Agentrix 2026 final pitch.

## Generate

```bash
cd presentation
npm install
npm run generate
```

The output is `presentation/Gmora_Technical_Pitch.pptx`.

The generator uses native PowerPoint objects rather than a screenshot-only export:

- editable text, shapes, lines, arrows, and cards;
- a native survey bar chart;
- editable comparison and Q&A tables;
- a reusable slide master and slide numbers;
- real project UI screenshots with contained sizing;
- speaker notes on every slide;
- a technical proof appendix that separates verified prototype behavior from remaining release gates.

The source narrative is grounded in [`PITCH_PRESENTATION_AUDIT.md`](../PITCH_PRESENTATION_AUDIT.md), [`PITCH_SURVEY_INSIGHTS.md`](../PITCH_SURVEY_INSIGHTS.md), and the project’s audit / transformation documents. Survey figures are directional evidence from the team’s early sample, not national claims.
