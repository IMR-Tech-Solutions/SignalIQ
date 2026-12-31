CREATE TABLE tenant.partner_plan(
 workspace_id uuid DEFAULT tenant.current_workspace() PRIMARY KEY REFERENCES platform.workspace,
 plan jsonb NOT NULL,version integer NOT NULL DEFAULT 1
);
CREATE TABLE tenant.partner(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 company_id uuid NOT NULL REFERENCES platform.company,domain text NOT NULL,category text NOT NULL,
 campaign text NOT NULL,city text NOT NULL,owner_id uuid NOT NULL,source text NOT NULL,
 created_at timestamptz DEFAULT clock_timestamp(),stage text NOT NULL DEFAULT 'Identify',
 details jsonb NOT NULL DEFAULT '{}',next_action text NOT NULL,due date NOT NULL,
 last_contact date,touch_due date,active_since date,version int NOT NULL DEFAULT 1,
 PRIMARY KEY(workspace_id,id),UNIQUE(workspace_id,company_id),UNIQUE(workspace_id,domain),
 FOREIGN KEY(workspace_id,owner_id) REFERENCES tenant.member
);
CREATE TABLE tenant.partner_event(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),partner_id uuid NOT NULL,
 actor uuid NOT NULL,kind text NOT NULL,note text NOT NULL,status text NOT NULL,value numeric(18,2) NOT NULL DEFAULT 0,
 occurred_at timestamptz DEFAULT clock_timestamp(),external_id text,
 PRIMARY KEY(workspace_id,id),UNIQUE(workspace_id,external_id),
 FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,partner_id) REFERENCES tenant.partner
);
CREATE INDEX partner_activity ON tenant.partner_event(workspace_id,partner_id,occurred_at);
-- Keep partner outreach private. Use the existing review ID as the common workflow key.
ALTER TABLE tenant.workspace_signal DROP CONSTRAINT workspace_signal_signal_id_fkey,
 ADD COLUMN partner_id uuid, ADD COLUMN touch jsonb,
 ADD FOREIGN KEY(workspace_id,partner_id) REFERENCES tenant.partner;
ALTER TABLE tenant.workspace_signal ADD COLUMN original_signal uuid GENERATED ALWAYS AS
 (CASE WHEN partner_id IS NULL THEN signal_id END) STORED REFERENCES platform.master_signal;
CREATE TABLE tenant.partner_call (LIKE tenant.match_call INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES,
 FOREIGN KEY(workspace_id,item_id) REFERENCES tenant.partner);
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['partner_plan','partner','partner_event','partner_call'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.project_change()',t);
  EXECUTE format('GRANT SELECT,INSERT ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON tenant.partner,tenant.partner_plan,tenant.partner_event TO signaliq_app;
