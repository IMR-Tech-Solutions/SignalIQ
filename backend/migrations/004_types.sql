SELECT set_config('app.actor','migration',true),set_config('app.reason','Initialize signal types',true);
CREATE TABLE platform.signal_type(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),name text NOT NULL,
 live integer, retired boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX type_title ON platform.signal_type(lower(name));
CREATE TABLE platform.type_version(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),type_id uuid NOT NULL REFERENCES platform.signal_type,
 version integer NOT NULL,definition jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),
 published_at timestamptz, UNIQUE(type_id,version)
);
ALTER TABLE platform.signal_type ADD FOREIGN KEY(id,live) REFERENCES platform.type_version(type_id,version);
CREATE TABLE tenant.type_switch(
 workspace_id uuid DEFAULT tenant.current_workspace() REFERENCES platform.workspace,
 type_id uuid REFERENCES platform.signal_type, enabled boolean NOT NULL,PRIMARY KEY(workspace_id,type_id)
);
ALTER TABLE tenant.type_switch ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant.type_switch FORCE ROW LEVEL SECURITY;
CREATE POLICY isolate ON tenant.type_switch USING(workspace_id=tenant.current_workspace()) WITH CHECK(workspace_id=tenant.current_workspace());
CREATE TRIGGER log AFTER INSERT OR UPDATE ON tenant.type_switch FOR EACH ROW EXECUTE FUNCTION tenant.record_change();
GRANT SELECT,INSERT,UPDATE ON tenant.type_switch TO signaliq_app;

CREATE TABLE platform.type_feedback(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),signal_id uuid NOT NULL REFERENCES platform.master_signal,
 kind text NOT NULL, verdict text NOT NULL CHECK(verdict IN ('Wrong type','Not a real signal')),
 reason text NOT NULL, created_at timestamptz DEFAULT clock_timestamp()
);
CREATE INDEX feedback_type ON platform.type_feedback(lower(kind),created_at DESC);
CREATE TABLE platform.classifier(
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),enabled boolean NOT NULL DEFAULT false,
 provider text NOT NULL DEFAULT 'OpenAI',model text, input_rate numeric,output_rate numeric,approved_by uuid,
 approved_at timestamptz
);
INSERT INTO platform.classifier DEFAULT VALUES;
CREATE TABLE platform.screening(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),mode text NOT NULL CHECK(mode IN ('Preview','Live','Test','Backfill')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),actor text NOT NULL,
 versions uuid[] NOT NULL,job_id uuid REFERENCES platform.read_job
);
CREATE INDEX screens_recent ON platform.screening(created_at DESC);
CREATE INDEX preview_screen ON platform.screening(job_id) WHERE job_id IS NOT NULL;
CREATE TABLE platform.screen_item(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),run_id uuid NOT NULL REFERENCES platform.screening,
 item_id uuid NOT NULL,position integer,source_id uuid REFERENCES platform.source,url text NOT NULL,
 title text NOT NULL,state text NOT NULL DEFAULT 'Queued',attempts integer NOT NULL DEFAULT 0,
 next_at timestamptz DEFAULT now(),note text,results jsonb NOT NULL DEFAULT '[]',
 finished_at timestamptz
);
CREATE INDEX screen_pending ON platform.screen_item(next_at) WHERE state='Queued';
CREATE INDEX screen_run ON platform.screen_item(run_id);
CREATE INDEX screen_done ON platform.screen_item(finished_at DESC);
CREATE TABLE platform.model_call(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 task_id uuid NOT NULL REFERENCES platform.screen_item,item_id uuid NOT NULL,provider text NOT NULL,model text NOT NULL,
 request jsonb NOT NULL,response jsonb,problem text,input_tokens int,output_tokens int,cost numeric
);
CREATE TABLE platform.type_cache(
 content_hash text NOT NULL,version_id uuid NOT NULL REFERENCES platform.type_version,
 call_id uuid REFERENCES platform.model_call,matches jsonb NOT NULL,PRIMARY KEY(content_hash,version_id)
);
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['signal_type','type_version','type_feedback','classifier','screening','screen_item','type_cache'] LOOP
  EXECUTE format('CREATE TRIGGER log AFTER INSERT OR UPDATE ON platform.%I FOR EACH ROW EXECUTE FUNCTION platform.record_change()',t);
  EXECUTE format('GRANT SELECT,INSERT ON platform.%I TO signaliq_app',t);
 END LOOP;
END $$;
GRANT UPDATE ON platform.signal_type,platform.classifier,platform.screen_item TO signaliq_app;
GRANT UPDATE(published_at) ON platform.type_version TO signaliq_app;
GRANT SELECT,INSERT ON platform.model_call TO signaliq_app;

-- Restore type-specific matches when the same item describes several different events.
CREATE INDEX signal_type_lookup ON platform.master_signal(lower(kind),type_version);
DO $seed$
 DECLARE d jsonb; uid uuid;
 BEGIN
 FOR d IN SELECT * FROM jsonb_array_elements($data$[
  {
    "name": "Merger and acquisition",
    "definition": "A transaction that combines businesses or transfers control of a business.",
    "include": "Signed, announced or closed mergers and acquisitions.",
    "exclude": "Speculation, minority investments without control and customer acquisition campaigns.",
    "keywords": [
      "acquire",
      "acquires",
      "acquired",
      "acquisition",
      "takeover",
      "merger",
      "merge",
      "merges",
      "buyout",
      "buys"
    ],
    "positive": [
      "[Buyer] acquires a controlling interest in [Target]"
    ],
    "negative": [
      "[Company] cuts customer acquisition costs"
    ],
    "fields": [
      {
        "name": "Acquirer",
        "type": "Text",
        "required": false
      },
      {
        "name": "Target",
        "type": "Text",
        "required": false
      },
      {
        "name": "Deal value",
        "type": "Text",
        "required": false
      },
      {
        "name": "Deal stage",
        "type": "Text",
        "required": false
      }
    ],
    "freshness": 90,
    "roles": [
      "Head of strategy",
      "Head of corporate development"
    ],
    "why": "A change of control can reshape market coverage. Integration planning can reveal overlaps in products and customers."
  },
  {
    "name": "Partnership",
    "definition": "Two or more organizations formally agree to work together.",
    "include": "Strategic alliances, joint ventures, research and distribution agreements.",
    "exclude": "Generic partner directory pages, hiring posts and unconfirmed discussions.",
    "keywords": [
      "partnership",
      "partner",
      "partners",
      "alliance",
      "collaborate",
      "collaboration",
      "joint venture",
      "teams up",
      "distribution agreement",
      "memorandum of understanding",
      "MoU"
    ],
    "positive": [
      "[Company] signs a distribution agreement with [Partner]"
    ],
    "negative": [
      "[Company] is hiring a partner manager"
    ],
    "fields": [
      {
        "name": "Partners",
        "type": "Text",
        "required": false
      },
      {
        "name": "Purpose",
        "type": "Text",
        "required": false
      },
      {
        "name": "Scope",
        "type": "Text",
        "required": false
      }
    ],
    "freshness": 90,
    "roles": [
      "Head of strategy",
      "Head of business development"
    ],
    "why": "A partnership can change access to buyers and channels. Its scope may alter competitive positioning."
  },
  {
    "name": "New product launch",
    "definition": "A named company introduces a new commercial offering.",
    "include": "Public launches, product introductions and general availability.",
    "exclude": "Rumours, maintenance updates and price promotions.",
    "keywords": [
      "launch",
      "launches",
      "launched",
      "introduces",
      "unveils",
      "rolls out",
      "debuts",
      "general availability",
      "new product"
    ],
    "positive": [
      "[Company] launches a new industrial sensor"
    ],
    "negative": [
      "[Company] offers a discount on existing models"
    ],
    "fields": [
      {
        "name": "Product",
        "type": "Text",
        "required": false
      },
      {
        "name": "Market",
        "type": "Text",
        "required": false
      },
      {
        "name": "Launch date",
        "type": "Text",
        "required": false
      }
    ],
    "freshness": 90,
    "roles": [
      "Head of marketing",
      "Head of product"
    ],
    "why": "A new offer can change the competitive set. The launch creates a need to understand adoption and buyer priorities."
  },
  {
    "name": "Geographical expansion or new facility",
    "definition": "A company enters a market or opens or commits to a physical facility.",
    "include": "New markets, offices, production lines, plants and distribution centres.",
    "exclude": "Speculative plans, routine maintenance and articles about market growth alone.",
    "keywords": [
      "expansion",
      "expands",
      "enters",
      "opens",
      "opened",
      "inaugurates",
      "new plant",
      "new facility",
      "new factory",
      "new office",
      "breaks ground",
      "production line"
    ],
    "positive": [
      "[Company] opens a new production facility in [City]"
    ],
    "negative": [
      "Analysts predict sector expansion"
    ],
    "fields": [
      {
        "name": "Location",
        "type": "Text",
        "required": false
      },
      {
        "name": "Facility type",
        "type": "Text",
        "required": false
      },
      {
        "name": "Stated investment",
        "type": "Text",
        "required": false
      },
      {
        "name": "Start date",
        "type": "Text",
        "required": false
      }
    ],
    "freshness": 90,
    "roles": [
      "CEO",
      "Managing director",
      "Head of expansion"
    ],
    "why": "A new location changes the addressable market and supply chain. Local competitors and distribution needs can differ."
  },
  {
    "name": "Funded startup or new business",
    "definition": "A new venture starts operating or a startup secures financing.",
    "include": "Venture funding rounds, seed investment and the creation of a new business.",
    "exclude": "Fundraising targets, established company refinancing and investment fund announcements.",
    "keywords": [
      "funding",
      "funded",
      "raises",
      "raised",
      "seed round",
      "series A",
      "series B",
      "financing",
      "startup",
      "start-up",
      "founded",
      "new venture",
      "new business"
    ],
    "positive": [
      "[Startup] raises a seed round led by [Investor]"
    ],
    "negative": [
      "[Fund] seeks new investments"
    ],
    "fields": [
      {
        "name": "Founders",
        "type": "Text",
        "required": false
      },
      {
        "name": "Funding round",
        "type": "Text",
        "required": false
      },
      {
        "name": "Amount",
        "type": "Text",
        "required": false
      },
      {
        "name": "Investors",
        "type": "Text",
        "required": false
      }
    ],
    "freshness": 90,
    "roles": [
      "Founder",
      "CEO"
    ],
    "why": "New capital can change hiring and growth plans. A young business may need to validate its first customer segments."
  }
]$data$::jsonb) LOOP
 INSERT INTO platform.signal_type(name) VALUES(d->>'name') RETURNING id INTO uid;
 INSERT INTO platform.type_version(type_id,version,definition,published_at) VALUES(uid,1,d,now());
 UPDATE platform.signal_type SET live=1 WHERE id=uid;
 INSERT INTO platform.signal_window(kind,freshness) VALUES(d->>'name',90) ON CONFLICT DO NOTHING;
 END LOOP;
 END $seed$;
