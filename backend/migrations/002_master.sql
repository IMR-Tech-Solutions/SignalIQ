CREATE TABLE platform.match_policy(
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 days int NOT NULL DEFAULT 7 CHECK(days BETWEEN 0 AND 365),
 review_at int NOT NULL DEFAULT 70 CHECK(review_at BETWEEN 1 AND 100),
 merge_at int NOT NULL DEFAULT 95 CHECK(merge_at BETWEEN review_at AND 101),
 verify_days int NOT NULL DEFAULT 90 CHECK(verify_days BETWEEN 1 AND 3650)
);
INSERT INTO platform.match_policy DEFAULT VALUES;

CREATE TABLE platform.company(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), legal_name text NOT NULL,
 common_name text, name_key text NOT NULL,country text NOT NULL,
 domain text UNIQUE,city text,industry text,sub_industry text,size_band text,
 linkedin text,parent_id uuid REFERENCES platform.company,source text NOT NULL,
 external_id text,last_synced_at timestamptz, CHECK(parent_id<>id)
);
CREATE UNIQUE INDEX company_identity ON platform.company(name_key,lower(country));
CREATE TABLE platform.company_alias(
 company_id uuid REFERENCES platform.company,alias text NOT NULL,name_key text NOT NULL,
 PRIMARY KEY(company_id,name_key)
);
CREATE INDEX alias_key ON platform.company_alias(name_key);

CREATE TABLE platform.provider(
 name text PRIMARY KEY, reuse text NOT NULL DEFAULT 'Unchecked' CHECK(reuse IN ('Yes','No','Unchecked'))
);
INSERT INTO platform.provider(name) VALUES ('Manual'),('Hunter.io'),('Apollo'),('Prospeo');
CREATE UNIQUE INDEX provider_name ON platform.provider(lower(name));
CREATE TABLE platform.contact(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), company_id uuid NOT NULL REFERENCES platform.company,
 full_name text NOT NULL, name_key text NOT NULL,first_name text,last_name text,title text,
 role text,seniority text,department text,phone text,linkedin text,country text,
 source text NOT NULL,external_id text,last_synced_at timestamptz,
 UNIQUE(company_id,name_key)
);
CREATE TABLE platform.contact_email(
 email text PRIMARY KEY CHECK(email=lower(email)),
 contact_id uuid NOT NULL REFERENCES platform.contact,
 origin uuid NOT NULL DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 provider text NOT NULL REFERENCES platform.provider,found date NOT NULL,
 provider_confidence int CHECK(provider_confidence BETWEEN 0 AND 100),
 status text NOT NULL CHECK(status IN ('Unverified','Valid','Risky','Invalid','Bounced','Opted out')),
 verified date,verifier text,source text NOT NULL
);
CREATE INDEX email_person ON platform.contact_email(contact_id);
CREATE TABLE platform.email_verification(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),email text NOT NULL REFERENCES platform.contact_email,
 observed_at timestamptz NOT NULL DEFAULT clock_timestamp(),provider text NOT NULL,
 found date NOT NULL,provider_confidence int,status text NOT NULL,verified date,verifier text,source text NOT NULL
);
CREATE INDEX verification_address ON platform.email_verification(email,observed_at DESC);
CREATE TABLE platform.suppression(
 email text PRIMARY KEY REFERENCES platform.contact_email,reason text NOT NULL,
 recorded_at timestamptz DEFAULT clock_timestamp()
);
ALTER TABLE platform.contact_email ENABLE ROW LEVEL SECURITY;
ALTER TABLE platform.contact_email FORCE ROW LEVEL SECURITY;
CREATE POLICY email_access ON platform.contact_email USING(
 origin=tenant.current_workspace() OR EXISTS (
 SELECT FROM platform.provider p WHERE p.name=provider AND p.reuse='Yes')
);
ALTER TABLE platform.email_verification ENABLE ROW LEVEL SECURITY;
ALTER TABLE platform.email_verification FORCE ROW LEVEL SECURITY;
CREATE POLICY verification_access ON platform.email_verification USING(
 EXISTS(SELECT FROM platform.contact_email e WHERE e.email=email_verification.email)
);
CREATE TABLE tenant.contact_activity(
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 contact_id uuid REFERENCES platform.contact,last_contacted date NOT NULL,PRIMARY KEY(workspace_id,contact_id)
);
CREATE TABLE tenant.segment(
 workspace_id uuid DEFAULT tenant.current_workspace(),member_id uuid,
 name text,filters jsonb NOT NULL,PRIMARY KEY(workspace_id,member_id,name),
 FOREIGN KEY(workspace_id,member_id) REFERENCES tenant.member
);
CREATE TABLE platform.signal_window(
 kind text PRIMARY KEY, freshness int NOT NULL CHECK(freshness BETWEEN 1 AND 36500)
);
CREATE TABLE platform.master_signal(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),company_id uuid NOT NULL REFERENCES platform.company,
 kind text NOT NULL REFERENCES platform.signal_window,type_version int,
 headline text NOT NULL,summary text NOT NULL,event_date date NOT NULL,
 confidence text NOT NULL CHECK(confidence IN ('Low','Medium','High')),
 state text NOT NULL DEFAULT 'New' CHECK(state IN ('New','Active','Archived')),
 custom jsonb NOT NULL,embedding vector(1024) NOT NULL
);
CREATE INDEX signal_key ON platform.master_signal(company_id,kind,event_date);
CREATE INDEX event_time ON platform.master_signal(event_date DESC);
CREATE TABLE platform.signal_source(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),signal_id uuid NOT NULL REFERENCES platform.master_signal,
 url text NOT NULL,canonical text NOT NULL,digest text NOT NULL,observation jsonb NOT NULL,
 added_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(signal_id,canonical,digest)
);
CREATE INDEX by_url ON platform.signal_source(canonical);
CREATE INDEX by_hash ON platform.signal_source(digest);
CREATE TABLE platform.duplicate_review(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),candidate_id uuid NOT NULL REFERENCES platform.master_signal,
 incoming jsonb NOT NULL, canonical text NOT NULL,digest text NOT NULL,
 similarity float, reason text NOT NULL,decision boolean,result_id uuid REFERENCES platform.master_signal,
 decided_by uuid,decided_at timestamptz,created_at timestamptz DEFAULT now()
);
CREATE INDEX pending_match ON platform.duplicate_review(canonical,digest) WHERE decision IS NULL;

CREATE TABLE platform.change_log(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,occurred_at timestamptz DEFAULT clock_timestamp(),
 actor text NOT NULL,reason text NOT NULL,entity text NOT NULL, action text NOT NULL,
 old_state jsonb,new_state jsonb
);
CREATE FUNCTION platform.record_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 INSERT INTO platform.change_log(actor,reason,entity,action,old_state,new_state)
 VALUES(current_setting('app.actor'),current_setting('app.reason'),TG_TABLE_NAME,TG_OP,
 to_jsonb(OLD)-'embedding',to_jsonb(NEW)-'embedding');
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['company','company_alias','contact','contact_email','provider','email_verification',
 'suppression','master_signal','signal_source','signal_window','duplicate_review','match_policy'] LOOP
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE OR DELETE ON platform.%I FOR EACH ROW EXECUTE FUNCTION platform.record_change()',t);
  EXECUTE format('GRANT SELECT, INSERT ON platform.%I TO signaliq_app',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['segment','contact_activity'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING (workspace_id=tenant.current_workspace()) WITH CHECK (workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE OR DELETE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.record_change()',t);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON platform.company,platform.contact,platform.contact_email,platform.provider,
 platform.master_signal,platform.duplicate_review,platform.match_policy,platform.signal_window TO signaliq_app;
REVOKE SELECT ON platform.suppression FROM signaliq_app;
