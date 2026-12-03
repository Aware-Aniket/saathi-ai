export type ActionStatus =
  | 'DRAFTED'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'EXECUTED'

export interface AgentTiming {
  agent: string
  task: string
  duration_ms: number
  status: string
  summary?: string
}

export interface GuardrailAlert {
  code: string
  severity: string
  badge: string
  reason: string
}

export interface SafetyLimits {
  max_single_payment_inr: number
  require_explicit_approval_for_external_emails: boolean
  flag_unverified_senders: boolean
  trusted_senders: string[]
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  timestamp: string
  text: string
  subAgents?: string[]
  agentTimings?: AgentTiming[]
  totalParallelMs?: number
  parallelExecution?: boolean
  olostepTools?: string[]
  olostepOutput?: {
    status?: string
    masked_query?: string
    answer?: string
    sources?: string[]
    cached?: boolean
  } | null
  matchedSkills?: string[]
  piiRedactedCount?: number
  mode?: string
  statusNotice?: string
}

export interface ActionLogItem {
  id: number
  timestamp: string
  agent_name: string
  action_type: string
  tier: string
  payload_json: string
  payload: Record<string, unknown>
  unmasked_preview?: Record<string, unknown>
  status: ActionStatus
  idempotency_key: string
}

export interface SkillItem {
  name: string
  trigger_pattern: string
  created_at?: string
  updated_at?: string
  is_starter?: boolean
  is_newly_learned?: boolean
  path: string
  content: string
}

export interface MemoryResponse {
  items: Array<{
    id: number
    category: string
    content: string
    source: string
    created_at: string
  }>
  user_profile: string
  frozen_snapshot: {
    summary: string
    raw_hash: string
    loaded_at: string
    safety_limits?: SafetyLimits
  }
}

export interface WorkspaceData {
  mode?: string
  inbox: Array<{
    id: string
    sender: string
    subject: string
    snippet?: string
    urgency: string
    received_at?: string
  }>
  calendar: Array<{
    id: string
    title: string
    start: string
    end?: string
    location: string
  }>
  bills: Array<{
    id: string
    vendor: string
    amount: number
    currency: string
    due_date: string
    status: string
  }>
  pending_approvals: number
}

export interface HealthStatus {
  status: string
  google_adk_configured: boolean
  olostep_configured: boolean
  composio_configured?: boolean
}

export type AppMode = 'live' | 'sandbox'

export interface IntegrationAppStatus {
  toolkit: string
  connected: boolean
  status: string
  account_id: string | null
}

export interface IntegrationsStatusResponse {
  composio_configured: boolean
  user_id: string
  apps: {
    gmail: IntegrationAppStatus
    googlecalendar: IntegrationAppStatus
  }
  error?: string
}

export type HoodTab = 'profile' | 'skills' | 'audit' | 'context'
