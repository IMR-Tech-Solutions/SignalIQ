# SignalIQ · Stages 1–28

IMR's private sales workspace. This release covers access, workspace configuration, audit storage and background processing, the shared master database, Knowledge Centre, versioned signal types, the Company Profile, the Project Database and Signal Engine steps 1–9, follow-up sequences, the Partner Engine, sales handoff, commercial pipeline, targeting, Proposal Studio and Growth. The worker reads public source URLs from Platform Admins and public profile pages from Managers and Admins. Email delivery is off by default. Stage 10 adds explicit scheduling from a connected mailbox. Classification stays off until an administrator configures and enables a model.

## Run on Windows with the installed PostgreSQL 17

Docker Desktop runs the app, worker, scheduler and Redis. Data lives in the `signaliq` database of the PostgreSQL 17 service on this computer. Use PowerShell in the project folder.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-local.ps1   # once; asks for the postgres password
docker compose up -d --build
docker compose exec app python bootstrap.py                        # once; creates the first administrator
```

Open http://localhost:3000. Later starts need only `docker compose up -d`; `docker compose stop` stops the app. The setup script creates a private .env, the database and two restricted roles: `signaliq_owner` runs migrations and `signaliq_app` serves requests. The postgres password is never saved. Do not run setup.py for this setup.

`scripts\backup.ps1` writes a dump to `backups\` and removes its own dumps older than 14 days. Copy dumps and .env to another device.

Similarity search uses pgvector if the server offers it at the first migration. Otherwise it uses `backend/vector_fallback.sql`, which gives the same exact cosine results more slowly, at a few milliseconds per compared record. The choice is permanent for that database.

For a public server follow LAUNCH.md. It uses the HTTPS gateway and the database container.

## Start locally

Use Docker with Compose v2 and Python 3. Run from the project directory.

```sh
python3 setup.py
docker compose up -d --build
docker compose exec app python bootstrap.py
```

The first command creates a private .env with random service credentials. Run it only once and keep that file with your local installation. The last command prompts for the first IMR administrator's name, email and password (12–256 characters). It refuses to run if accounts already exist. There are no default logins. Open http://localhost:3000 and sign in. For subsequent starts use `docker compose up -d`. To stop, use `docker compose down`. The named database and Redis volumes survive shutdown.

The web container serves the exported Next.js client and the FastAPI routes on one origin. Only the loopback port is published. Set PORT in .env to change it. This configuration is for local use. Before any deployment configure HTTPS and SECURE_COOKIE=true, restrict network access, back up both credentials and data, and arrange account recovery. Never share .env or resolved Compose configurations.

## Review checklist

1. Sign in as Admin. Check **Settings** for the time zone and pgvector version. Change the time zone, refresh and verify persistence. Scheduled jobs should report Running after the first minute. Reload Settings to check again.
2. Under **Team**, create an Executive and a Manager using unique temporary passwords. Designate the Manager as commercial owner. Transfer ownership to another Manager and verify only one owner appears. No mail is sent. Deliver credentials privately.
3. Use separate browser profiles to sign in as each user. They must replace temporary passwords. Executives can view their workspace and account. Managers can also view the team. Only Admins can change access and settings. IMR Admins also have Platform Admin privileges. Another Admin must change your own role.
4. Disable a signed-in member or change their role. Their next authenticated request should require sign-in. Verify sign-out invalidates the session. There is no public registration or self-service recovery.
5. Check `docker compose ps -a` and `docker compose logs --tail=30 scheduler worker`. The migration process exits successfully. Beat sends a maintenance task every minute. The worker deletes expired sessions and refreshes a three-minute Redis heartbeat. Transient database or Redis errors retry with backoff and jitter.

## Engineering notes

- Python 3.12, FastAPI, Argon2id, PostgreSQL 17 with pgvector, Celery and Redis. Next.js, TypeScript and Tailwind compile into static assets. No external fonts or CDN at runtime.
- The migration service alone gets database administrator credentials. Numbered SQL files run transactionally under an advisory lock. The runtime role cannot bypass row-level security. V1 selects IMR server-side. Every tenant table uses workspace_id with forced row policies, including composite membership references. The shared platform schema holds the workspace registry. No client workspace UI exists.
- Server sessions last 12 hours. Only token hashes are stored. The API requires a custom header on mutations and does not enable cross-origin access. Login attempts are throttled per email. Password and access changes revoke prior sessions.
- Audit triggers record the actor, timestamp, old and new state, operation and reason, omitting password and token hashes. The runtime role cannot edit the audit table. The audit viewer belongs to Stage 12.
- To run the integration tests after startup use `docker compose --profile test run --build --rm test`. Use a dedicated local cluster. Tests create a temporary database, verify repeat migrations, session expiry, role restrictions, audit redaction and cross-workspace isolation, then drop their temporary database. They use a separate Redis database.
- Every push to GitHub runs three checks from `.github/workflows/checks.yml`: the integration tests with the command above, `ruff check .` and the web build. They need no repository secrets. Merge a branch only when all three pass. Tests that generate a draft call `generate` in `tests/test_drafts.py`, which waits out the one-request-a-second drafting limit.
- Settings entries marked Planned have no credentials or connections. Further sales modules, dashboards and audit views follow the specification's later stages.

## Stage 2 · Master database

**Upgrade from Stage 1.** Keep the existing .env and named volumes. Back up the database before upgrading. From the same project directory run `docker compose up -d --build`. The migration runner skips previously applied versions. Sign in with your existing Admin account. Only new installations need setup and bootstrap.

**Review roles.** IMR Platform Admins can add and merge master records, decide duplicate reviews, change provider reuse and matching rules, and archive or restore signals. Other signed-in users can search and export, view histories and save their own contact segments. No live example companies, contacts or sales events are seeded. Use test data in a disposable local installation.

1. Under **Master database → Companies**, enter a company with its source. Repeat with another spelling and the same domain. Check the company details for the alternate name. Normalization tries the domain first, then name plus country. Contradictory identifiers are blocked for correction.
2. Add a contact with a source and a discovery date for any email. Enter international phone numbers starting with +. Repeat with a different case for the same email. Check the email history. Old verification observations stay in history. Verified records older than 90 days are marked for another check. Bounces and opt-outs stay blocked even after later valid observations. A person can have several email addresses. Contact search and exports show one row per address, or a single row without an email.
3. Search contacts by role, company, seniority, industry, country, verification status, provider, next step or last-contact date. Save a segment, clear the filters, then reapply it. The segment is scoped to your workspace and account. Last contact is workspace-specific. In **Rules**, email sharing across workspaces is disabled unless the provider is marked Yes. No workspace switcher is provided.
4. Add a signal with a company, headline, summary, date, confidence, source URL, type and freshness in days. Use a type from the library or enter a manual type. The first entry sets that type's freshness. The status becomes Stale when the event age exceeds that window. Archived signals remain searchable. Click a company for its chronological signal history, newest first.
5. Try another source for the same company, event type and date. Confirm a single event, both sources, earliest date and higher confidence. Replaying the same URL does not repeatedly increase confidence. The three matching passes run in order within the named company. A single article can mention several companies.
   - Exact source URL or content hash. Manual entries default to a hash of normalized headline and summary. The ingestion API also accepts a SHA-256 content hash.
   - Same type within seven days, inclusive.
   - Cosine similarity over the headline and summary, computed in PostgreSQL with pgvector. The default auto-merge threshold is 95%. From 70% up to 95% the input waits in **Review** without creating another event. Answer Yes to merge or No to create a distinct event. The decision and actor are logged.
6. **Test a review.** For a new test company, use the same headline “New plant opens” twice, unique URLs, dates 60 days apart, and summaries “Solar panel production begins in Pune” and “Solar panel production begins in Mumbai”. Review the pair. Open the signal to see source history and export the filtered results. CSV includes all matching pages and quotes formula-like cells.
7. **Rules** controls both similarity thresholds, the date window, the verification age and individual provider reuse. Values apply to future checks. Use 101 as the auto-merge setting to require review for all similarity matches.

### Boundaries

The local 1,024-dimensional text embedding uses normalized word and character features. It is sensitive to wording and can miss paraphrases. A future model change would require re-embedding stored events. Similarity measures text overlap, not the probability that two events are the same. The review band is adjustable.

Manual entry does not call an external model or verifier. Stage 8 adds lookup and verification from a signal. Background re-matching follows later. The offline HTML demo simulates records in memory with a simpler token-overlap comparison. It is for screen review only. Reload to reset it. Use the server to test PostgreSQL, access controls and persistence.

## Stage 3 · Knowledge Centre

**Upgrade from Stage 2.** Back up your existing installation, keep its private .env and named volumes, and update the project files in the same folder. Run `docker compose up -d --build` and sign in with the existing IMR Admin. Only a new installation needs setup and bootstrap. The worker image now includes Chromium and Poppler. Check `docker compose ps -a` and `docker compose logs --tail=40 migrate scheduler worker` if the queue does not move. The scheduler checks for new work every ten seconds.

### Review without installing

Unzip the separate Stage 8 demo and open the HTML file locally in Chrome or Edge. Use **Sign in** with the prefilled Admin account. All records and responses in this version are fictional. Use sample data only. Changes disappear on reload. No OpenAI login or internet connection is required.

1. Open **Knowledge Centre**. Paste `https://press.example.com/feed` in **Source URL** and click **Test URL**. Wait a few seconds. Choose **Review**, expand a headline, give the source a name and select **Confirm source**.
2. Try **Bulk add** with a CSV containing a URL column. Repeat one URL and check the skipped count. Try **Read once** with a new URL and find the result under **Raw items**.
3. Select a source to pause, resume, change tags or change frequency. On **Industry wire**, use **Fetch now** three times in succession. It starts at two failures. The fifth failure pauses the source. Return to **Workspace** to see the alert. Open the **Manual checklist** to paste a sample item.

### Verify the installed application

Use a public feed or newsroom you have permission to read. The example.com addresses above are for the simulation only. Never paste private links, access tokens or credentials. Start on a disposable installation if you intend to test failure or deletion cases.

- Sign in as a Platform Admin. Test one URL, paste a list or upload a CSV with a URL, Source URL or Link header. Without a header, use column one. A batch accepts up to 500 URLs. Track each read under **Add queue**. Review the five most recent entries, test any suggested alternatives, then confirm or discard. Unconfirmed previews expire after 24 hours. Read once stores items without a schedule.
- Choose a name, frequency, priority, tags, optional group, industries, geographies and partner discovery flag. Daily is the default. Priority 5 is highest. Leave signal types blank for all active types. Names and hints are saved for later modules. Check search and status filters, select rows and try the bulk controls. The source item count measures items read across successful runs, including repeated results.
- Open **Fetch log** and inspect **Details**. Try **Fetch now** before and after changing an article. A 304 response or unchanged content creates no extra item. **Raw items** shows stored text and source links. Check that a reload preserves the results. Retention defaults to 180 days. Shortening the period can permanently delete older items on the next hourly cleanup.
- Manual-only sources appear on a weekly checklist once confirmed. Paste text you are authorized to store. A successful entry marks the source checked for seven days. Five consecutive fetch failures pause a registered source. Managers and Admins receive an in-app alert. Resume after correcting the problem. No alert email is sent.
- Run `docker compose --profile test run --build --rm test` for controlled parser, queue, retention, access, change detection and failure tests. Test feeds and documents are fixtures. The JavaScript test uses Chromium and the PDF test uses pdftotext.

### Reading limits and later integrations

The worker identifies itself as SignalIQBot. It checks public destinations and robots.txt, rate limits requests by host and avoids credentials, paywalls and automated LinkedIn reading. Restrict worker egress to public destinations in production, including at any configured proxy. Only standard HTTP and HTTPS ports are supported. The JavaScript fallback allows same-site script and data requests. Some websites, client-rendered pages, scanned PDFs and custom JSON structures require manual review. A feed that publishes only summaries supplies only that text. Language and publication dates may be unknown when omitted by the source.

Each read is bounded to 8 MiB per response, 50 requests, 10 same-site links one level deep, 100 items and 500,000 characters per item. These are initial implementation limits. Feed and article refreshes can use ETag or Last-Modified. Listings, sitemaps and browser-rendered content are revisited so changed children can be detected. A content hash prevents duplicate storage.

Source previews now include classification results when available. Yield metrics await pursuit, email and reply data. The partner discovery flag is stored for the Partner Engine.

## Stage 4 · Signal types

**Upgrade.** Back up the database and keep your .env and named volumes. Run `docker compose up -d --build` in the same folder. New installations should follow **Start locally** above. Sign in as an IMR Admin or Manager and open **Signal types**. The five published types start with 90-day freshness windows and editable examples, rules, fields and role priorities. The example headlines use placeholders.

### Enable the classifier

No credentials are bundled. Add the relevant environment values to the private .env file and recreate the services with `docker compose up -d --build`.

- For Claude, set `ANTHROPIC_API_KEY`. The adapter uses Anthropic Messages with the 2023-06-01 API version.
- For OpenAI, set `OPENAI_API_KEY`. The adapter uses Chat Completions. For another compatible service, set `OPENAI_BASE_URL` to its API base, including the version path, and set its key if needed. Use HTTPS for remote services. Local HTTP endpoints on localhost, 127.0.0.1, host.docker.internal and ollama are supported. Inside Docker, localhost points to that container. Ensure the worker can reach the configured host. Only use a dedicated key intended for your chosen endpoint.
- Go to **Settings → Signal classification**. Choose the provider, enter an available model ID and, optionally, your prices in USD per million input and output tokens. Review the disclosure, check **Enable classification** and save. This authorizes processing waiting and future items, including previews and type tests. The global provider and price settings apply to future calls. A local provider must implement the same messages and JSON response format. Monthly spend is an estimate based on reported tokens and the entered rates. Unpriced calls are counted separately.
- Only use material you are authorized to send to the chosen model. The request includes public text, definitions and up to 30 recent feedback examples per type. Prompts, item identifiers, model IDs, responses, token counts and estimated costs are logged in platform.model_call. Headers and keys are excluded. Restrict database access accordingly. The model log is retained independently of the raw item expiry policy and can contain article text.

### Review and test

1. In **Signal types**, edit **Partnership**, add a field and save a draft. The published version remains active. Run the draft test on up to 200 recent raw items. Review the results in **Classification runs**. Draft tests and the newest five items in each Knowledge Centre preview do not write to the master database. Without a configured model, relevant items wait. Irrelevant items can be skipped locally. Reopen a source preview to refresh its matches.
2. Publish the draft. Choose how many days of available raw items to backfill, or skip the scan. A backfill uses fetch dates for selection, then the type's freshness window for event dates. Source restrictions and workspace switches apply. Test runs can inspect all recent raw items independently of those filters. Retire a type to stop new production matches. Published names are stable to preserve source selectors and historical references. To change the name, create a new type and retire the old one.
3. Review **Master database → Signals** and **Review**. New signals include the producing version, custom fields and source. Distinct automated types from the same article can represent separate events. Within each company and type, the existing three duplicate checks apply. A repeat merge retains the original signal version. Open a signal, choose **Give feedback**, select an issue and explain it using public facts. Future uncached classifications of that type receive the feedback. To re-evaluate already cached text, publish a new version.
4. Test with missing dates, companies and stale events. The worker checks the named company, event date quote, headline, summary and typed fields against the text, and uses the stored source URL. It rejects unsupported values. Dates must include a year and parse unambiguously. Exact evidence checks can miss paraphrases. A missing country is shown as Unknown if no unique company resolves. A missing corporate domain remains unset. A human should review consequential facts before acting.
5. The scheduler checks screening tasks every eight seconds. A keyword hit admits the article for a single request across eligible uncached types. A content hash and version identify cached classifications. The worker serializes identical content, limits requests to one per second per provider and retries provider failures with backoff up to three total attempts. Review failures in the run detail and retry after correcting configuration. The test suite uses simulated responses, with no external AI calls.
6. The next modules provide the dossier and sales workflow. Proposal generation follows in a later release.

### Build the standalone demo

From the repository root, with Node.js 24, npm and Python 3 available, run the following commands.

```sh
(cd web && npm ci && npm run build)
(cd demo && npm ci)
python3 demo/build.py
```

Open the resulting HTML in the demo directory. The offline version uses a fictional data set with a simplified keyword simulation. It tests the controls and workflow only. Use **Signal types → Partnership → Test** to see a sample match. The actual server tests live under tests/. The optional cloud_preview.py and compose.preview.yaml files support a separate local preview and are unnecessary for a standard Compose installation.

## Stage 5 · Company Profile

**Run or upgrade.** For a fresh install follow Start locally above. To upgrade an existing installation, keep the same project folder, private .env and named volumes, back up the database, then run `docker compose up -d --build`. To queue the IMR homepage, company page and service catalogue for Manager review, run `docker compose exec app python seed_profile.py`. The seed command skips pages already queued or successfully imported. No IMR services are pre-approved or hard-coded.

### Review the workflow

1. Open **Company Profile → Overview**. Add a sourced record with an evidence date. The meter measures how many defined fields have a value across entries in each visible section. The overall percentage averages those sections. Admins can use **Customize** to add fields or sections. Managers and Admins maintain records, and only Managers approve or reject imports. Rate-card data is reserved for the commercial owner. Keep commercial terms internal unless explicitly approved for sharing. Naming and testimonial permission must be Yes to mark that proof shareable.
2. In **Imports**, submit a public URL, PDF with a text layer, DOCX or PPTX, up to 8 MiB. The worker checks the queue every ten seconds. It uses the same public-web access policy as the Knowledge Centre. Documents are processed locally. It recognizes service cards, labeled fields and headings. Other text may appear in Notes. Review the proposed section, field, original wording, title, evidence date and source before approval. Each accepted proposal creates a linked record. Rejected excerpts do not populate the profile. Scanned pages, images and legacy binary Office documents are outside the text reader. A private signature can be attached in Identity. No proposal signing or signature placement occurs.
3. Under **Services**, add or edit an offering. Use a parent to group related work, select cross-sells, and add a signal or partner trigger with a reason and two-line pitch. Review gaps in the description, project links and trigger map. Imported services start paused unless activated during approval. History shows each saved version with actor, time, previous data and reason.
4. In **Company Profile → Settings**, an Admin can set an OpenAI-compatible or Claude ranking model using the credential environment variables described in Stage 4. Ranking has its own enable switch, model, rates and threshold. Only enable it for material you can share with this provider. The service ranking request and response, model ID, usage and cost estimate are recorded in workspace-scoped tables. The default score threshold is **80 out of 100**, inclusive.
5. Under **Match services**, select a recent saved signal or paste a signal or partner context. Direct triggers rank ahead of the local pgvector text similarity search. Up to 12 shortlisted services are considered. Only active offerings with a matching trigger category can supply a pitch. The LLM must select from the supplied IDs and pitch indexes. The app uses the stored reason and pitch, ignores low scores, and holds invalid or unavailable results. It returns at most one primary and two secondary services. Save a change with a reason and check the Manager’s suggested edits under Services. Reviewing a suggestion does not automatically edit a trigger.
6. The standalone demo uses fictional records and a simple trigger simulation. For the approval flow, sign out and choose **Manager**. To exercise the sample match, paste a **New product launch** signal. Files and URLs in the demo produce sample excerpts only. Use the installed app for real imports and persistent changes.

Manage service links in the Project Database. The catalogue counts linked projects automatically. Any earlier free-text IDs need manual review. The Signal Engine uses these matches. Partner workflows and checks for unlinked partner offerings follow in their own stage. Profile sections for targeting, assets, templates, methods and commercial data are available for recording facts. Their dedicated workflows are scheduled separately.

## Stage 6 · Project Database

For a fresh installation follow **Start locally**. To upgrade, back up your database, keep your existing .env and named volumes, then run `docker compose up -d --build` in the same project directory. The migration adds private project, client, AI settings and usage tables. The installed database starts empty of projects.

### Test a project import

1. As Manager or Admin, open **Project Database → Import projects**. Download the template or paste the fictional example below. Choose **Anonymise** as the required default. Confirm the preview shows two ready records, one duplicate and one explicit exclusion. Import and try the same input again. Existing permissions should stay unchanged.
2. Open the first project. Add the industry, keywords and study geography, then choose a catalogue service and save. Check **Company Profile → Services** for the linked count. The study geography and the client's country are separate fields.
3. Look under **Clients** for both clients. Companies, signals and contacts carry an existing-client warning for directory matches, including clients whose work cannot be referenced. Name and alias matching is conservative across countries. Check uncertain identities manually. Unrecorded aliases can be missed.
4. Under **Test match** paste “Battery cell testing in India”. The battery study should appear under an anonymous label. The excluded project should be absent. Sign in as an Executive to check that project administration, the private client list and excluded projects are unavailable. Review project titles for identifying details before permitting anonymous use. The app masks a title containing the normalized client name, but cannot reliably recognize every nickname or identifying detail.
5. Open **Recent signals** to see the latest matches and existing-client warnings for stored signals. The default lookback is 30 days and is adjustable under **Project Database → Settings**. Results are recalculated on view and refresh. The later re-match stage will handle background notifications. No sales messages are sent.

```text
Battery cell testing | Example Energy | India | 2024
Grid storage | Example Labs | UK | 2023 || Do not reference
Battery cell testing | Example Energy | India | 2024 || Name the client
```

### Data and provider limits

- The server accepts UTF-8 CSV, delimited pasted lines and values from the first visible XLSX sheet. Files may contain up to 2,000 project rows and 8 MiB. Replace formulas with values. The first three columns are project title, client name and client country. The optional columns are year, service type or catalogue ID, and naming permission. Headers allow reordering. Unknown service names remain unlinked. Unknown service IDs are rejected. Duplicates use normalized client, country, title and year, including an empty year.
- Each save builds a local lexical embedding from the title and study metadata. Test match ranks up to five eligible references using pgvector cosine similarity. Scores measure text overlap. A low score can still appear in a short list. Review each reference before use.
- AI enrichment is off by default. An Admin can configure a separate model and usage rates in **Project Database → Settings**, using the server credentials described in Stage 4. Enabling enrichment queues waiting records. The worker checks every three seconds and sends project titles and active service IDs and names to the selected provider. Titles can contain sensitive information. Confirm permission before enabling the provider. Requests, responses and usage are stored in the workspace. Check inferred fields and confirm or edit them. Failed requests have up to three attempts and a manual retry option.
- The standalone demo has fictional records, an in-memory CSV and paste importer and simulated text matching and enrichment. Reloading resets it. Use the installed app for Excel, persistence and access control. Automated tests use simulated model responses.

## Stage 7 · Signal Engine

Install with **Start locally** above. For an existing installation, back up the database, retain the same folder, .env and named volumes, and run `docker compose up -d --build`. The migration adds the state or province field to the Company Directory and creates workspace records for saved views, ownership, project matches, compatibility and call history.

### Try the workflow

1. Sign in and open **Signal Engine**. Choose any combination of published, active types. Clear the selection and choose **New product launch**. Use **Filters** to narrow the list by multiple industries, country, state or city, inclusive event dates, confidence and source URL. **Save view** stores the selection, search and filters privately for the current member. Select the view again after a reload on the installed app. Removing it leaves the repository untouched.
2. **Fetch now** queues active or failing sources that accept these types, including unrestricted sources. Paused, manual-only and already queued reads are skipped. The Knowledge Centre processes these jobs asynchronously. A shared source may also produce other enabled types. Reload signals after reading and classification finish. For manual testing, a Platform Admin can add a company in **Master database → Companies**. Any signed-in team member with an active account can then use **Add signal**. Include only public, verifiable content and a public source link. Check duplicate handling by adding the same event again.
3. Select a headline to create a working copy. The first opener owns it. Managers and Admins can review team copies. Executives can work on their own. Click **Assess fit** on a single event, or select several events on one page and use **Assess selected**. Open each event for the stored review. Each assessment uses the current profile ranking policy and retrieves up to three permitted projects. The project query combines the industry, headline, summary and location. A project whose permission changes is checked again when the review opens.
4. Review **IMR compatibility**. It shows **Awaiting full dossier** until a full build has current confirmed evidence. Suggested services, pitches and project references remain available. **Override** requires a reason code. Choose a different recommendation, a catalogue service and pitch, or both. Service changes also go to the service match review queue. Reassessment preserves manual choices. Existing clients are held for cold outreach.
5. In the offline demo, try **Clinical equipment launch** for a client hold. For another scenario, use **Add signal** with Demo Meridian, **New product launch**, a fictional headline, date, summary and a URL under example.com. Assess fit, confirm the score is withheld, then record a manual decision with a reason. Reopen the signal to verify that the decision is retained and the score remains on hold. The offline HTML simulates AI and source reads. Changes reset on reload.

### Evidence and integrations

- **Company compatibility requires a complete dossier.** The dossier resolver supplies a completed revision with sourced facts. Signal text, directory fields and the Company Profile alone cannot unlock scoring. Until then the app makes no compatibility model calls, including when an Admin has configured a model. It withholds scores and model conclusions for new assessments and previously saved reviews. Original records remain in the audit history.
- Service ranking and project similarity are independent. The service match threshold remains 80/100. An Admin can enable service ranking under **Company Profile → Settings**. That may incur provider charges. The model configured under **Signal Engine → Compatibility settings** is reserved for assessments backed by complete dossiers.
- Manual overrides require reasons and never generate a compatibility score. Existing clients remain blocked from cold outreach. The segment resolver arrives in Stage 14. The 30-day project matching window remains separate from the 90-day default freshness of the seed signal types.

## Stage 8 · Business contacts and verification

### Install and configure

A fresh installation follows **Start locally**. When upgrading from Stage 7, back up your database and .env, keep the existing volumes, then run the following once from the project folder.

```sh
python3 setup.py --provider-key
docker compose up -d --build
```

The setup command adds a random `PROVIDER_ENCRYPTION_KEY` to the local .env without replacing existing passwords. Skip this command if the key is already set. Keep the key private and back it up separately from the database. PostgreSQL pgcrypto encrypts provider keys at rest with AES-256. Replacing the server key without rotating the stored credentials will make them unreadable. The server never returns the API key to the browser.

1. Open **Settings → Contact providers** as the IMR Platform Admin. Hunter.io is disabled with a zero monthly cap by default. Apollo and Prospeo have configurable fields and no live adapters. Leave them disconnected.
2. A live Hunter account requires an API key, at least one capability, a positive monthly cap and the enable switch. Review Hunter's terms before allowing cross-workspace reuse. Unchecked and No restrict email reuse to the originating workspace. The reuse rule also appears under Master database rules.
3. Lower priority numbers run first. The installed app calls Hunter only on an explicit lookup or verification. Only transmit approved professional details. A company website domain is required for provider searches. Add it through the Company Directory first. Manual entries and stored contacts work without a key.

### Test without a paid account

Unzip the Stage 8 demo, open the HTML locally, sign in and open **Signal Engine → Clinical equipment launch → Find email**. Use **Review risk** to accept a risky address for that signal or skip it. Open **Settings → Contact providers → Call log** after a simulated lookup. The offline demo uses fictional contacts and a simulated ten-credit allowance. Never enter real credentials or personal data in it. Reloading clears changes.

1. Under any signal, expand **Find email**. Existing contacts show the job title, work email, source, provider, confidence when available and verification date. Choose one target role or all signal-type roles. Segment titles and confirmed contact links in the dossier help order candidates. Compatibility scoring stays on hold until full dossiers exist.
2. Try **Add contact** with a fictional name, work title, source and `risk@example.com`. Choose **Verify**, then **Review risk**. The demo simulates Risky for addresses beginning with “risk”, Invalid for “invalid”, and Valid for other addresses. In the installed app, manual addresses require real verification evidence.
3. **Find contacts** checks saved records before calling a provider. An existing stale email is offered for re-verification. A known person missing an email uses Email Finder. Domain Search looks for people by title. If a contact is unsuitable, skip it or choose another person. Returned business addresses are saved to the Contact Database with provenance. Existing emails, conflicts, malformed rows and unrelated domains are handled conservatively.
4. Recent valid emails can be selected. The default re-verification age is 90 days, adjustable under **Master database → Rules**. Fresh risky or accept-all results need an explicit decision. A decision belongs to the signal and the current verification. New evidence invalidates the earlier decision. Invalid, bounced and opted-out addresses cannot be selected. Unknown results stay on hold. A pending verification can be checked again. The next stage will use the selected address for drafting. No email is sent.

### Provider accounting and limits

The adapter follows [Hunter API v2 documentation](https://hunter.io/api-documentation/v2) for Domain Search, Email Finder and Email Verifier. Keys use the X-API-KEY header. Requests have no automatic retries or redirects. The app limits calls to one per second per workspace and provider, and requests up to ten named contacts per search page. Use **Next results** after exhausting the current matches. Finder may return a verification immediately. Its actual verification date can predate discovery.

The call log shows the last 100 requests with the user, operation, time, HTTP status, outcome, credit charge and reported unit. Monthly usage is calculated across all calls from the start of the calendar month. A cap reservation is recorded before each call. Title-filtered searches reserve up to one unit per result, while finder and verification reserve one unit each. A reported zero charge releases the reservation. A missing charge header or interrupted request leaves the amount reserved through month end. Split search and verification quotas count toward the same conservative application cap. Check the provider dashboard for authoritative billing.

The integration suite uses isolated PostgreSQL databases and simulated responses. It checks the API contract, database-first selection, encryption, audit redaction, access controls, risk review, stale addresses, pending results, suppression and credit controls.

## Stage 9 · Drafts and approval

### Run the offline demonstration

Unzip SignalIQ-Stage-9-Demo.zip and open the HTML file in a desktop browser. Use the prefilled Manager login. The demonstration contains fictional records and simulated model output. Reload to reset. It never sends data or email.

1. Choose **Drafts → Portable monitor launch → Generate draft**. This example has already passed contact selection and a manual Pursue decision. The first project is anonymised.
2. Choose **Use this** on another project and check that just the reference changes. Search for “Remote patient”. Switch to **Buyer interviews** and record a reason.
3. Try replacing the decision question with “We increased sales by 50%.” Approval should be blocked. Change it to “Which buyer needs matter most to your team?” and save again.
4. Preview the email and expand the eight follow-ups. Approve the sequence and reopen the record to inspect the named approval. To test individual approvals, reload, sign in as Admin, select **Settings → Email drafting → One step at a time**, save, sign out and use the Manager account. Generate a new draft, approve day zero and then each follow-up.
5. In a separate run, use **Discard** with a reason. The previous revision remains in the activity history.

### Upgrade and configure

Back up the database and .env. Keep the existing volumes. From Stage 8, run `docker compose up -d --build` and sign in at http://localhost:3000. New installations follow **Start locally** above. The database migration runs automatically. Keep the existing provider encryption key. If upgrading from before Stage 8, follow its key setup instructions first.

- Admins configure **Settings → Email drafting** separately from classification and matching. Both OpenAI and Claude use the shared model adapter. Enter the model ID and a dedicated encrypted key, or use the server credentials for that provider. A provider change removes the previous dedicated key. The OpenAI endpoint follows the deployment's OPENAI_BASE_URL setting. Review that endpoint and the provider's terms before entering credentials. Live drafting starts disabled. The enable switch permits paid requests on explicit generation.
- Pricing is optional in USD per million input and output tokens. Unpriced calls are counted separately. Provider requests include the selected signal and its sources, type rationale, safe project reference, selected service and pitch, contact name and title, sender name and tone rules. The application stores request, response, model, usage and available costs in workspace-scoped records. Credentials are excluded from these records. No contact email address is needed in the model prompt.
- Choose the default approval mode before generation. Approving the sequence once is the default. A generated sequence retains its original mode.

### Prepare a real draft

1. Start in **Signal Engine**, open a signal, assess fit and select a service with an active trigger and a one-line or full description. The assessment must have a permitted project. When the service model is disabled, use the service override and record a reason. Existing clients and excluded companies are held. Compatibility requires a full dossier with current evidence. A human must choose **Pursue** while the recommendation is on hold.
2. Under **Find email**, select a recently verified contact or accept the reviewed risk for this signal. Open the draft in the signal or from **Drafts**. An Executive sees their own signals. Managers can work on the team's drafts. Admins can configure drafting and prepare a review. Approval requires an Executive on their own signal or a Manager.
3. Generate and review the subject, decision question, 20-minute call request, and eight follow-up questions. The editor assembles the dated headline, exact catalogue wording and project reference from linked records. Use a subject of up to seven words from the headline. Keep the email under 150 words including the signature and each follow-up under 80 words. A concise literal sign-off can be provided through the profile's Voice and tone section.
4. The current reviewer is shown as sender before initial approval. That approval fixes the sender. Switching a service requires a reason. A project change uses its current public label. Changing the contact, losing verification, removing naming permission or otherwise invalidating the linked evidence can require fresh generation. Save changes before navigating away.
5. Each save or approval creates an immutable version. A failed evidence check saves a correction draft without approval. In per-step mode approve the first email, then review each pending day. Approved content is locked. Discarding requires a reason. Approval is a record only. There is no sending, scheduling or calling in Stage 9.

### Dependencies and limits

The current checks enforce linked event, service and project text, word limits, a question-based format, selected vocabulary restrictions and follow-up structure. They do not establish the truth of every implied claim. Review the wording yourself. Review the evidence pass in Growth → Claim checks. AI calls remain disabled pending callable-contact and country-rule checks. English is the current default. Stage 10 adds mailbox connections, delivery and automated sequence execution.

## Stage 10 · Mailbox delivery and follow-up sequences

### Try it without an account

Unzip SignalIQ-Stage-10-Demo.zip, open the HTML in a desktop browser and sign in with the prefilled Manager account. The demonstration uses fictional data, a simulated connected mailbox and an accelerated clock. It does not contact a mail service. Reloading resets changes.

1. Open **Drafts → Portable monitor launch → Generate draft**. Review the first email and follow-ups, then choose **Approve sequence**.
2. Choose **Open sequences → Review**, check the complete message including its opt-out line, choose a recipient time zone and press **Queue simulation**.
3. In Activity, open **View schedule**. The simulation advances to the first eligible delivery immediately. Use **Next send** to advance one step. Choose **Reply** and verify that pending steps stop.
4. Reload and repeat with **Bounce**, **Opt out** or **Stop sequence**. Sign out and in as Admin without reloading to inspect platform suppression. Admins can also edit defaults in **Settings → Mail delivery**. All offline accounts use the demo password shown on the login screen.

### Install or upgrade

Back up the existing database and .env. Keep the named volumes and the existing PROVIDER_ENCRYPTION_KEY. Stage 9 installations run `docker compose up -d --build` from the project directory. Older installations need the key setup described under Stage 8. Fresh installations follow **Start locally**. Open http://localhost:3000. The web app, Celery worker and scheduler must all be running. The worker polls every minute. A mailbox connection permits inbox checks, even when outbound delivery is paused or disabled.

Live delivery is disabled on installation. Test with consenting recipients and a dedicated mailbox. Do not use this stage for volume sending. Review ramp schedules and rolling bounce-rate alerts in Growth → Mailbox health.

### Connect a personal mailbox

Sign in as an Executive or Manager. Open **Sequences → Mailbox**. The account must use the member's work email address. Reply-to is fixed to the same monitored inbox so replies stop follow-ups. Signature details are optional plain text appended below the approved message. Use a short professional title or contact block to avoid duplicating the name. Enter the DKIM selector used by the sender's domain. The connection tests SMTP authentication and read-only IMAP login. It sends no test email.

For Google or Microsoft, register a confidential web application with the provider. Set MAIL_ORIGIN in the private .env to the exact origin without a path, for example https://sales.example.org. Register that origin followed by `/api/mail/callback` as the redirect URI. Use HTTPS and SECURE_COOKIE=true outside localhost. Keep query strings out of proxy access logs. Recreate the app and worker after changing the environment.

| Provider | Private settings | Requirements |
| --- | --- | --- |
| Gmail | GOOGLE_MAIL_CLIENT_ID and GOOGLE_MAIL_CLIENT_SECRET | Google OAuth, offline access and the restricted https://mail.google.com/ scope for IMAP and SMTP. Provider verification or Workspace administrator consent may be required. |
| Outlook or Microsoft 365 | MICROSOFT_MAIL_CLIENT_ID and MICROSOFT_MAIL_CLIENT_SECRET | Delegated Exchange Online IMAP.AccessAsUser.All and SMTP.Send plus offline_access. The organization must permit authenticated SMTP submission and IMAP. |
| Other SMTP and IMAP | Enter public hostnames and an app password in the signed-in mailbox form | SMTP on 587 with required STARTTLS or 465 with implicit TLS, and IMAP on 993 with TLS. Both servers must accept the same full email address and app password. |

OAuth uses session-bound, single-use state and PKCE. Refresh tokens or app passwords are encrypted in PostgreSQL using the server key. Tokens and passwords are omitted from API responses and audit snapshots. Disconnect removes local credentials and stops the sender's remaining sequences. Revoke the provider grant or app password separately if needed. Google and Microsoft accounts use OAuth for SMTP and IMAP, so a provider policy disabling these protocols prevents connection.

### Review and schedule

- An Admin enables delivery under **Settings → Mail delivery**. Defaults are **50 messages per mailbox per day**, **3 minutes minimum between sends**, and **09:00 inclusive to 17:00 exclusive in the recipient's time zone**. The daily counter resets at midnight in the workspace time zone. Reservations count conservatively, including uncertain deliveries. Days are calendar days. No workweek filter is applied.
- The initial approving user opens **Sequences → Schedule**. The review lists only that user's own approved messages. Select the recipient's IANA time zone explicitly. Check the recipient, sender, approved content, signature, opt-out text and schedule before pressing **Queue delivery**. Approval by itself never queues a message. The first eligible worker cycle handles day zero.
- By default follow-ups are due on days 3, 7, 12, 18, 25, 33, 42 and 52 from the actual first send, preserving local wall time across daylight-saving changes. An Admin may provide eight increasing offsets for new sequences. A whole-sequence approval covers the stored text. In individual mode, the first approver must approve each remaining step from Drafts. A missing approval holds the sequence. A pending follow-up uses the same subject thread and RFC message references.
- **Activity** lists the current state, due times, sent times, Message-IDs, related reply excerpts and stop controls. Times are displayed in the browser's zone. Refresh to see the last worker cycle. Managers can stop team sequences. Executives see their own. A pause keeps inbox checks active. A manual stop cancels pending steps and cannot recall an email already submitted.
- Check waiting reasons. The worker revalidates the contact, approval, project permission, active service, signature and opt-out line, limits, send window and suppression. It holds an oversized message including footer and signature, unresolved merge fields, more than two links or missing sender-domain records. DNS checks look for SPF, DKIM and DMARC TXT records at connection and every 24 hours, with manual recheck. These checks do not prove alignment or successful signing of a delivered email. No more than two distinct recipients at a company are eligible within a rolling seven-day window.
- The inbox reader checks new INBOX UIDs in batches of 50. It scans thread identifiers before fetching bounded message content. Linked replies, including automated replies and delivery notices, stop pending mail. Recognized opt-out language from the recipient and hard bounces update the shared contact record and suppression. Provider-specific reports without the original message ID, messages moved by filters before polling, and replies that strip threading headers may need manual review. Platform Admins can block an address or domain under **Sequences → Suppression**. Domain blocks include subdomains. There is no automatic unblock.
- A failed inbox sync prevents submission until it succeeds. If submission is interrupted or the SMTP result is uncertain, a durable reservation prevents blind replay. Review the provider's Sent folder or delivery log before taking action. A change to identity, credentials or the opt-out line may require stopping and preparing a new approved draft. AI-call steps remain unavailable until the calling checks exist.

### Verification

Run `docker compose --profile test run --build --rm test` on a dedicated test cluster. The tests create disposable databases and use simulated model, OAuth, DNS, SMTP and IMAP responses. No production credentials are needed.

## Stage 11 · Partner Engine

### Try the offline demo

Extract SignalIQ-Stage-11-Demo.zip and open the HTML file in Chrome or Edge. Choose **Manager → Sign in → Partners**. Everything is fictional and local to the tab. Reload to reset. The demo simulates web research, model responses, contact verification and mail. It does not run the background scheduler.

1. Switch **India** to **International**. Check that USA, UK and GCC appear in order and all targets are unset. Under **Playbooks → Campaigns**, a Manager can enter targets. A zero means unset. Switch back to India.
2. In **Playbooks**, review the three lanes and 20 categories. Each category needs an active Company Profile service. The demo links a few sample services. Production starts with all offerings awaiting a Manager's review.
3. Open **Demo Arc Studio → Prepare pitch → Find email → Select email → Open draft → Generate draft**. Review the anonymous reference, wording and follow-ups. Approve only if satisfied. Opening Sequences is a separate step.
4. Log a meeting, introduction or opportunity with a value. Check **Performance** and **Due this week**. Try adding the same domain twice. Classify a new firm as a direct client prospect and check **Sales prospects**.

### Install and operate

For an existing Stage 10 installation, back up the database and .env, preserve the encryption key and volumes, then run `docker compose up -d --build`. Migration 011 adds workspace partner data and lets outreach reviews point to a partner. For a fresh installation follow **Start locally**. Open http://localhost:3000 and sign in as Manager.

- Use **Partners → Add partner** for manual intake, CSV or saved Knowledge Centre pages from partner discovery sources. CSV headers are `name,domain,city,country,category,source`. Use a category name. Discovery looks for visible domains and matches line text against configured locations and categories. Review the defaults when a listing lacks a match. The production server rechecks company domains and known clients on import.
- Confirm the website description and checklist before pitching. Optional website notes use the drafting provider and can incur charges. Enter the description manually when the model is disabled. Builders must originate other work and private equity referrals require the same confirmation. Use **Sales prospects** for direct buyers pending the Stage 12 handoff.
- Select a verified contact and approve the pitch before scheduling it. No client names should be entered into free text. Before confidentiality, references are anonymised and the server checks drafts for known client names and tasks for common sharing instructions. These checks cannot detect every paraphrase. Record confidentiality before commercial terms.
- Run the worker and scheduler. Every five minutes they reconcile sent mail and replies. A sent pitch starts the 45-day cycle, or 30 days for active partners. Meetings and replies restart it. Record a live opportunity, introduction or recurring work to activate a relationship. A lane or partner override changes the interval. A due touch uses a recent related signal, a newly recorded current-year project or a changed linked service in that order. Without evidence the system records a skip and reschedules. Each touch requires separate approval.
- India starts with weekly goals of 25 identified, 25 approached and 2–3 meetings, plus 5 activations over 90 days. Weekly counts start Monday. Executives see their own partners. Values are summed as entered, so use the same currency across the workspace.

## Stages 12–15 · Sales and Proposal Studio

### Start or upgrade

For a new deployment follow **Start locally** at the top. For an upgrade back up PostgreSQL and the private .env and retain the existing encryption key and data volumes. Run `docker compose up -d --build`. The migration container applies 012–015. Verify `docker compose ps -a` and check the app at http://localhost:3000. Use **Team** to designate one active Manager as the commercial owner. Review inherited company owners under **Sales → Targets → Company owners**. The migration uses the earliest recorded partner or opened signal when legacy records disagree. Reassign any exceptions before enabling delivery.

For a quick walkthrough, extract SignalIQ-Stage-15-Demo.zip and open its HTML in a desktop browser. Sign in using the prefilled Manager. Select **Sales → Dashboard**, **Replies**, **Pipeline**, **Revenue** and **Targets**. Select **Proposal Studio → Demo Arc Retail → Review**, check the evidence, confirm the review and click **Approve version**. Try **Sharing → Create secure link**. The single-file demo has fictional, in-memory data and simulated answers. Reload to reset. File processing, exports, secure public links, the scheduler, live mail and real access controls require the installed server. Do not enter confidential material in the demo.

### 12 · Replies and handoff

- New matched replies stop the outgoing sequence, set the working copy to Replied and create or update an assigned handoff. Open **Sales → Replies** to inspect the outgoing emails, cleaned reply text, sources, compatibility assessment, contact, service and project. New replies retain up to 100,000 characters of unquoted text. Existing excerpts cannot be expanded without the original email. A direct buyer from Partners also enters the pipeline.
- Choose an outcome, owner, next action and date. The activity history preserves corrections. Unsubscribe adds a suppression. Growth → Mailbox health records reply classifications and referrals. Calendar availability is manual.
- Dashboard covers signal stages, sends, replies, partner activity, proposal alerts, monthly usage and unpriced calls. **Sources** attributes signals by matching stored source URLs. **Re-match** recalculates trigger candidates and permitted project similarities for the current Project Database lookback when opened. These are suggestions. Re-assess the signal in Signal Engine for an approved service fit. **Audit** shows up to 300 recent workspace actions without passwords, tokens or raw snapshots.

### 13 · Qualification and revenue

- Start a lead for an existing directory company or use a handoff. Confirm contact and decision-maker role, trigger, catalogue service, capacity with evidence or Unknown, timing, objective, action, dates and value. A qualified opportunity goes to the named commercial owner. Advance it from discovery to methodology. Studio records the proposal stage when a link is issued. Negotiation, loss and delivery progress are manual.
- Enter pre-tax amounts in INR. Payment milestone percentages default to 50,15,15,20. Change defaults in **Proposal Studio → Library** or change the schedule before qualification. After signing, use **Pipeline** for the handover, advance prompt and ledger. Import CSV by pasting headers `kind,ref,day,amount,milestone` with Invoice or Payment and ISO dates. Within a deal each kind and reference must be unique. Enter bank receipts independently. Marking delivery complete prompts the owner to add the project.
- External contracts may be recorded with a signed evidence location. For a shared proposal, attach the signed PDF or acceptance email in Studio. No accounting system or external e-signature service is connected.

### 14 · Targeting and account ownership

- Managers edit the seven included segments, hospitality exclusion, countries, priority titles and linked catalogue services in **Sales → Targets**. Industry matches use a case-insensitive substring, or a Manager selects the segment for one company. Exclusions take precedence. Titles override signal defaults. A linked lead service gets first consideration when it has a relevant trigger. This does not lower the existing minimum fit score.
- Assign each service to a focus line to compare actual first sends this month to the 50/30/20 split. Unmapped services count in the denominator. Companies with no owner are claimed on first intake or first open. Reassignment moves working copies, partners and nurture leads. The named commercial owner is responsible for qualified deals. Assign the company to that Manager before sending from Studio. Pending mail from previous owners is held for review.

### 15 · Proposal Studio

1. Under **Library**, review the IMR template and signatory, approve a method for each service, and enter any rates and drivers. The template editor accepts JSON. Keep required section names and the reference number placeholder. The optional logo accepts a PNG or JPEG data URL. Import past proposal CSV as pasted text with `reference,client,service,date,fee,outcome,reason,scope`. Use catalogue titles and confirm each row. Attach a PDF or Word copy during confirmation. Suggestions average rate-band endpoints and available same-service fees with overlapping scope words. Only the commercial owner sees this guidance.
2. The deployed server reads ANTHROPIC_API_KEY from the private environment. Set a Claude model ID in **Library** after checking the [Anthropic Messages documentation](https://docs.claude.com/en/api/messages). Usage costs are only calculated when both per-million-token prices are supplied. Extraction and section generation are explicit, rate-limited actions. They send source text to Anthropic and retain the request and response in the workspace. The manual workflow works with no key.
3. Open an opportunity. Confirm the requirement and sources. Type or import meeting notes and client requests in PDF or DOCX format. Review unknowns and source references. Build a plan or a proposal one section at a time. Enter objective-to-deliverable links, figures, phase weeks, scope, optional alternatives, the final fee, applicable GST percentage (18% by default for Indian proposals, editable by the commercial owner) and changes. Internal costing stays out of exports. A plan can omit its fee. Save a version before switching documents. Check every claim manually. Automated guards catch missing sections, placeholders and known restricted client names. Dossier prefill, semantic claim verification and the shareable asset library are later integrations.
4. Review, compare and comment. The commercial owner must approve each version. Proposals are unsigned by default. The named signatory must upload and verify their image and grant standing authorisation for another approver to use it. The commercial owner must explicitly opt in for each version. Signature use is logged. A new brief or version invalidates older links. Approved versions support PDF and Word downloads.
5. Generate a private link, optionally protected with an eight-character or longer passcode, for up to the validity period (30 days by default). Copy it before leaving. Re-enter that link when reviewing subsequent emails. The portal records opens, anonymous browser identifiers, section timing, downloads and questions. A browser identifier is an indication of a different device or profile, not proof of forwarding. A client question creates a revision task. A link is a bearer credential. Share the passcode separately.
6. To deliver to clients, configure a reachable HTTPS origin in MAIL_ORIGIN, add a healthy mailbox and enable delivery explicitly. A local URL will only work on the same computer. Review the attachment, message and recipient timezone before queuing. The first email includes a PDF. Follow-ups have their own approval steps on days 2, 5, 10, 20 and before expiry. A submission left in Review after a worker interruption requires manual reconciliation. Do not retry uncertain delivery blindly.
7. Test client acceptance in a separate browser. Confirm the recipient identity, designation, company, scope option and acceptance date. The application records the attestation, creates a unique booking, calculates an advance and prepares a handover. This records a client action without independent identity verification. Close losses with a reason. Revenue and engagement reports use recorded activity. See the channel breakdown in Growth → Scorecard.

The complete suite runs with `docker compose --profile test run --rm test` if configured with the test profile. The tests create disposable PostgreSQL databases and substitute fake providers. Never point the test stack at a production database.

## Stages 16–20 · Growth

For an existing installation, keep the same .env and volumes, back up PostgreSQL, then run `docker compose up -d --build`. Check `docker compose ps -a` for successful migrations. Follow **Start locally** above for a clean installation. Use a Manager account and choose **Growth**. The offline demo contains fictional records and simulates selected actions in browser memory. Reload to reset. Use the database-backed app for Excel, exports, integrations, verification, scheduling and permission tests.

### 16 · Reactivation

Import a CSV or XLSX with a header and up to 2,000 data rows. Choose one visible sheet, check the sample and map columns. See [the import template](reactivation.csv). Only enter business information. Use country for a new company, international phone numbers with +, ISO dates, an existing owner's email and an active service title or ID. Repeat the same import and verify it updates one relationship. Check a changed name against the existing email, then fix the row or confirm the match. A missing company or missing work contact route stays on the fix list.

A dated history and linked service are required for warm outreach. Priority uses strength, service, recent activity, project age and expected timing. Choose Verify contact and review the selected address, then open the draft. Check the dated reference in the email and both follow-ups. Approval and scheduling are separate. A reply starts in nurture until someone qualifies it.

### 17 · Company dossiers

Open a company from Signal Engine or Growth → Dossiers. Build the dossier, review the timeline, choose a gap and search saved Knowledge Centre text or attach a business PDF, DOCX or PPTX. Add the source, excerpt and publication date when known. Compare conflicting values, resolve them and reassess the signal. Test Ask dossier with a word in a current fact and a missing term. Export PDF or DOCX. Completeness counts field weights. Freshness counts the weight still within its age limit among populated fields. A full build with current, confirmed outreach-safe evidence enables scoring. Light builds keep scoring on hold. Restricted context, analysis and free notes stay out of drafting evidence.

The worker checks refresh tiers hourly. The initial limits are 30, 45 and 180 days. Refresh rebuilds the gap plan against saved data. Linked records are read live. Public fields entered as verified public URL evidence by a platform administrator can be shared. Uploaded documents, notes and other findings stay in the workspace. Material public changes also enter the signal repository. Review the current business-only content before importing. Text filters cannot identify every private detail.

**Future integration setup.** External links and AI extraction are off by default. A Manager can enable them separately under Research settings. Use approved HTTPS links with permission and respect site restrictions. Set ANTHROPIC_API_KEY or OPENAI_API_KEY on the server, recreate the app and worker and choose Claude or OpenAI, a model, input and output rates per million tokens and positive spend caps. Never put credentials in an upload, note, source field or repository. Use a consistent cost currency. Extraction submits selected text only on request. Confirm quoted findings before use. AI analysis references fact and service IDs. Unpriced model attempts hold further AI research. A capped request remains in research history for manual retry. No automatic paid crawling or autonomous browsing is enabled.

### 18 · Mailbox health and replies

Start with delivery disabled. Check SPF, DKIM and DMARC before enabling a dedicated sender. A mailbox starts at 5 per day, rising by 5 each week up to the existing 50 ceiling, with a 3-minute gap and a 09:00–17:00 recipient window. The workspace allows 3 messages per recipient domain per day and 2 distinct recipients at a company over 7 days. More than 3% bounces after at least 20 sends over 7 days pauses the mailbox. Review domain history and replies under Mailbox health. Confirm referral details, correct classifications and add requirements, service and meeting time. Out-of-office replies without a date hold the sequence until reviewed. Manual calendar availability and qualification are required. No live calendar invitations or voice calls are sent.

### 19 · Claim checks

Review each recorded check in Growth. Unsupported statements block approval. Use exact current evidence or remove the statement and review again. Test an unsupported numeric claim and a confirmed quote. Rules use record links, exact wording and constrained question and scope patterns. They can miss implied claims or flag paraphrases, so a human must review the final version. Call briefs can be checked here before the Stage 21 calling workflow.

### 20 · Scorecard and budget

Check Monday review, assign weekly goals and enter rates in rupees per credit, minute and model cost unit. Default bookings are ₹10 lakh per month and the monthly budget is ₹25,000 excluding salaries. Planning goals are editable. Compare 30, 60 and 90 days, log hours or an expense, and enter delivery costs to see margin. Unpriced usage is excluded. Provider and model totals are workspace-level. Channel spend uses attributed expenses and logged minutes. The signal pilot baseline is two positive replies per 200 sends. Learning Centre suggestions require a later stage.

The regression tests use disposable databases and simulated transports. Never aim them at a production database. With the test environment from the engineering instructions, run `python -m pytest -q` and `ruff check backend tests`. Integration coverage for this release is in tests/test_growth.py and tests/test_research.py.

## Operations · Stages 21–28

Use the [deployment checklist](LAUNCH.md) before enabling any external service. The downloadable HTML is a separate, offline demonstration with fictional data. In Operations it supports logging enquiries and content for the current session. Other Operations actions require the server.

| Stage | Start here | Acceptance check |
| --- | --- | --- |
| 21 | Drafts, Sequences, Operations → Steps & calls | Approve an email first. Change one pending step into a manual task. Verify the next step waits. For the mock voice path, configure a country and documented phone clearance, preview the AI disclosure and approve the brief. |
| 22 | Watchlists | Watch a company and check for signals. A Platform Admin can activate known newsroom, press and careers paths after terms review. The worker refreshes internal signals each minute. |
| 23 | Today | Inspect the score components, quotas and linked account history. Change the weights as Manager. Define chains from active signal types in Watchlists. |
| 24 | Assets | Add a shareable HTTPS resource with relevant tags. Review the suggested offer on a pending email. Changing or withdrawing the resource blocks the old offer. |
| 25 | Learning | Review outcome counts, minimum samples, spend and decisions. A Manager can test two questions on an approved follow-up. Suggestions require a human to implement accepted changes. |
| 26 | Connections | Connect an individual calendar, inspect free slots and set digest preferences. An Admin can issue scoped API access, configure a signed webhook and store a future CRM mapping. |
| 27 | Sessions | Link a suggested topic to a real service. Save an association and prepare a session request. Import attendees after the event, then use Growth → Reactivation for verification and approval. |
| 28 | Enquiries | Log a video and attribute an enquiry. Check that it starts in Sales at Nurture. The weekly topic ideas show their evidence. No social platform is automated. |

CSV imports use UTF-8, a header row and ISO dates. Copy the column names displayed inside the relevant import form. The association directory is keyed by name and city. Re-saving a topic by name updates its linked service. Content URLs and attendance per contact and session are unique.

### Integration contract

Keep secrets in the deployment environment or encrypted connection forms. For Google and Microsoft register the exact callback paths `/api/mail/callback` and `/api/ops/calendar/callback` under the HTTPS origin. Use the GOOGLE_MAIL_CLIENT_ID, GOOGLE_MAIL_CLIENT_SECRET, MICROSOFT_MAIL_CLIENT_ID and MICROSOFT_MAIL_CLIENT_SECRET environment variables. Calendar authorisation is separate from email authorisation. Slots cover 09:00 to 17:00 in workspace time and do not create bookings.

Send `Authorization: Bearer <token>` to the API. All POSTs require `X-SignalIQ: 1` and JSON. Tokens are restricted to selected workspace-wide scopes and tied to an active Admin. Reissuing invalidates the prior token for that Admin. Keep credentials on a server.

* GET /api/v1/signals, /api/v1/contacts, /api/v1/handoffs and /api/v1/calls return up to 100 rows. Increment offset by 100 to continue. The contact feed contains basic directory fields for claimed accounts. Calls represent mock requests awaiting a result.
* POST /api/v1/enquiries takes key, company (directory UUID), owner (member UUID), contact, source, asked and date. Optional fields include email and content (content UUID). Use a new stable key for each upstream event. Existing company ownership wins.
* POST /api/v1/results takes key, call_id from the request, status and duration in seconds. For Answered supply outcome. Optional fields include transcript, summary and an HTTPS recording URL. Use callback and time for Call back, name and email for Referral. Corrections require a new key and reason. The exact status and outcome choices are shown under Steps & calls.
* Configure WEBHOOK_HOSTS as a comma-separated list of trusted receiver hostnames. Set a single feed per Admin. The worker posts existing and changed records, one per minute per Admin. Verify X-SignalIQ-Signature as hexadecimal HMAC-SHA256 over the raw body and deduplicate Idempotency-Key. Respond with 2xx. Failures retry on later ticks and can delay the next record. Revoking the webhook stops future ticks. Use only dedicated hosts and enforce outbound network restrictions.
* CRM Test checks encrypted configuration readability. A live CRM connector and real voice adapter are outside the specified build. The operations API has no public anonymous enquiry endpoint. Forward public submissions from a trusted server.
