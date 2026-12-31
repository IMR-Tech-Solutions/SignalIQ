CREATE TABLE tenant.account(
 workspace_id uuid DEFAULT tenant.current_workspace(), company_id uuid REFERENCES platform.company,
 owner_id uuid NOT NULL, segment text,
 PRIMARY KEY(workspace_id,company_id), FOREIGN KEY(workspace_id,owner_id) REFERENCES tenant.member
);
INSERT INTO tenant.account(workspace_id,company_id,owner_id)
SELECT DISTINCT ON(workspace_id,company_id) workspace_id,company_id,owner_id FROM (
 SELECT workspace_id,company_id,owner_id,created_at FROM tenant.partner
 UNION ALL SELECT w.workspace_id,m.company_id,w.owner_id,w.opened_at FROM tenant.workspace_signal w JOIN platform.master_signal m ON m.id=w.original_signal
) a ORDER BY workspace_id,company_id,created_at;

ALTER TABLE tenant.account ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.account FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.account USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.account TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.account FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
