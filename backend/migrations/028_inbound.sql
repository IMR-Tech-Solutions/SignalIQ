CREATE INDEX IF NOT EXISTS enquiry_source ON tenant.deal(workspace_id,channel,created_at DESC);
CREATE INDEX IF NOT EXISTS inbound_content ON tenant.deal(workspace_id,(data->>'content'));
