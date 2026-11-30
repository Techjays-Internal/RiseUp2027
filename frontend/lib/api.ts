// Empty default = same-origin (the Vercel deploy serves the API under /api on
// the same domain). Local dev sets NEXT_PUBLIC_API_BASE in .env.local to point
// at the separately-running backend (e.g. http://localhost:8001).
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  userId: string | null,
  init?: RequestInit
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (userId) headers["X-User-Id"] = userId;

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const body = await res.text();
    throw new ApiError(res.status, body || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export type DemoUsers = {
  manager: { user_id: string; name: string };
  sales_officers: { so_id: string; name: string; status: string }[];
};

export type SoProfile = {
  so_id: string;
  name: string;
  home_region_code: string;
  status: string;
  current_load: number;
  certified_products: string[];
  performance: {
    sku: string;
    product_name: string;
    visits_6mo: number;
    orders_6mo: number;
    revenue_6mo: number;
    avg_rating: number;
  }[];
  training_sessions: {
    session_id: string;
    course: string;
    sku: string | null;
    completed_on: string;
    score: number;
  }[];
  assessments: {
    assessment_id: string;
    assessment_type: string;
    sku: string | null;
    taken_on: string;
    score: number;
    evaluator_notes: string;
  }[];
  daytime?: {
    so_id: string;
    by_day: { day: string; sell_through: number; reports: number }[];
    by_slot: { slot: string; sell_through: number; reports: number }[];
    best_day: string | null;
    best_slot: string | null;
  };
};

export type AbsenceEventSummary = {
  event_id: string;
  so_id: string;
  so_name: string;
  territory_id: string;
  territory_name: string;
  start_date: string;
  end_date: string | null;
  reason: string;
  status: string;
};

export type ShortlistEntry = {
  so_id: string;
  name: string;
  home_region_code: string;
  certified_products: string[];
  current_load: number;
  scores: {
    product_match: number;
    proximity: number;
    load: number;
    performance: number;
    training_assessment: number;
  };
  rank: number | null;
  llm_confidence: number | null;
  llm_rationale: string | null;
};

export type CoverageReport = {
  report_type: string;
  generated_at: string;
  territory: {
    territory_id: string;
    name: string;
    region_code: string;
    demand_tier: string;
    primary_products: string[];
  };
  absence_event: {
    event_id: string;
    so_id: string;
    start_date: string;
    reason: string;
  };
  decision: "recommend" | "hold";
  assigned_so_id: string | null;
  confidence: number | null;
  rationale: string;
  hold_reason: string | null;
  used_fallback_ranking: boolean | null;
  shortlist: ShortlistEntry[];
  event_status?: string;
};

export type ProductFitRow = {
  so_id: string;
  so_name: string;
  sku: string;
  product_name: string;
  units_given: number;
  units_sold: number;
  sell_through_rate: number;
  band: "good" | "watch" | "poor";
  report_count: number;
};

export type DevelopmentRecommendation = {
  so_id: string;
  sku: string;
  product_name: string;
  sell_through_rate: number | null;
  decision: "swap" | "train" | "both" | "hold";
  confidence: number | null;
  rationale: string;
  swap_target_sku: string | null;
  hold_reason: string | null;
  used_fallback: boolean;
};

export type TrainingModule = { title: string; description: string };

export type CourseAssignment = {
  assignment_id: string;
  so_id: string;
  so_name?: string;
  status: "assigned" | "completed";
  assigned_at: string;
  completed_at: string | null;
  score: number | null;
};

export type TrainingProgram = {
  program_id: string;
  title: string;
  target_sku: string | null;
  target_skus: string[];
  source_documents: string[];
  delivery_mode: string;
  modules: TrainingModule[];
  used_fallback_curriculum: boolean;
  created_by: string;
  created_at: string;
  assignments: CourseAssignment[];
};

export type TrainingFitRecommendation = {
  best_sku: string;
  confidence: number;
  rationale: string;
  used_fallback: boolean;
  trained_products: string[];
};

export type SoAssignment = {
  assignment_id: string;
  program_id: string;
  title: string;
  target_sku: string | null;
  delivery_mode: string;
  status: "assigned" | "completed";
  assigned_at: string;
  completed_at: string | null;
  score: number | null;
};

export type TerritoryOutlet = {
  outlet_id: string;
  name: string;
  outlet_type: string;
  lat: number;
  lng: number;
  monthly_footfall: number;
  assigned_so_id: string | null;
  assigned_so_name: string | null;
};

export type TerritorySummary = {
  territory_id: string;
  name: string;
  region_code: string;
  demand_tier: string;
  so_count: number;
  outlet_count: number;
};

export type TerritoryReport = {
  territory_id: string;
  name: string;
  region_code: string;
  demand_tier: string;
  primary_products: string[];
  sales_officers: {
    so_id: string;
    name: string;
    status: string;
    current_load: number;
    certified_products: string[];
    outlets_assigned: number;
  }[];
  outlets: TerritoryOutlet[];
};

export type OutletDetail = {
  outlet_id: string;
  name: string;
  outlet_type: string;
  territory_id: string;
  territory_name: string;
  region_code: string;
  lat: number;
  lng: number;
  monthly_footfall: number;
  assigned_so_id: string | null;
  assigned_so_name: string | null;
  products: { sku: string; product_name: string; category: string; units_per_month: number }[];
};

export const coverageApi = {
  demoUsers: (userId: string | null = null) =>
    apiFetch<DemoUsers>("/api/coverage/demo-users", userId),
  soProfile: (soId: string, userId: string) =>
    apiFetch<SoProfile>(`/api/coverage/so/${soId}/profile`, userId),
  managerEvents: (userId: string) =>
    apiFetch<AbsenceEventSummary[]>("/api/coverage/manager/events", userId),
  recommendation: (eventId: string, userId: string, refresh = false) =>
    apiFetch<CoverageReport>(
      `/api/coverage/manager/events/${eventId}/recommendation${refresh ? "?refresh=true" : ""}`,
      userId
    ),
  approve: (eventId: string, userId: string) =>
    apiFetch<CoverageReport>(`/api/coverage/manager/events/${eventId}/approve`, userId, {
      method: "POST",
    }),
  override: (eventId: string, soId: string, userId: string) =>
    apiFetch<CoverageReport>(
      `/api/coverage/manager/events/${eventId}/override?so_id=${soId}`,
      userId,
      { method: "POST" }
    ),
  productFit: (userId: string) =>
    apiFetch<ProductFitRow[]>("/api/coverage/manager/product-fit", userId),
  developmentRecommendation: (soId: string, sku: string, userId: string) =>
    apiFetch<DevelopmentRecommendation>(
      `/api/coverage/manager/product-fit/${soId}/${sku}/recommendation`,
      userId
    ),
  listTrainingPrograms: (userId: string) =>
    apiFetch<TrainingProgram[]>("/api/coverage/manager/training-programs", userId),
  getTrainingProgram: (programId: string, userId: string) =>
    apiFetch<TrainingProgram>(`/api/coverage/manager/training-programs/${programId}`, userId),
  createTrainingProgram: (
    body: {
      title: string;
      target_sku?: string | null;
      target_skus?: string[];
      source_documents: string[];
      delivery_mode: string;
    },
    userId: string
  ) =>
    apiFetch<TrainingProgram>("/api/coverage/manager/training-programs", userId, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  assignTrainingProgram: (programId: string, soId: string, userId: string) =>
    apiFetch<TrainingProgram>(
      `/api/coverage/manager/training-programs/${programId}/assign?so_id=${soId}`,
      userId,
      { method: "POST" }
    ),
  completeTrainingAssignment: (assignmentId: string, score: number, userId: string) =>
    apiFetch<TrainingProgram>(
      `/api/coverage/manager/training-assignments/${assignmentId}/complete?score=${score}`,
      userId,
      { method: "POST" }
    ),
  trainingFitRecommendation: (assignmentId: string, userId: string) =>
    apiFetch<TrainingFitRecommendation>(
      `/api/coverage/manager/training-assignments/${assignmentId}/fit-recommendation`,
      userId
    ),
  soTrainingAssignments: (soId: string, userId: string) =>
    apiFetch<SoAssignment[]>(`/api/coverage/so/${soId}/training-assignments`, userId),
  territories: (userId: string) =>
    apiFetch<TerritorySummary[]>(`/api/coverage/manager/territories`, userId),
  territoryReport: (territoryId: string, userId: string) =>
    apiFetch<TerritoryReport>(`/api/coverage/manager/territory/${territoryId}/report`, userId),
  soTerritory: (soId: string, userId: string) =>
    apiFetch<TerritoryReport>(`/api/coverage/so/${soId}/territory`, userId),
  outletDetail: (outletId: string, userId: string) =>
    apiFetch<OutletDetail>(`/api/coverage/manager/outlet/${outletId}`, userId),
  createEvent: (body: { so_id: string; reason: string }, userId: string) =>
    apiFetch<{ event_id: string; so_id: string; status: string }>(
      "/api/coverage/manager/events",
      userId,
      { method: "POST", body: JSON.stringify(body) }
    ),
  generateRoster: (userId: string) =>
    apiFetch<RosterResult>("/api/coverage/manager/roster/generate", userId, { method: "POST" }),
  roleplayTurn: (
    body: { rep_message: string; history: RoleplayMessage[]; scenario?: RoleplayScenario },
    userId: string
  ) =>
    apiFetch<RoleplayTurn>("/api/coverage/roleplay/turn", userId, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  roleplayDebrief: (
    body: { history: RoleplayMessage[]; scenario?: RoleplayScenario },
    userId: string
  ) =>
    apiFetch<RoleplayDebrief>("/api/coverage/roleplay/debrief", userId, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export type RoleplayMessage = { role: "user" | "assistant"; content: string };
export type RoleplayScenario = {
  product?: string;
  persona_name?: string;
  persona_role?: string;
  competitor?: string;
  scheme?: string;
  language?: string;
  objective?: string;
};
export type RoleplayTurn = {
  say: string;
  say_en: string;
  mood: "skeptical" | "warming" | "convinced";
  canvas: "pack" | "ladder" | "scheme" | "shelf" | "order" | "none";
  beats_hit: string[];
  coach_hint: string;
  done: boolean;
  used_fallback: boolean;
};
export type RoleplayDebrief = {
  passed: boolean;
  beats: Record<string, boolean>;
  verdict: string;
  improve: string;
  used_fallback: boolean;
};

export type RosterEntry = {
  so_id: string;
  name: string;
  sku: string;
  sell_through: number | null;
  best_day: string | null;
  load: number;
};

export type RosterResult = {
  roster: RosterEntry[];
  used_fallback: boolean;
};
