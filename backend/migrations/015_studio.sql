CREATE TABLE tenant.studio_call (LIKE tenant.match_call INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES,
 FOREIGN KEY(workspace_id,item_id) REFERENCES tenant.deal);
CREATE TABLE tenant.proposal(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 deal_id uuid, kind text,ref text,version integer, content jsonb NOT NULL, actor uuid,
 at timestamptz DEFAULT clock_timestamp(), approved_by uuid,approved_at timestamptz,
 shared_at timestamptz,expires date, token text,passcode text,revoked boolean DEFAULT false,
 PRIMARY KEY(workspace_id,id), UNIQUE(workspace_id,deal_id,kind,version),
 UNIQUE(workspace_id,token), FOREIGN KEY(workspace_id,deal_id) REFERENCES tenant.deal
);
CREATE TABLE tenant.dispatch(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 doc_id uuid NOT NULL, step int NOT NULL, actor uuid, recipient text, zone text,body text,
 state text DEFAULT 'Queued', reason text, reserved_at timestamptz,sent_at timestamptz,
 PRIMARY KEY(workspace_id,id), UNIQUE(workspace_id,doc_id,step), FOREIGN KEY(workspace_id,doc_id) REFERENCES tenant.proposal
);
CREATE TABLE tenant.costing(
 workspace_id uuid DEFAULT tenant.current_workspace(),doc_id uuid, data jsonb,
 PRIMARY KEY(workspace_id,doc_id), FOREIGN KEY(workspace_id,doc_id) REFERENCES tenant.proposal
);
CREATE TABLE tenant.winning_history(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 data jsonb,confirmed_by uuid, PRIMARY KEY(workspace_id,id)
);

ALTER TABLE tenant.studio_call ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.studio_call FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.studio_call USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.studio_call TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.studio_call FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.proposal ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.proposal FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.proposal USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.proposal TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.proposal FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.dispatch ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.dispatch FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.dispatch USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.dispatch TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.dispatch FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.costing ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.costing FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.costing USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.costing TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.costing FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.winning_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.winning_history FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.winning_history USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.winning_history TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.winning_history FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
