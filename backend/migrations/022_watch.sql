CREATE TABLE tenant.watch_source(
 workspace_id uuid DEFAULT tenant.current_workspace(),company_id uuid REFERENCES platform.company,
 source_id uuid REFERENCES platform.source,PRIMARY KEY(workspace_id,company_id,source_id));

ALTER TABLE tenant.watch_source ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.watch_source FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.watch_source USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.watch_source TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.watch_source FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
