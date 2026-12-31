ALTER TABLE tenant.deal ADD external_id text,ADD last_synced_at timestamptz;
ALTER TABLE tenant.sales_event ADD external_id text,ADD last_synced_at timestamptz;
ALTER TABLE tenant.proposal ADD external_id text,ADD last_synced_at timestamptz;
ALTER TABLE tenant.activity ADD external_id text,ADD last_synced_at timestamptz;
CREATE TABLE tenant.integration(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),member_id uuid NOT NULL,
 provider text NOT NULL,cipher bytea,updated_at timestamptz DEFAULT now(),PRIMARY KEY(workspace_id,id),
 UNIQUE(workspace_id,member_id,provider),FOREIGN KEY(workspace_id,member_id) REFERENCES tenant.member);
ALTER TABLE tenant.integration ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.integration FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.integration USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.integration TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.integration FOR EACH ROW EXECUTE FUNCTION tenant.contact_change();
