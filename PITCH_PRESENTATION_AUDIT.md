# Presentation readiness audit

Audit date: 2026-07-30

## Rule-by-rule coverage

| Presentation rule | Evidence in the project/pitch | Current status |
| --- | --- | --- |
| Problem resolution | Survey-backed friction: waiting, unclear requirements, complex processes, travel, and missing status updates. The product response is official guidance → checklist → tasks/reminders → status/feedback. | Covered |
| Reach to target users | Web and mobile surfaces; Sinhala, Tamil, English and voice hooks; Telegram/WhatsApp adapters are connected to the same orchestration path. | Covered as prototype; live provider delivery must be labelled sandbox/next gate |
| Technical justification | Retrieval with provenance, guardrails, structured service workflows, consent-aware memory, notifications/tasks, Keycloak/OIDC seam, Qdrant, and admin event analytics. Each technology is tied to a citizen or institutional need. | Covered |
| Cohesive narrative | Problem → evidence → citizen journey → institutional value → responsible architecture → funding/adoption → measurement → scale. | Covered |
| Q&A conduct | `Gmora_Pitch/research_and_judge_notes.md` contains answers for payer, hallucination, privacy, differentiation, proof, and limitations. | Covered |

## Evidence to say on stage

Use the full source and caveats in [`PITCH_SURVEY_INSIGHTS.md`](./PITCH_SURVEY_INSIGHTS.md).
The safest short version is:

> In our early survey of 105 respondents, 84.8% reported long waiting times,
> 60.0% reported complex processes, and 59.0% reported unclear requirements.
> 80.0% rated their likelihood of using an official AI-assisted platform at 4
> or 5 out of 5. This is directional validation, not a national estimate.

Do not claim a national average queue time, a measured reduction in waiting, or
that 80% of all Sri Lankan citizens want AI. The sample is self-selected and
74.3% of respondents are aged 18–24.

## Recommended live demo sequence (3–4 minutes)

1. Start at the citizen chat screen. Ask: “How do I renew my passport, and what
   should I take?”
2. Show the structured answer and official-source context.
3. Open **Services**, show required documents, eligibility, journey steps, and
   office routing; click **Add to my tasks**.
4. Open **Action Center**, complete one task, and show the persistent citizen
   journey.
5. Open **Documents**, show form-field guidance and the document-check upload
   surface. Do not upload real identity documents during judging.
6. Open `/admin`, sign in with the provisioned staff/Keycloak route, show the
   filtered analytics dashboard and CSV export. Explain that the visible demo
   seed is labelled demo data and is not a government performance claim.
7. Close with the same citizen question delivered through the connected channel
   adapter, only if the provider sandbox is reachable; otherwise show the
   webhook contract and label it as sandbox-ready.

## Technical explanation in plain language

- **Why retrieval?** Government procedures change; the answer must point back to
  source material rather than rely on model memory.
- **Why agents?** Different requests need different workflows: service guidance,
  document help, routing, memory recall, or a safe refusal.
- **Why structured blocks?** A citizen can act on a checklist or reminder; a
  paragraph alone does not complete a journey.
- **Why analytics?** Institutions need aggregate evidence about where journeys
  stall, not a public ranking of individual officers.
- **Why AgentRouter?** It provides a configurable OpenAI-compatible model route
  for a controlled quality/latency comparison. It does not replace retrieval,
  guardrails, verification, privacy controls, or analytics.

## Claims that must remain qualified

- “Prototype/demo-ready,” not production-certified.
- Sinhala STT quality remains a benchmark gate until the held-out evaluation is
  populated and published.
- Application tracking is a workflow prototype until official government APIs
  are connected.
- WhatsApp is Cloud API sandbox/prototype until Meta test-number delivery is
  live-validated.
- Survey results are early validation, not national statistics.
- The licensing opportunity is a planning scenario, not a researched market size.
