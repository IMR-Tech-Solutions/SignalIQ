CREATE TABLE tenant.ledger(
 workspace_id uuid DEFAULT tenant.current_workspace(), id uuid DEFAULT gen_random_uuid(),
 deal_id uuid NOT NULL,kind text NOT NULL CHECK(kind IN ('Booking','Invoice','Payment')),
 ref text NOT NULL, day date NOT NULL, amount numeric(18,2) NOT NULL CHECK(amount>0),milestone text NOT NULL,
 PRIMARY KEY(workspace_id,id), UNIQUE(workspace_id,deal_id,kind,ref),
 FOREIGN KEY(workspace_id,deal_id) REFERENCES tenant.deal
);
CREATE UNIQUE INDEX single_booking ON tenant.ledger(workspace_id,deal_id) WHERE kind='Booking';

ALTER TABLE tenant.ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.ledger FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.ledger USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
GRANT SELECT,INSERT ON tenant.ledger TO signaliq_app;
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.ledger FOR EACH ROW EXECUTE FUNCTION tenant.project_change();
