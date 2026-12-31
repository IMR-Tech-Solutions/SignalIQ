CREATE TABLE tenant.draft_policy (
 workspace_id uuid DEFAULT tenant.current_workspace() PRIMARY KEY REFERENCES platform.workspace,
 provider text NOT NULL,model text,enabled boolean NOT NULL,input_rate numeric,output_rate numeric,
 per_step boolean NOT NULL DEFAULT false,cipher bytea,version int NOT NULL DEFAULT 1
);
CREATE TABLE tenant.draft_call (LIKE tenant.match_call INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES,
 FOREIGN KEY(workspace_id,item_id) REFERENCES tenant.workspace_signal);
-- Every edit gets a new, immutable snapshot. Approvals reference exactly what was reviewed.
CREATE TABLE tenant.email_draft (
 workspace_id uuid DEFAULT tenant.current_workspace(),signal_id uuid,version integer,
 actor uuid NOT NULL,created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 state text NOT NULL CHECK(state IN ('Draft','Discarded','In review','Approved')),
 reason text, inputs jsonb NOT NULL, content jsonb NOT NULL, checks jsonb NOT NULL,
 model text NOT NULL,call_id uuid, per_step boolean NOT NULL,
 PRIMARY KEY(workspace_id,signal_id,version),
 FOREIGN KEY(workspace_id,signal_id) REFERENCES tenant.workspace_signal,
 FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,call_id) REFERENCES tenant.draft_call
);
CREATE TABLE tenant.approval (
 workspace_id uuid DEFAULT tenant.current_workspace(),signal_id uuid,version int,
 day_offset int CHECK(day_offset IN (-1,0,3,7,12,18,25,33,42,52)),
 actor uuid NOT NULL, approved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(workspace_id,signal_id,version,day_offset),
 FOREIGN KEY(workspace_id,signal_id,version) REFERENCES tenant.email_draft,
 FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member
);
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['draft_policy','draft_call','email_draft','approval'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.%I()',t,
    CASE WHEN t='draft_policy' THEN 'contact_change' ELSE 'project_change' END);
  EXECUTE format('GRANT SELECT,INSERT ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON tenant.draft_policy TO signaliq_app;
