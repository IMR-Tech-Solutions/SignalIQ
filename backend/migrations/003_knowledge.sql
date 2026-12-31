CREATE TABLE platform.fetch_policy(
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 retention_days integer NOT NULL DEFAULT 180 CHECK(retention_days BETWEEN 1 AND 3650)
);
INSERT INTO platform.fetch_policy DEFAULT VALUES;
CREATE TABLE platform.source_group(
 name text PRIMARY KEY CHECK(length(trim(name))>0)
);
CREATE TABLE platform.source(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), url text UNIQUE NOT NULL,
 name text NOT NULL, kind text NOT NULL, group_name text REFERENCES platform.source_group,
 tags text[] NOT NULL DEFAULT '{}', industries text[] NOT NULL DEFAULT '{}',
 geographies text[] NOT NULL DEFAULT '{}', signal_types text[] NOT NULL DEFAULT '{}',
 partner boolean NOT NULL DEFAULT false, priority integer NOT NULL CHECK(priority BETWEEN 1 AND 5),
 hours integer NOT NULL CHECK(hours IN (1,6,24,168)),
 status text NOT NULL CHECK(status IN ('Active','Manual only','Failing','Paused')),
 created_at timestamptz NOT NULL DEFAULT now(),last_success timestamptz,
 next_fetch timestamptz,last_manual timestamptz,failures int NOT NULL DEFAULT 0,
 etag text, modified text, item_count bigint NOT NULL DEFAULT 0, last_error text
);
CREATE INDEX source_due ON platform.source(next_fetch) WHERE status IN ('Active','Failing');
CREATE TABLE platform.read_job(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),url text NOT NULL,source_id uuid REFERENCES platform.source,
 purpose text NOT NULL CHECK(purpose IN ('Preview','Once','Scheduled','Fetch now')),
 state text NOT NULL DEFAULT 'Queued' CHECK(state IN
 ('Queued','Reading','Ready','Manual only','Failed','Saved','Complete','Cancelled','Expired')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),started_at timestamptz,finished_at timestamptz,
 actor text NOT NULL,kind text,preview jsonb,offers jsonb,problem text,dispatched_at timestamptz,lease uuid
);
CREATE INDEX fetch_queue ON platform.read_job(created_at) WHERE state='Queued';
CREATE UNIQUE INDEX one_fetch ON platform.read_job(url) WHERE state IN ('Queued','Reading');
CREATE UNIQUE INDEX one_preview ON platform.read_job(url) WHERE purpose='Preview' AND state IN ('Ready','Manual only');
CREATE TABLE platform.raw_item(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), content_hash text NOT NULL UNIQUE,
 title text NOT NULL,body text NOT NULL,language text,published date,fetched_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX retention ON platform.raw_item(fetched_at);
CREATE TABLE platform.item_origin(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), item_id uuid NOT NULL REFERENCES platform.raw_item ON DELETE CASCADE,
 source_id uuid REFERENCES platform.source, url text NOT NULL, fetched_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE NULLS NOT DISTINCT(item_id,source_id,url)
);
CREATE INDEX item_sources ON platform.item_origin(source_id,item_id);
CREATE TABLE platform.fetch_log(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),job_id uuid REFERENCES platform.read_job,
 source_id uuid REFERENCES platform.source, url text NOT NULL,purpose text NOT NULL,
 at timestamptz NOT NULL DEFAULT clock_timestamp(),method text NOT NULL,
 http_status int,found int NOT NULL,added int NOT NULL,error text,requests jsonb NOT NULL DEFAULT '[]'
);
CREATE INDEX fetch_history ON platform.fetch_log(source_id,at DESC);
CREATE INDEX latest_fetch ON platform.fetch_log(at DESC);
CREATE TABLE tenant.source_notice(
 workspace_id uuid DEFAULT tenant.current_workspace(),member_id uuid,
 id uuid DEFAULT gen_random_uuid(),source_id uuid NOT NULL REFERENCES platform.source,
 created_at timestamptz DEFAULT now(),message text NOT NULL,read_at timestamptz,
 PRIMARY KEY(workspace_id,member_id,id),
 FOREIGN KEY(workspace_id,member_id) REFERENCES tenant.member
);
ALTER TABLE tenant.source_notice ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.source_notice FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.source_notice USING(workspace_id=tenant.current_workspace())
WITH CHECK(workspace_id=tenant.current_workspace());
CREATE TRIGGER log AFTER INSERT OR UPDATE OR DELETE ON tenant.source_notice FOR EACH ROW EXECUTE FUNCTION tenant.record_change();
GRANT SELECT,INSERT,UPDATE ON tenant.source_notice TO signaliq_app;
-- Audit state changes without retaining copies of expired article text or preview payloads.
CREATE FUNCTION platform.log_ingestion() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 INSERT INTO platform.change_log(actor,reason,entity,action,old_state,new_state)
 VALUES(current_setting('app.actor'),current_setting('app.reason'),TG_TABLE_NAME,TG_OP,
 to_jsonb(OLD)-'preview'-'body',to_jsonb(NEW)-'preview'-'body');
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['source','source_group','read_job','raw_item','item_origin','fetch_policy'] LOOP
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE OR DELETE ON platform.%I FOR EACH ROW EXECUTE FUNCTION platform.log_ingestion()',t);
  EXECUTE format('GRANT SELECT,INSERT ON platform.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON platform.source,platform.read_job,platform.fetch_policy TO signaliq_app;
GRANT SELECT,INSERT ON platform.fetch_log TO signaliq_app;
GRANT UPDATE(source_id,added) ON platform.fetch_log TO signaliq_app;
GRANT DELETE ON platform.raw_item TO signaliq_app;
