CREATE INDEX IF NOT EXISTS learning_replies ON tenant.mail_reply(workspace_id,sequence_id,received_at);
CREATE INDEX IF NOT EXISTS learning_calls ON tenant.work_item(workspace_id,kind,at DESC);
