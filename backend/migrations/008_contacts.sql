CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TABLE tenant.contact_provider (
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 name text REFERENCES platform.provider, enabled boolean NOT NULL DEFAULT false,
 can_find boolean NOT NULL, can_verify boolean NOT NULL,priority int NOT NULL CHECK(priority>0),
 credit_cap numeric NOT NULL CHECK(credit_cap>=0),cipher bytea,version int NOT NULL DEFAULT 1,
 PRIMARY KEY(workspace_id,name)
);
CREATE TABLE tenant.provider_call (
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 provider text NOT NULL,signal_id uuid NOT NULL,actor uuid NOT NULL,operation text NOT NULL,
 started_at timestamptz DEFAULT clock_timestamp(),finished_at timestamptz, http_status int,
 reserved numeric NOT NULL,credits numeric,unit text,outcome text DEFAULT 'Reserved',
 PRIMARY KEY(workspace_id,id),FOREIGN KEY(workspace_id,provider) REFERENCES tenant.contact_provider,
 FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member,
 FOREIGN KEY(workspace_id,signal_id) REFERENCES tenant.workspace_signal
);
CREATE INDEX provider_month ON tenant.provider_call(workspace_id,provider,started_at DESC);
CREATE TABLE tenant.signal_contact (
 workspace_id uuid DEFAULT tenant.current_workspace(),signal_id uuid,email text REFERENCES platform.contact_email,
 actor uuid NOT NULL,decision text NOT NULL CHECK(decision IN ('Selected','Risk accepted','Skipped')),
 observation_id uuid NOT NULL REFERENCES platform.email_verification,decided_at timestamptz DEFAULT clock_timestamp(),
 PRIMARY KEY(workspace_id,signal_id,email),
 FOREIGN KEY(workspace_id,signal_id) REFERENCES tenant.workspace_signal,
 FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member
);
CREATE UNIQUE INDEX chosen_contact ON tenant.signal_contact(workspace_id,signal_id) WHERE decision<>'Skipped';
CREATE FUNCTION tenant.contact_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 INSERT INTO tenant.audit(actor,reason,entity,action,old_state,new_state)
 VALUES(current_setting('app.actor'),current_setting('app.reason'),TG_TABLE_NAME,TG_OP,to_jsonb(OLD)-'cipher',to_jsonb(NEW)-'cipher');
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['contact_provider','provider_call','signal_contact'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE OR DELETE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.contact_change()',t);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT DELETE ON tenant.signal_contact TO signaliq_app;

-- Resolve a single visible address without granting access to the suppression list.
CREATE FUNCTION tenant.contact_suppressed(address text) RETURNS boolean
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(
   SELECT FROM platform.suppression s JOIN platform.contact_email e USING(email)
   JOIN platform.provider p ON p.name=e.provider
   WHERE s.email=address AND (e.origin=tenant.current_workspace() OR p.reuse='Yes')
 )
$$;
REVOKE ALL ON FUNCTION tenant.contact_suppressed(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tenant.contact_suppressed(text) TO signaliq_app;
