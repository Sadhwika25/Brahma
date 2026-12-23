/**
 * Typed API client for Brahma v2 (/api/v1).
 * 100% real-time backend state — zero mock arrays.
 */

const API_BASE = '/api/v1';

export interface ProfileSummary {
  id: string;
  display_name: string;
  handle: string;
  primary_platform: string;
  timezone: string;
  state: string;
}

export interface SessionInfo {
  user: { id: string; email: string; full_name: string };
  workspaces: Array<{
    id: string;
    name: string;
    slug: string;
    role: string;
    timezone: string;
    default_currency: string;
    profiles: ProfileSummary[];
  }>;
  access_token?: string;
}

export interface PersonaRecord {
  creator_profile_id: string;
  version: number;
  approved_at: string | null;
  config: {
    desired_positioning?: string;
    category?: string;
    pillars?: string[];
    audience?: { description?: string; region?: string };
    output?: { spoken_language?: string; written_style?: string; script?: string };
    exclusions?: string[];
    search_seed?: string;
  };
}

export interface TopicBrief {
  original_title?: string;
  angle?: string;
  hook_options?: string[];
  outline_beats?: string[];
  broll_ideas?: string[];
  cta?: string;
  claims_to_verify?: string[];
}

export interface TopicItem {
  id: string;
  rank: number;
  title: string;
  pillar: string;
  why_now: string;
  angle: string;
  hook: string;
  jev_score: number | null;
  score: number;
  reliability: number;
  confidence: number;
  status: 'active' | 'saved' | 'dismissed' | 'production';
  validator_dimensions: Record<string, number>;
  brief: TopicBrief;
  evidence: Array<{
    platform: string;
    url: string;
    author: string;
    thumbnail_url?: string;
    raw_metrics?: { view_count: number | null; like_count: number | null; comment_count: number | null };
    observed_at: string;
  }>;
  limitations: string[];
  age_hours: number;
  published_at: string | null;
}

export interface RejectedAudit {
  title: string;
  channel: string;
  url: string;
  jev_score: number;
  validator_score: number;
  reliability: number;
  confidence: number;
  reasons: string[];
}

export interface TodaySnapshot {
  snapshot_id?: string;
  persona_version?: number;
  generated_at?: string;
  qualifying_count: number;
  target_count: number;
  items: TopicItem[];
  rejected_audit: RejectedAudit[];
  coverage: {
    collected_count?: number;
    jev_scored_count?: number;
    shortlisted_for_validator?: number;
    rejected_count?: number;
    quota_search_calls?: number;
    errors?: string[];
  };
  query_plan?: Array<{ query: string; lane: string; max_results: number; reason: string }>;
  history?: Array<{ date: string; qualifying_count: number; collected: number }>;
}

export interface ProviderCap {
  provider: string;
  display_name: string;
  state: string;
  role: string;
  can_search: boolean;
  can_send_to_model: boolean;
  can_derive_metrics: boolean;
  notes: string;
}

export interface InvoiceRow {
  id: string;
  deal_id: string;
  invoice_number: string;
  brand: string;
  payer: string;
  currency: string;
  base_minor: number;
  tax_minor: number;
  gross_minor: number;
  cash_received_minor: number;
  accepted_tds_minor: number;
  unverified_tds_minor: number;
  open_receivable_minor: number;
  due_date: string | null;
  status: string;
}

export interface RevenueReport {
  currency: string;
  summary: {
    contracted_value_minor: number;
    invoiced_taxable_minor: number;
    tax_collected_minor: number;
    cash_received_minor: number;
    accepted_tds_minor: number;
    open_receivables_minor: number;
    overdue_minor: number;
  };
  deals: Array<{ id: string; title: string; base_fee_minor: number; currency: string; pipeline_state: string }>;
  invoices: InvoiceRow[];
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!resp.ok) {
    const txt = await resp.text();
    throw new Error(`API ${resp.status}: ${txt}`);
  }
  return resp.json() as Promise<T>;
}

export const getSession = () => req<SessionInfo>('/auth/session');
export const signup = (body: { email: string; full_name: string; password: string; workspace_name: string }) =>
  req<SessionInfo>('/auth/signup', { method: 'POST', body: JSON.stringify(body) });
export const login = (body: { email: string; password: string }) =>
  req<SessionInfo>('/auth/login', { method: 'POST', body: JSON.stringify(body) });
export const logout = () => req<{ status: string }>('/auth/logout', { method: 'POST' });

export async function fetchPersona(wsId: string, profId: string): Promise<PersonaRecord | null> {
  const resp = await fetch(`${API_BASE}/workspaces/${wsId}/profiles/${profId}/persona`, { credentials: 'include' });
  if (resp.status === 404) return null;
  if (!resp.ok) throw new Error(`API ${resp.status}`);
  return resp.json() as Promise<PersonaRecord>;
}

export interface ChannelAnalysis {
  provenance: string;
  channel: {
    id: string;
    title: string;
    custom_url: string;
    subscriber_count: number | null;
    video_count: number | null;
  };
  analyzed_video_count: number;
  inferred: {
    observed_positioning: string;
    pillars: string[];
    audience_guess: string;
    language_guess: string;
    search_seed: string;
    tone_summary: string;
    uncertainties: string[];
  };
}

export const analyzeYouTubeChannel = (wsId: string, profId: string, handleOrUrl: string) =>
  req<ChannelAnalysis>(`/workspaces/${wsId}/profiles/${profId}/analyze-youtube`, {
    method: 'POST',
    body: JSON.stringify({ handle_or_url: handleOrUrl }),
  });

export const approvePersona = (wsId: string, profId: string, body: Record<string, unknown>) =>
  req<{ version: number }>(`/workspaces/${wsId}/profiles/${profId}/persona/approve`, {
    method: 'POST',
    body: JSON.stringify(body),
  });

export const fetchToday = (wsId: string, profId: string) =>
  req<TodaySnapshot>(`/workspaces/${wsId}/profiles/${profId}/today`);

export const fetchConnections = (wsId: string, profId: string) =>
  req<{ providers: ProviderCap[] }>(`/workspaces/${wsId}/profiles/${profId}/connections`);

export const runPipeline = (wsId: string, profId: string, body: { search_seed: string; fetch_limit: number; max_to_validate: number }) =>
  req<TodaySnapshot>(`/workspaces/${wsId}/profiles/${profId}/run-pipeline`, {
    method: 'POST',
    body: JSON.stringify(body),
  });

export const setItemStatus = (wsId: string, itemId: string, status: string) =>
  req<{ id: string; status: string }>(`/workspaces/${wsId}/items/${itemId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  });

export const fetchRevenue = (wsId: string, currency = 'INR') =>
  req<RevenueReport>(`/workspaces/${wsId}/reports/revenue?currency=${currency}`);

export const listBrands = (wsId: string) => req<Array<{ id: string; name: string }>>(`/workspaces/${wsId}/brands`);
export const createBrand = (wsId: string, name: string) =>
  req<{ id: string; name: string }>(`/workspaces/${wsId}/brands`, { method: 'POST', body: JSON.stringify({ name }) });
export const createDeal = (wsId: string, body: { creator_profile_id: string; brand_id: string; title: string; base_fee_minor: number; terms_days: number }) =>
  req<{ id: string }>(`/workspaces/${wsId}/deals`, { method: 'POST', body: JSON.stringify(body) });
export const createInvoice = (wsId: string, dealId: string, body: { invoice_number: string; tax_rate_percent: number; anchor_date: string }) =>
  req<InvoiceRow>(`/workspaces/${wsId}/deals/${dealId}/invoices`, { method: 'POST', body: JSON.stringify(body) });
export const issueInvoice = (wsId: string, invId: string) =>
  req<InvoiceRow>(`/workspaces/${wsId}/invoices/${invId}/issue`, { method: 'POST' });
export interface ContactRow {
  id: string;
  brand_id: string | null;
  name: string;
  role: string;
  email: string;
  phone: string | null;
  preferred_channel: string;
  verified: boolean;
}

export interface ReminderPreview {
  invoice_number: string;
  recipient: string;
  open_receivable_minor: number;
  due_date: string | null;
  subject: string;
  body: string;
  email_provider: string;
  will_send_live: boolean;
}

export const listContacts = (wsId: string) => req<ContactRow[]>(`/workspaces/${wsId}/contacts`);
export const createContact = (
  wsId: string,
  body: { brand_id?: string; name: string; role: string; email: string; phone?: string; verified?: boolean },
) => req<ContactRow>(`/workspaces/${wsId}/contacts`, { method: 'POST', body: JSON.stringify(body) });

export const previewReminder = (wsId: string, invId: string, recipient: string, localDueSlot: string) =>
  req<ReminderPreview>(`/workspaces/${wsId}/invoices/${invId}/reminders/preview`, {
    method: 'POST',
    body: JSON.stringify({ recipient, local_due_slot: localDueSlot }),
  });

export const saveReminderDraft = (wsId: string, invId: string, recipient: string, localDueSlot: string) =>
  req<{ id: string; state: string; deduplicated: boolean }>(`/workspaces/${wsId}/invoices/${invId}/reminders`, {
    method: 'POST',
    body: JSON.stringify({ recipient, local_due_slot: localDueSlot }),
  });

export const sendReminder = (wsId: string, reminderId: string) =>
  req<{ id: string; state: string; note: string }>(`/workspaces/${wsId}/reminders/${reminderId}/send`, { method: 'POST' });

export const recordPayment = (wsId: string, invId: string, body: { event_type: string; amount_minor: number; verified: boolean; bank_ref?: string }) =>
  req<InvoiceRow>(`/workspaces/${wsId}/invoices/${invId}/payments`, { method: 'POST', body: JSON.stringify(body) });

export function formatINR(minor: number): string {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(minor / 100);
}
