ALTER TABLE tenant.route ADD FOREIGN KEY(workspace_id,asset_id) REFERENCES tenant.work_item;
CREATE INDEX work_company ON tenant.work_item(workspace_id,company_id,kind);
