export type Me = { id: string; full_name: string; email: string; role: "viewer" | "member" | "admin" | "owner"; firm: { id: string; name: string }; ai_enabled: boolean; mfa_enabled: boolean; mfa_setup_required: boolean };
export type Company = { id: string; name: string; website: string | null; sector: string | null; stage: string; description: string | null; created_at: string };
export type Deal = { id: string; company_id: string; company_name: string; stage: string; amount: number; version: number };
export type Member = { id: string; full_name: string; email: string; role: string };
export type Doc = { id: string; filename: string; source_type: string; status: string; error: string | null; size: number; sha256: string; created_at: string };
export type Job = { id: string; status: "queued" | "running" | "done" | "failed"; error: string | null; analysis_id: string | null };
export type AnalysisSummary = { id: string; company_id: string; company_name: string; score: number | null; coverage: number; model: string | null; prompt_version: string; created_at: string };
export type Claim = { unsupported_figures?: string[]; claim: string; quote: string; filename: string; page: number | null; source_type: string; document_id: string; chunk_id: string };
export type Analysis = AnalysisSummary & {
  memo: string;
  result: {
    categories: Record<string, { title: string; weight: number; final: number | null; notes: string[] }>;
    findings: Record<string, { dropped?: number; retrieved: number; claims: Claim[]; passages: { filename: string; text: string }[]; error: string | null }>;
    committee: string;
    review_error: string | null;
  };
};
export type Item = { id: string; category: string; title: string; status: string; severity: string; assignee_id: string | null; notes: string | null; version: number };
export type Committee = { decision: string; quorum: number; average_conviction: number | null; votes: { user_id: string; name: string; vote: string; conviction: number; notes: string | null }[] };
export type Performance = { invested: number; distributed: number; nav: number; moic: number | null; dpi: number | null; irr: number | null; carried_at_cost: number };
export type Metrics = { history: { name: string; value: number; as_of: string; recorded_at: string; source: string }[]; latest: Record<string, number>; runway_months: number | null };
export type CashFlows = { flows: { id: string; kind: string; amount: number; on_date: string; reference: string | null }[]; performance: Performance };
export type Task = { id: string; title: string; company_id: string | null; priority: string; status: string; due: string | null; assignee_id: string | null; version: number };
