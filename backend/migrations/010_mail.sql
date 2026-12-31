-- Retain the original suppression table for addresses with a known contact.
-- A separate list also covers unknown addresses and domain-wide requests.
CREATE TABLE platform.mail_block(
 target text PRIMARY KEY CHECK(target=lower(target)),reason text NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER log AFTER INSERT ON platform.mail_block FOR EACH ROW EXECUTE FUNCTION platform.record_change();
GRANT SELECT,INSERT ON platform.mail_block TO signaliq_app;
CREATE OR REPLACE FUNCTION tenant.contact_suppressed(address text) RETURNS boolean
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT FROM platform.mail_block WHERE target=lower(address)
 OR target=split_part(lower(address),'@',2)
 OR (strpos(target,'@')=0 AND right(split_part(lower(address),'@',2),length(target)+1)='.'||target))
 OR EXISTS(SELECT FROM platform.suppression s JOIN platform.contact_email e USING(email)
 JOIN platform.provider p ON p.name=e.provider WHERE s.email=lower(address)
 AND (e.origin=tenant.current_workspace() OR p.reuse='Yes'))
$$;
CREATE TABLE tenant.mail_policy(
 workspace_id uuid DEFAULT tenant.current_workspace() PRIMARY KEY REFERENCES platform.workspace,
 options jsonb NOT NULL, version int NOT NULL DEFAULT 1
);
CREATE TABLE tenant.mailbox(
 workspace_id uuid DEFAULT tenant.current_workspace(), member_id uuid,
 address text NOT NULL, provider text NOT NULL, cipher bytea,
 selector text NOT NULL, signature text NOT NULL, reply_to text NOT NULL,
 connected_at timestamptz NOT NULL DEFAULT clock_timestamp(), version int NOT NULL DEFAULT 1,
 records jsonb NOT NULL,checked_at timestamptz DEFAULT clock_timestamp(), paused boolean NOT NULL DEFAULT false,
 validity bigint NOT NULL, cursor_uid bigint NOT NULL, synced_at timestamptz, problem text,
 PRIMARY KEY(workspace_id,member_id),UNIQUE(workspace_id,address),
 FOREIGN KEY(workspace_id,member_id) REFERENCES tenant.member
);
CREATE TABLE tenant.mail_sequence(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 signal_id uuid NOT NULL,version int NOT NULL,sender uuid NOT NULL,recipient text NOT NULL,company_id uuid NOT NULL,
 zone text NOT NULL, subject text NOT NULL,signature text NOT NULL,reply_to text NOT NULL,footer text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),state text NOT NULL DEFAULT 'Queued',
 reason text,first_sent timestamptz,updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(workspace_id,id),UNIQUE(workspace_id,signal_id,version),
 FOREIGN KEY(workspace_id,sender) REFERENCES tenant.mailbox,
 FOREIGN KEY(workspace_id,signal_id,version) REFERENCES tenant.email_draft
);
CREATE UNIQUE INDEX one_active_sequence ON tenant.mail_sequence(workspace_id,lower(recipient))
 WHERE state IN ('Queued','Active','Waiting','Review');
CREATE TABLE tenant.mail_step(
 workspace_id uuid DEFAULT tenant.current_workspace(),sequence_id uuid,day_offset int,
 scheduled_day int NOT NULL,due_at timestamptz,state text NOT NULL DEFAULT 'Pending',attempts int NOT NULL DEFAULT 0,
 PRIMARY KEY(workspace_id,sequence_id,day_offset),FOREIGN KEY(workspace_id,sequence_id) REFERENCES tenant.mail_sequence
);
CREATE TABLE tenant.mail_message(
 workspace_id uuid DEFAULT tenant.current_workspace(),sequence_id uuid,day_offset int,message_id text NOT NULL,
 actor uuid NOT NULL,signal_id uuid NOT NULL,version int NOT NULL,subject text NOT NULL,body text NOT NULL,
 reserved_at timestamptz NOT NULL DEFAULT clock_timestamp(),sent_at timestamptz,state text NOT NULL DEFAULT 'Submitting',
 PRIMARY KEY(workspace_id,sequence_id,day_offset), UNIQUE(workspace_id,message_id),
 FOREIGN KEY(workspace_id,sequence_id,day_offset) REFERENCES tenant.mail_step,
 FOREIGN KEY(workspace_id,signal_id,version) REFERENCES tenant.email_draft,
 FOREIGN KEY(workspace_id,actor) REFERENCES tenant.member
);
CREATE INDEX mail_quota ON tenant.mail_message(workspace_id,actor,reserved_at);
CREATE TABLE tenant.mail_reply(
 workspace_id uuid DEFAULT tenant.current_workspace(),sequence_id uuid,uid text,kind text NOT NULL,
 received_at timestamptz DEFAULT clock_timestamp(),from_address text,excerpt text,
 PRIMARY KEY(workspace_id,sequence_id,uid),FOREIGN KEY(workspace_id,sequence_id) REFERENCES tenant.mail_sequence
);
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['mail_policy','mailbox','mail_sequence','mail_step','mail_message','mail_reply'] LOOP
  EXECUTE format('ALTER TABLE tenant.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE tenant.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY isolate ON tenant.%I USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace())',t);
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.%I FOR EACH ROW EXECUTE FUNCTION tenant.contact_change()',t);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE ON tenant.%I TO signaliq_app',t);
 END LOOP;
END $$;
