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
  kind: "checklist" | "journey" | "office" | "doc_report" | "table" | "schedule" | "flow" | "follow_up";
  data: unknown;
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
