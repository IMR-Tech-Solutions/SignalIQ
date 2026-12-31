CREATE TABLE tenant.project_client (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(),name text NOT NULL,name_key text NOT NULL,country text NOT NULL,country_key text NOT NULL,
 company_id uuid REFERENCES platform.company,created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(workspace_id,id),UNIQUE(workspace_id,name_key,country_key)
);
CREATE TABLE tenant.project(
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(),client_id uuid NOT NULL,title text NOT NULL,title_key text NOT NULL,
 year int CHECK(year BETWEEN 1000 AND 9999),permission text NOT NULL CHECK(permission IN ('Name the client','Anonymise','Do not reference')),
 service_id uuid, service_type text,industry text,sub_industry text,keywords text,geography text,
 inferred text[] NOT NULL DEFAULT '{}',locked_fields text[] NOT NULL DEFAULT '{}',
 embedding vector(1024) NOT NULL, source text NOT NULL,source_row integer NOT NULL,created_by uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 version int NOT NULL DEFAULT 1,state text NOT NULL DEFAULT 'Waiting',issue text,attempts integer DEFAULT 0,next_at timestamptz DEFAULT now(),
 PRIMARY KEY(workspace_id,id),UNIQUE NULLS NOT DISTINCT(workspace_id,client_id,title_key,year),
 FOREIGN KEY(workspace_id,client_id) REFERENCES tenant.project_client,
 FOREIGN KEY(workspace_id,service_id) REFERENCES tenant.profile_entry,
 FOREIGN KEY(workspace_id,created_by) REFERENCES tenant.member
);
CREATE INDEX project_queue ON tenant.project(workspace_id,next_at) WHERE state='Queued';
CREATE INDEX project_service ON tenant.project(workspace_id,service_id);
CREATE TABLE tenant.project_policy(
 workspace_id uuid DEFAULT tenant.current_workspace() PRIMARY KEY REFERENCES platform.workspace,
 enabled boolean DEFAULT false,provider text NOT NULL,model text,input_rate numeric,output_rate numeric,
 days integer CHECK(days BETWEEN 1 AND 3650),approved_by uuid,FOREIGN KEY(workspace_id,approved_by) REFERENCES tenant.member
);
CREATE TABLE tenant.project_call(
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id uuid DEFAULT gen_random_uuid(),created_at timestamptz DEFAULT clock_timestamp(),task_id uuid NOT NULL,item_id uuid NOT NULL,
 provider text,model text,request jsonb,response jsonb,problem text,input_tokens int,output_tokens int,cost numeric,
 PRIMARY KEY(workspace_id,id),FOREIGN KEY(workspace_id,item_id) REFERENCES tenant.project
);
CREATE FUNCTION tenant.project_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE omit text[]:=ARRAY['embedding','request','response'];
BEGIN
 INSERT INTO tenant.audit(actor,reason,entity,action,old_state,new_state)
 VALUES(current_setting('app.actor'),current_setting('app.reason'),TG_TABLE_NAME,TG_OP,to_jsonb(OLD)-omit,to_jsonb(NEW)-omit);
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['project_client','project','project_policy','project_call'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.project_change()',t);
  EXECUTE format('GRANT SELECT,INSERT ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON tenant.project,tenant.project_policy,tenant.project_client TO signaliq_app;

-- A name collision is held for review even if the country spelling differs.
CREATE FUNCTION tenant.already_client(cid uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT EXISTS(SELECT FROM tenant.project_client pc WHERE pc.company_id=cid OR
 pc.name_key IN (SELECT name_key FROM platform.company WHERE id=cid UNION ALL
 SELECT name_key FROM platform.company_alias WHERE company_id=cid))
$$;
