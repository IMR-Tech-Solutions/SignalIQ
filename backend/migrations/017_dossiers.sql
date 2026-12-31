CREATE TABLE tenant.dossier_call (LIKE tenant.match_call INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES, FOREIGN KEY(item_id) REFERENCES platform.company);
CREATE TABLE tenant.finding(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),company_id uuid REFERENCES platform.company NOT NULL,
 field text NOT NULL,val text NOT NULL,source text NOT NULL,published date,excerpt text NOT NULL,confidence text NOT NULL,
 status text NOT NULL,contact_id uuid REFERENCES platform.contact,actor text NOT NULL,at timestamptz DEFAULT now(),material boolean DEFAULT false,
 PRIMARY KEY(workspace_id,id));
CREATE INDEX dossier_lookup ON tenant.finding(workspace_id,company_id,field);
CREATE TABLE tenant.research(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),company_id uuid REFERENCES platform.company NOT NULL,
 scope text,source text,body text,at timestamptz DEFAULT now(),state text,external boolean DEFAULT false, ai boolean DEFAULT false,
 PRIMARY KEY(workspace_id,id));
CREATE INDEX research_lookup ON tenant.research(workspace_id,company_id,at);

ALTER TABLE tenant.dossier_call ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.dossier_call FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.dossier_call USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.dossier_call TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.dossier_call FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.finding ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.finding FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.finding USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.finding TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.finding FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.research ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.research FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.research USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.research TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.research FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
-- Only explicitly verified public URL evidence may be published by a platform administrator.
CREATE TABLE platform.public_finding (
 id uuid DEFAULT gen_random_uuid() PRIMARY KEY,company_id uuid NOT NULL REFERENCES platform.company,
 field text NOT NULL,val text NOT NULL,source text NOT NULL,published date,excerpt text NOT NULL,confidence text NOT NULL,
 status text NOT NULL DEFAULT 'Confirmed',contact_id uuid CHECK(contact_id IS NULL),
 actor text DEFAULT 'Directory',at timestamptz DEFAULT now(),material boolean DEFAULT false);
CREATE INDEX public_lookup ON platform.public_finding(company_id,field);
CREATE TRIGGER log AFTER INSERT OR UPDATE ON platform.public_finding FOR EACH ROW EXECUTE FUNCTION platform.record_change();
GRANT SELECT,INSERT,UPDATE ON platform.public_finding TO signaliq_app;
