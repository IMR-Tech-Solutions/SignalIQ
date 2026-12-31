CREATE TABLE tenant.attendance(
 workspace_id uuid DEFAULT tenant.current_workspace(),session_id uuid,contact_id uuid REFERENCES platform.contact,
 company_id uuid NOT NULL REFERENCES platform.company,relationship_id uuid,at timestamptz DEFAULT now(),
 PRIMARY KEY(workspace_id,session_id,contact_id),FOREIGN KEY(workspace_id,session_id) REFERENCES tenant.work_item,
 FOREIGN KEY(workspace_id,relationship_id) REFERENCES tenant.relationship);

ALTER TABLE tenant.attendance ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.attendance FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.attendance USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.attendance TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.attendance FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
