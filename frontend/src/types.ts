export type Role = 'owner' | 'admin' | 'member' | 'viewer';

export type MetricRecord = {
  id: number;
  service_name: string;
  cpu: number;
  memory: number;
  disk?: number | null;
  network_sent?: number | null;
  network_recv?: number | null;
  load_average?: number | null;
  uptime?: number | null;
  hostname?: string | null;
  operating_system?: string | null;
  created_at?: string | null;
  machine_id?: string;
  machine_name?: string;
  machine_hostname?: string;
};

export type OrganizationRecord = {
  id: string;
  name: string;
  role: Role;
  created_at?: string | null;
};

export type MachineRecord = {
  id: string;
  organization_id: string;
  created_by_user_id: number;
  name: string;
  hostname: string;
  key_prefix: string;
  status: string;
  connection_status: ConnectionStatus;
  offline_since?: string | null;
  agent_version?: string | null;
  agent_outdated?: boolean;
  last_seen_at?: string | null;
  created_at?: string | null;
};

export type MachineCreateResponse = {
  machine: MachineRecord;
  machine_api_key: string;
};

export type ServiceLimits = {
  cpu_limit: number;
  memory_limit: number;
  disk_limit: number;
  ignored_errors: number;
  forecast_hours: number;
};

export type ServiceDetail = ServiceSummary & { default_limits: ServiceLimits;
  runbook: string | null;
  /** Null until the service sends metrics. */
  adaptive: { enabled: boolean; days: number; needed_days: number; cpu: UsualRange | null; memory: UsualRange | null } | null;
};

export type UsualRange = { usual: number; limit: number };

export type RelatedService = { id: number; name: string; machine_name: string; status: string; incident_id: number | null; direct: boolean };

export type DependencyRecord = { needs: RelatedService[]; needed_by: RelatedService[] };

export type DeviceRecord = { id: number; endpoint: string; label: string; min_severity: 'warning' | 'critical'; created_at: string };

export type ApiTokenRecord = {
  id: number;
  name: string;
  prefix: string;
  created_by: string;
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
};

export type ServiceSummary = {
  id: number;
  name: string;
  hostname?: string | null;
  process_name?: string | null;
  status: string;
  created_at?: string | null;
  last_seen_at?: string | null;
  machine_id: string;
  machine_name?: string | null;
  machine_connection?: ConnectionStatus | null;
  latest_metric?: MetricRecord | null;
  open_incidents_count: number;
  limits: ServiceLimits;
  tags: string[];
};

export type LogRecord = {
  id: number;
  service_name: string;
  hostname?: string | null;
  level: string;
  message: string;
  source?: string | null;
  created_at?: string | null;
  machine_id?: string;
  machine_name?: string;
  machine_hostname?: string;
  incident_id?: number | null;
};

export type IncidentRecord = {
  id: number;
  user_id?: number;
  organization_id?: string;
  machine_id?: string;
  service_id?: number | null;
  service_name: string;
  title: string;
  severity: string;
  status: string;
  source: 'health' | 'analysis' | 'offline' | 'uptime' | 'certificate';
  assignee_user_id?: number | null;
  done_steps?: string[] | null;
  created_at?: string | null;
  resolved_at?: string | null;
};

export type ReportRecord = {
  id: number;
  user_id?: number;
  organization_id?: string;
  machine_id?: string;
  service_name: string;
  hostname?: string | null;
  risk_level: string;
  risk_score: number;
  summary: string;
  recommendation: string;
  predicted_failure?: string | null;
  likely_failure_at?: string | null;
  time_to_failure?: string | null;
  prevention_steps?: string | null;
  notification_target?: string | null;
  notification_sent: number;
  notification_error?: string | null;
  created_at?: string | null;
  last_evaluated_at?: string | null;
};

export type ConnectionStatus = 'online' | 'stale' | 'offline' | 'never_connected' | 'revoked';

export type IncidentEventRecord = {
  id: number;
  kind: 'opened' | 'severity' | 'status' | 'note' | 'assigned' | 'step' | 'resolved';
  message: string;
  actor?: string | null;
  public?: boolean;
  created_at: string;
};

export type ActivityRecord = {
  start: string;
  bucket_seconds: number;
  machines: Record<string, (number | null)[]>;
};

export type HistoryPoint = {
  time: string;
  samples: number;
  cpu_avg: number;
  cpu_max: number;
  memory_avg: number;
  memory_max: number;
  disk_avg: number | null;
  disk_max: number | null;
  network_in: number | null;
  network_out: number | null;
};

export type HistoryRecord = {
  range: string;
  bucket_seconds: number;
  start: string;
  end: string;
  points: HistoryPoint[];
};

export type DeliveryRecord = {
  id: number;
  channel_id: number | null;
  incident_id: number | null;
  event_type: string;
  state: 'pending' | 'sending' | 'sent' | 'failed';
  attempts: number;
  error: string | null;
  created_at: string;
  sent_at: string | null;
};

export type ChannelRecord = {
  id: number;
  type: 'email' | 'webhook' | 'slack' | 'discord';
  name: string;
  destination: string;
  enabled: boolean;
  min_severity: 'info' | 'warning' | 'critical';
  events: string[];
  daily_digest: boolean;
  last_delivery: DeliveryRecord | null;
};

export type MaintenanceRecord = {
  id: number;
  machine_id: string;
  service_name: string | null;
  reason: string;
  starts_at: string;
  ends_at: string;
};

export type SearchRecord = {
  machines: { id: string; name: string; hostname: string }[];
  incidents: { id: number; title: string; severity: string; status: string }[];
  logs: { id: number; message: string; service_name: string }[];
};

export type MemberRecord = {
  user_id: number;
  email: string;
  role: Role;
  joined_at: string;
};

export type InvitationRecord = {
  id: number;
  email: string;
  role: Exclude<Role, 'owner'>;
  expires_at: string;
};

export type CreatedInvitation = InvitationRecord & { token: string; emailed: boolean };

export type AuditRecord = { id: number; actor: string; message: string; created_at: string };

export type UptimeRecord = {
  url: string;
  last_checked_at: string | null;
  ok: boolean | null;
  latency_ms: number | null;
  error: string | null;
  tls_expires_at: string | null;
  uptime_24h: number | null;
  uptime_7d: number | null;
  points: { time: string; latency_ms: number }[];
  failures: { time: string; error: string | null }[];
};

export type StatusPageRecord = { title: string; slug: string | null; enabled: boolean; expires_at: string | null; expired?: boolean; services: { id: number; name: string }[] };

export type PublicStatusRecord = {
  title: string;
  updated_at: string;
  services: { name: string; status: 'operational' | 'degraded' | 'outage' | 'maintenance' | 'unknown'; uptime_7d: number | null }[];
  incidents: {
    service: string;
    status: 'degraded' | 'outage';
    started_at: string;
    resolved_at: string | null;
    updates: { time: string; message: string }[];
  }[];
};

export type SharedView = { id: number; name: string; path: string; search: string };
