CREATE TABLE tenant.claim_review(workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 owner_id uuid,kind text,ref text,checks jsonb,at timestamptz DEFAULT clock_timestamp(),PRIMARY KEY(workspace_id,id));

ALTER TABLE tenant.claim_review ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.claim_review FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.claim_review USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.claim_review TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.claim_review FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
