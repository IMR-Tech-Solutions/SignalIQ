CREATE TABLE tenant.profile_schema (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 section text NOT NULL, fields text[] NOT NULL, PRIMARY KEY(workspace_id,section)
);
CREATE TABLE tenant.profile_source (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(), title text NOT NULL, url text, payload bytea,
 uploaded_by uuid, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 status text NOT NULL DEFAULT 'Queued', problem text, extracted text, PRIMARY KEY(workspace_id,id),
 FOREIGN KEY(workspace_id,uploaded_by) REFERENCES tenant.member
);
CREATE TABLE tenant.profile_entry (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(), section text NOT NULL, title text NOT NULL, data jsonb NOT NULL,
 evidence text NOT NULL, evidence_date date NOT NULL, source_id uuid,
 shareable boolean NOT NULL DEFAULT false, version integer NOT NULL DEFAULT 1,
 parent_id uuid, triggers jsonb NOT NULL DEFAULT '[]', related uuid[] DEFAULT '{}', active boolean DEFAULT true,
 signature_id uuid, embedding vector(1024), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(workspace_id,id), FOREIGN KEY(workspace_id,parent_id) REFERENCES tenant.profile_entry,
 FOREIGN KEY(workspace_id,source_id) REFERENCES tenant.profile_source,
 FOREIGN KEY(workspace_id,signature_id) REFERENCES tenant.profile_source
);
CREATE UNIQUE INDEX service_names ON tenant.profile_entry(workspace_id,lower(title)) WHERE section='Services';
CREATE TABLE tenant.profile_candidate (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(), source_id uuid NOT NULL, section text NOT NULL, field text NOT NULL,
 excerpt text NOT NULL, decision text DEFAULT 'Pending', reviewer uuid, entry_id uuid,
 PRIMARY KEY(workspace_id,id), FOREIGN KEY(workspace_id,source_id) REFERENCES tenant.profile_source,
 FOREIGN KEY(workspace_id,reviewer) REFERENCES tenant.member, FOREIGN KEY(workspace_id,entry_id) REFERENCES tenant.profile_entry
);
CREATE TABLE tenant.profile_policy (
 workspace_id uuid DEFAULT tenant.current_workspace() PRIMARY KEY REFERENCES platform.workspace,
 threshold integer CHECK(threshold BETWEEN 1 AND 100),enabled boolean NOT NULL DEFAULT false,
 provider text NOT NULL,model text,approved_by uuid, input_rate numeric,output_rate numeric,
 FOREIGN KEY(workspace_id,approved_by) REFERENCES tenant.member
);
CREATE TABLE tenant.service_match (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(),actor uuid NOT NULL,kind text NOT NULL,trigger_name text NOT NULL,
 body text NOT NULL,signal_id uuid REFERENCES platform.master_signal,created_at timestamptz DEFAULT clock_timestamp(),
 status text NOT NULL, candidates jsonb NOT NULL DEFAULT '[]', result jsonb NOT NULL DEFAULT '[]',
 override_id uuid,reason text,reviewed boolean DEFAULT false,
 PRIMARY KEY(workspace_id,id),FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,override_id) REFERENCES tenant.profile_entry
);
CREATE TABLE tenant.match_call (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(),created_at timestamptz DEFAULT clock_timestamp(),task_id uuid NOT NULL,item_id uuid NOT NULL,
 provider text,model text,request jsonb,response jsonb,problem text,input_tokens int,output_tokens int,cost numeric,
 PRIMARY KEY(workspace_id,id),FOREIGN KEY(workspace_id,task_id) REFERENCES tenant.service_match
);
CREATE TABLE tenant.profile_history (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id bigint GENERATED ALWAYS AS IDENTITY, at timestamptz DEFAULT clock_timestamp(),actor text,reason text,entity text,
 previous jsonb,current_value jsonb,PRIMARY KEY(workspace_id,id)
);
CREATE FUNCTION tenant.profile_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE omit text[]:=ARRAY['payload','extracted','embedding','request','response'];
BEGIN
 INSERT INTO tenant.profile_history(actor,reason,entity,previous,current_value)
 VALUES(current_setting('app.actor'),current_setting('app.reason'),TG_TABLE_NAME,to_jsonb(OLD)-omit,to_jsonb(NEW)-omit);
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['profile_schema','profile_source','profile_entry','profile_candidate','profile_policy','service_match','match_call','profile_history'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('GRANT SELECT ON tenant.%I TO signaliq_app',t);
  IF t<>'profile_history' THEN
   EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.profile_change()',t);
   EXECUTE format('GRANT INSERT,UPDATE ON tenant.%I TO signaliq_app',t);
  END IF;
 END LOOP;
END $$;
CREATE INDEX profile_pending ON tenant.profile_candidate(workspace_id,decision);
CREATE INDEX profile_changes ON tenant.profile_history(workspace_id,at DESC);
