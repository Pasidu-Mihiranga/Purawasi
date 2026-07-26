export interface Source {
  source: string;
  source_url?: string;
  section_title?: string;
  service?: string;
  score?: number;
}

export interface Stage {
  stage: string;
  status: string;
  detail?: string;
}

export interface RouteInfo {
  kind: string; // cag | direct | rag | web | community | service | document | guardrail_out
  label: string;
}

/** Per-stage latency in milliseconds (e.g. { decision, recall, retrieval, synth, verify, save, total }). */
export type Timings = Record<string, number>;

export interface Block {
  kind:
    | "checklist"
    | "journey"
    | "office"
    | "doc_report"
    | "table"
    | "schedule"
    | "flow"
    | "follow_up"
    | "visit_plan"
    | "followup_question";
  data: unknown;
}

/** One optional clarifying question. At most one is emitted per turn. */
export interface FollowUpQuestionData {
  id: string;
  slot: string;
  question: string;
  options: { value: string; label: string }[];
}

/** A recommended day to visit an office. */
export interface VisitDay {
  day: string;
  weekday: string;
  crowd_score: number;
  open: boolean;
  closure_reason?: string | null;
  notes?: string[];
}

/**
 * Visit-timing guidance. `provenance` decides how this is labelled: a
 * `synthetic_prior` is a planning estimate and must never be shown as official
 * data. See config/service_operations.yaml.
 */
export interface VisitPlanData {
  service: string;
  district?: string | null;
  available: boolean;
  provenance: "synthetic_prior" | "community_observed" | "official";
  confidence: string;
  sample_size: number;
  recommended_days: VisitDay[];
  busiest_weekdays: string[];
  quietest_weekdays: string[];
  arrive_by?: string | null;
  token_cutoff?: string | null;
  counter_open?: string | null;
  counter_close?: string | null;
  expected_on_site_minutes?: [number, number] | null;
  expected_total_days?: [number, number] | null;
  typical_trips: number;
  online_alternative?: { available?: boolean; url?: string; saves_trips?: number; note?: string };
  warnings: string[];
  disclaimer: string;
  calendar_verified: boolean;
}

export interface Message {
  role: "user" | "assistant";
  content: string;
  language?: string;
  stages?: Stage[];
  sources?: Source[];
  route?: RouteInfo;
  timings?: Timings;
  blocks?: Block[];
  streaming?: boolean;
}
