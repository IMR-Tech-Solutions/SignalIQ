CREATE TABLE tenant.mail_health(workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 member_id uuid,domain text,records jsonb,reason text,at timestamptz DEFAULT clock_timestamp(),PRIMARY KEY(workspace_id,id));
CREATE TABLE tenant.reply_review(workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 sequence_id uuid,uid text,kind text,data jsonb,actor text,at timestamptz DEFAULT clock_timestamp(),PRIMARY KEY(workspace_id,id),
 FOREIGN KEY(workspace_id,sequence_id,uid) REFERENCES tenant.mail_reply);

ALTER TABLE tenant.mail_health ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.mail_health FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.mail_health USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.mail_health TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.mail_health FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.reply_review ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.reply_review FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.reply_review USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.reply_review TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.reply_review FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
