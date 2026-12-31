CREATE TABLE tenant.deal(
 workspace_id uuid DEFAULT tenant.current_workspace(), id uuid DEFAULT gen_random_uuid(),
 company_id uuid NOT NULL REFERENCES platform.company, owner_id uuid NOT NULL,
 channel text NOT NULL, origin text, email text, contact text, role text, stage text DEFAULT 'Nurture',
 service_id uuid, data jsonb NOT NULL DEFAULT '{}',version integer DEFAULT 1,
 created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now(),
 PRIMARY KEY(workspace_id,id), UNIQUE(workspace_id,channel,origin),
 FOREIGN KEY(workspace_id,owner_id) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,service_id) REFERENCES tenant.profile_entry
);
CREATE TABLE tenant.sales_event(
 workspace_id uuid DEFAULT tenant.current_workspace(), id uuid DEFAULT gen_random_uuid(),
 deal_id uuid NOT NULL, actor text NOT NULL, kind text NOT NULL, detail jsonb NOT NULL,
 at timestamptz DEFAULT clock_timestamp(), PRIMARY KEY(workspace_id,id),
 FOREIGN KEY(workspace_id,deal_id) REFERENCES tenant.deal
);
CREATE TABLE tenant.sales_config(
 workspace_id uuid DEFAULT tenant.current_workspace(), key text, value jsonb NOT NULL,
 version integer DEFAULT 1, PRIMARY KEY(workspace_id,key)
);
GRANT SELECT(id,workspace_id,occurred_at,actor,reason,entity,action) ON tenant.audit TO signaliq_app;

ALTER TABLE tenant.deal ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.deal FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.deal USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.deal TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.deal FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.sales_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.sales_event FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.sales_event USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.sales_event TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.sales_event FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.sales_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.sales_config FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.sales_config USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.sales_config TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.sales_config FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
