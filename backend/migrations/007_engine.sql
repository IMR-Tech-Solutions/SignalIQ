ALTER TABLE platform.company ADD COLUMN region text;
CREATE TABLE tenant.saved_view (
 workspace_id uuid DEFAULT tenant.current_workspace(),member_id uuid,name text,filters jsonb NOT NULL,
 PRIMARY KEY(workspace_id,member_id,name),
 FOREIGN KEY(workspace_id,member_id) REFERENCES tenant.member
);
CREATE TABLE tenant.workspace_signal (
 workspace_id uuid DEFAULT tenant.current_workspace(),signal_id uuid REFERENCES platform.master_signal,
 owner_id uuid NOT NULL, status text NOT NULL DEFAULT 'Opened',version int NOT NULL DEFAULT 1,
 recommendation text,service_id uuid,pitch text,reason text,opened_at timestamptz DEFAULT now(),
 PRIMARY KEY(workspace_id,signal_id),FOREIGN KEY(workspace_id,owner_id) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,service_id) REFERENCES tenant.profile_entry
);
CREATE TABLE tenant.compatibility (
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),signal_id uuid NOT NULL,
 actor uuid NOT NULL, service_match_id uuid NOT NULL,assessment jsonb NOT NULL, created_at timestamptz DEFAULT clock_timestamp(),
 PRIMARY KEY(workspace_id,id),FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,signal_id) REFERENCES tenant.workspace_signal,
 FOREIGN KEY(workspace_id,service_match_id) REFERENCES tenant.service_match
);
CREATE INDEX latest_fit ON tenant.compatibility(workspace_id,signal_id,created_at DESC);
CREATE TABLE tenant.project_match (
 workspace_id uuid DEFAULT tenant.current_workspace(),fit_id uuid,project_id uuid,position int NOT NULL,score numeric NOT NULL,
 permission text NOT NULL, rationale text NOT NULL,
 PRIMARY KEY(workspace_id,fit_id,project_id),FOREIGN KEY(workspace_id,fit_id) REFERENCES tenant.compatibility,
 FOREIGN KEY(workspace_id,project_id) REFERENCES tenant.project
);
CREATE TABLE tenant.compatibility_policy (
 workspace_id uuid DEFAULT tenant.current_workspace() PRIMARY KEY REFERENCES platform.workspace,
 provider text NOT NULL,model text,enabled boolean NOT NULL,input_rate numeric,output_rate numeric
);
CREATE TABLE tenant.compatibility_call (LIKE tenant.match_call INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES,
 FOREIGN KEY(workspace_id,task_id) REFERENCES tenant.service_match);
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['saved_view','workspace_signal','compatibility','project_match','compatibility_policy','compatibility_call'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR DELETE OR UPDATE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.project_change()',t);
  EXECUTE format('GRANT SELECT,INSERT ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON tenant.saved_view,tenant.workspace_signal,tenant.compatibility_policy TO signaliq_app;
GRANT DELETE ON tenant.saved_view TO signaliq_app;
