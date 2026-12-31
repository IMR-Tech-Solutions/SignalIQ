CREATE TABLE tenant.activity(workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 owner_id uuid,channel text,kind text,n numeric CHECK(n>0),note text,day date,PRIMARY KEY(workspace_id,id),
 FOREIGN KEY(workspace_id,owner_id) REFERENCES tenant.member);

ALTER TABLE tenant.activity ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.activity FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.activity USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.activity TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.activity FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
