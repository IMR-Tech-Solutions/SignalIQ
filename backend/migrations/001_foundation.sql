CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA platform;
CREATE SCHEMA tenant;

CREATE TABLE platform.workspace (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 slug text UNIQUE NOT NULL,
 name text NOT NULL
);
INSERT INTO platform.workspace(slug,name) VALUES ('imr','Introspective Market Research Pvt. Ltd.');

CREATE FUNCTION tenant.current_workspace() RETURNS uuid LANGUAGE sql STABLE AS $$
 SELECT nullif(current_setting('app.workspace',true),'')::uuid
$$;
CREATE TABLE tenant.role (
 workspace_id uuid NOT NULL DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 name text NOT NULL CHECK (name IN ('Executive','Manager','Admin')),
 PRIMARY KEY(workspace_id,name)
);
CREATE TABLE tenant.member (
 workspace_id uuid NOT NULL DEFAULT tenant.current_workspace(),
 id uuid NOT NULL DEFAULT gen_random_uuid(),
 name text NOT NULL,
 email text NOT NULL CHECK (email=lower(email)),
 password_hash text NOT NULL,
 must_change boolean NOT NULL DEFAULT true,
 role text NOT NULL,
 commercial_owner boolean NOT NULL DEFAULT false,
 platform_admin boolean NOT NULL DEFAULT false,
 active boolean NOT NULL DEFAULT true,
 PRIMARY KEY(workspace_id,id),
 UNIQUE(workspace_id,email),
 FOREIGN KEY(workspace_id,role) REFERENCES tenant.role,
 CHECK (NOT commercial_owner OR (role='Manager' AND active)),
 CHECK (NOT platform_admin OR role='Admin')
);
CREATE UNIQUE INDEX one_owner ON tenant.member(workspace_id) WHERE commercial_owner;
CREATE TABLE tenant.setting (
 workspace_id uuid PRIMARY KEY DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 timezone text NOT NULL DEFAULT 'Asia/Kolkata'
);
CREATE TABLE tenant.session (
 workspace_id uuid NOT NULL DEFAULT tenant.current_workspace(),
 id uuid NOT NULL DEFAULT gen_random_uuid(),
 member_id uuid NOT NULL,
 token_hash text NOT NULL UNIQUE,
 expires timestamptz NOT NULL DEFAULT now()+interval '12 hours',
 PRIMARY KEY(workspace_id,id),
 FOREIGN KEY(workspace_id,member_id) REFERENCES tenant.member
);
CREATE INDEX expired_sessions ON tenant.session(expires);
CREATE TABLE tenant.audit (
 workspace_id uuid NOT NULL DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 id bigint GENERATED ALWAYS AS IDENTITY,
 occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 actor text NOT NULL, reason text NOT NULL,
 entity text NOT NULL, action text NOT NULL,
 old_state jsonb, new_state jsonb,
 PRIMARY KEY(workspace_id,id)
);
CREATE FUNCTION tenant.record_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $$
DECLARE redact text[] := ARRAY['token_hash','password_hash'];
BEGIN
 INSERT INTO tenant.audit(actor, reason, entity, action, old_state, new_state)
 VALUES (current_setting('app.actor'), current_setting('app.reason'), TG_TABLE_NAME, TG_OP,
 to_jsonb(OLD)-redact, to_jsonb(NEW)-redact);
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['member','session','setting','role','audit'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING (workspace_id=tenant.current_workspace()) WITH CHECK (workspace_id=tenant.current_workspace())',t);
  IF t <> 'audit' THEN
   EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE OR DELETE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.record_change()',t);
  END IF;
 END LOOP;
END $$;
SELECT set_config('app.workspace',id::text,true) FROM platform.workspace WHERE slug='imr';
SELECT set_config('app.actor','system',true),set_config('app.reason','Initialize IMR',true);
INSERT INTO tenant.role(name) VALUES ('Executive'),('Manager'),('Admin');
INSERT INTO tenant.setting DEFAULT VALUES;
GRANT USAGE ON SCHEMA platform,tenant TO signaliq_app;
GRANT SELECT ON platform.workspace,tenant.role,tenant.member,tenant.setting,tenant.session TO signaliq_app;
GRANT INSERT, UPDATE ON tenant.member TO signaliq_app;
GRANT UPDATE ON tenant.setting TO signaliq_app;
GRANT INSERT,DELETE ON tenant.session TO signaliq_app;
