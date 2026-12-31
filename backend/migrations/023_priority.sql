CREATE INDEX IF NOT EXISTS priority_by_company ON platform.master_signal(company_id,event_date DESC) WHERE state<>'Archived';
CREATE INDEX IF NOT EXISTS latest_signal_fit ON tenant.compatibility(workspace_id,signal_id,created_at DESC);
