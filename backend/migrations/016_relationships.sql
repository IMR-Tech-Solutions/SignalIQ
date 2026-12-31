CREATE TABLE tenant.relationship(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),
 company_id uuid NOT NULL REFERENCES platform.company,contact_id uuid NOT NULL REFERENCES platform.contact,
 service_id uuid,segment text NOT NULL,strength text NOT NULL,history text,discussed date,details jsonb NOT NULL,
 created_at timestamptz DEFAULT now(),updated_at timestamptz DEFAULT now(),
 PRIMARY KEY(workspace_id,id), UNIQUE(workspace_id,contact_id),
 FOREIGN KEY(workspace_id,service_id) REFERENCES tenant.profile_entry);
CREATE TABLE tenant.import_issue(
 workspace_id uuid DEFAULT tenant.current_workspace(),id uuid DEFAULT gen_random_uuid(),fields jsonb NOT NULL,
 problem text NOT NULL, resolved boolean DEFAULT false,created_at timestamptz DEFAULT now(),
 PRIMARY KEY(workspace_id,id),UNIQUE(workspace_id,fields));
ALTER TABLE tenant.workspace_signal DROP COLUMN original_signal,
 ADD COLUMN relationship_id uuid,ADD FOREIGN KEY(workspace_id,relationship_id) REFERENCES tenant.relationship,
 ADD CHECK(relationship_id IS NULL OR partner_id IS NULL);
ALTER TABLE tenant.workspace_signal ADD COLUMN original_signal uuid GENERATED ALWAYS AS
 (CASE WHEN partner_id IS NULL AND relationship_id IS NULL THEN signal_id END) STORED REFERENCES platform.master_signal;
CREATE OR REPLACE FUNCTION tenant.already_client(cid uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT EXISTS(SELECT FROM tenant.project_client pc WHERE pc.company_id=cid OR
 pc.name_key IN (SELECT name_key FROM platform.company WHERE id=cid UNION ALL
 SELECT name_key FROM platform.company_alias WHERE company_id=cid))
 OR EXISTS(SELECT FROM tenant.relationship WHERE company_id=cid AND segment IN ('Previous client','Inactive international client'))
 OR EXISTS(SELECT FROM tenant.deal WHERE company_id=cid AND stage IN ('Signed','Delivery handover','Delivered'))
$$;

ALTER TABLE tenant.relationship ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.relationship FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.relationship USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.relationship TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.relationship FOR EACH ROW EXECUTE FUNCTION tenant.project_change();

ALTER TABLE tenant.import_issue ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.import_issue FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.import_issue USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT,UPDATE ON tenant.import_issue TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.import_issue FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
