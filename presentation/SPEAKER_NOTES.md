# Gmora technical pitch — speaker notes

The generated deck is `Gmora_Technical_Pitch.pptx`. It contains editable native PowerPoint text, shapes, charts, tables, images, a slide master, and speaker notes. The deck is designed for a 4–5 minute competition pitch plus an appendix for questions.

## Technical thesis

The defensible technical argument is not that Gmora uses a larger model. It is that a public-service assistant needs controls around probabilistic intelligence:

1. Retrieval and provenance address changing government procedures.
2. Guardrails and routing map different citizen intents to the right bounded workflow.
3. Structured response blocks convert language into checklists, tasks, reminders, status, and feedback.
4. Consent-aware memory provides continuity without treating raw personal data as training material.
5. Keycloak/OIDC and RBAC give identity and permission boundaries.
6. Durable event and outbox contracts distinguish attempted, provider-accepted, delivered, read, failed, and retrying states.
7. Aggregate analytics helps institutions improve services without turning the dashboard into a public officer leaderboard.
8. Provider routing and deterministic fallbacks make model choice replaceable and measurable.

## 5-minute speaking path

- 0:00–0:25 — Cover: one citizen question should lead to one clear next action.
- 0:25–0:55 — Problem: the pain is fragmented action, not simply lack of information.
- 0:55–1:20 — Evidence: survey signals, with the sample caveat.
- 1:20–1:50 — Solution and reach: one orchestration path across web, mobile, Telegram, and WhatsApp adapters.
- 1:50–2:30 — Technical case: why a chatbot alone is insufficient.
- 2:30–3:05 — Architecture: control, retrieval, action, truth.
- 3:05–3:35 — Citizen journey and real interface proof.
- 3:35–4:05 — Institutional analytics and responsible engineering.
- 4:05–4:35 — Adoption model and pilot scorecard.
- 4:35–5:00 — Close: one question → one clear next action.

## Q&A discipline

Listen to the whole question, pause, answer the underlying concern, give one mechanism, one measurable outcome, and one limitation if relevant. Use “prototype evidence” and “pilot gate” precisely.

### If asked: “What if the AI is wrong?”

“The model is not the source of policy. Retrieval supplies source context, guardrails and verification can abstain, and the user receives uncertainty when evidence is insufficient. We will measure grounded-answer and correction rates in a bounded pilot.”

### If asked: “Why AI?”

“Citizens do not begin with department names or document IDs; they begin with natural-language questions. AI reduces the interface burden. Sources, permissions, workflows, and audit trails constrain what the AI can do.”

### If asked: “How is this different from a chatbot?”

“A chatbot returns text. Our system returns an evidence-backed answer plus structured objects that carry a citizen through a service: checklist, task, reminder, status, and feedback.”

### If asked: “Is the application tracker live?”

“The workflow and status seam are demonstrated in the prototype. Official government system integrations are the next rollout gate; we do not claim live tracking where an official API is not connected.”

### If asked: “Is Sinhala voice solved?”

“The pipeline has safety gates and fallbacks, but a representative held-out benchmark is still required before we claim production-level Sinhala STT accuracy. That benchmark is part of the release gate.”

### If asked: “Who pays?”

“Citizens use the access layer free. A ministry, local authority, or public institution funds implementation, support, hosting, and service-specific rollout because it receives process intelligence and lower avoidable support load.”

### If asked: “Can you prove impact?”

“Yes, through a bounded pilot with a baseline: time to first correct action, checklist completion, unresolved intents, notification delivery truth, and satisfaction. The survey validates the direction; it does not prove impact by itself.”

## Claims to avoid

- Do not call the survey nationally representative; it is self-selected and youth-heavy.
- Do not present the midpoint estimate of office-time ranges as a measured national average.
- Do not present demo-seeded analytics as government performance.
- Do not claim live WhatsApp/Telegram delivery beyond the provider-accepted/sandbox state unless live delivery was validated.
- Do not claim production-certified Sinhala STT without the held-out benchmark.
- Do not claim official application tracking without an official integration.
- Do not claim a precise market size without a defensible external source.
