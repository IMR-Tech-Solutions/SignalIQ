CREATE TABLE tenant.work_item(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 kind text NOT NULL,code text NOT NULL,owner_id uuid NOT NULL,company_id uuid REFERENCES platform.company,
 title text NOT NULL,state text NOT NULL DEFAULT 'Open',due date,data jsonb NOT NULL DEFAULT '{}',
 at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(workspace_id,id),UNIQUE(workspace_id,kind,code),
 FOREIGN KEY(workspace_id,owner_id) REFERENCES tenant.member);
CREATE INDEX work_queue ON tenant.work_item(workspace_id,owner_id,kind,state,due);
CREATE TABLE platform.do_not_call(phone text PRIMARY KEY,at timestamptz DEFAULT now(),reason text NOT NULL);
GRANT SELECT,INSERT ON platform.do_not_call TO signaliq_app;
CREATE TRIGGER log AFTER INSERT ON platform.do_not_call FOR EACH ROW EXECUTE FUNCTION platform.record_change();
CREATE TABLE tenant.route(
 workspace_id uuid DEFAULT tenant.current_workspace(),sequence_id uuid,day_offset int,channel text NOT NULL,
 instruction text NOT NULL,condition text NOT NULL,reviewer uuid,brief jsonb,asset_id uuid,asset_revision text,
 translation text,language text NOT NULL DEFAULT 'English',PRIMARY KEY(workspace_id,sequence_id,day_offset),
 FOREIGN KEY(workspace_id,sequence_id,day_offset) REFERENCES tenant.mail_step,
 FOREIGN KEY(workspace_id,reviewer) REFERENCES tenant.member);
ALTER TABLE tenant.work_item ADD external_id text,ADD last_synced_at timestamptz;

ALTER TABLE tenant.work_item ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.work_item FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.work_item USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.work_item TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.work_item FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.route ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.route FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.route USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.route TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.route FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

-- Preserve the channel and original content of pending pre-upgrade steps.
SELECT set_config('app.actor','migration',true),set_config('app.reason','Import pending sequence routes',true);
INSERT INTO tenant.route(workspace_id,sequence_id,day_offset,channel,instruction,condition)
SELECT t.workspace_id,t.sequence_id,t.day_offset,v->>'channel',v->>'body','No reply'
FROM tenant.mail_step t JOIN tenant.mail_sequence s ON s.workspace_id=t.workspace_id AND s.id=t.sequence_id
JOIN tenant.email_draft d ON d.workspace_id=s.workspace_id AND d.version=s.version AND d.signal_id=s.signal_id
CROSS JOIN LATERAL jsonb_array_elements(d.content->'steps') v
WHERE t.state='Pending' AND t.day_offset>0 AND t.day_offset=(v->>'day')::int
ON CONFLICT DO NOTHING;
