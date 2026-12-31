"use client";
import { useEffect, useState, useRef, ReactNode } from "react";
type R = Record<string, any>;
const tabs: R = {
  today: "Today",
  sequences: "Steps & calls",
  watch: "Watchlists",
  assets: "Assets",
  learning: "Learning",
  connections: "Connections",
  sessions: "Sessions",
  enquiries: "Enquiries",
};
const label = (k: string) =>
  k
    .replace(/_/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/^./, (s) => s.toUpperCase());
function show(v: any): ReactNode {
  if (v == null || v === "") return "—";
  if (Array.isArray(v))
    return v.length ? (
      <ol>
        {v.map((a, i) => (
          <li key={i}>{show(a)}</li>
        ))}
      </ol>
    ) : (
      "None"
    );
  if (typeof v === "object")
    return (
      <dl>
        {Object.entries(v)
          .filter(
            ([k]) =>
              ![
                "workspace_id",
                "owner_id",
                "code",
                "company_id",
                "id",
                "updated_at",
              ].includes(k),
          )
          .map(([k, x]) => (
            <div key={k}>
              <dt>{label(k)}</dt>
              <dd>{show(x)}</dd>
            </div>
          ))}
      </dl>
    );
  if (typeof v === "string" && /^https:\/\//.test(v))
    return (
      <a href={v} target="_blank" rel="noreferrer">
        {v}
      </a>
    );
  return String(v);
}
export function AccountBrief({ api, cid }: { api: any; cid: string }) {
  const [value, setValue] = useState<R>({});
  return (
    <details
      className="growth operations"
      onToggle={async (e) => {
        if (e.currentTarget.open) {
          try {
            setValue(await api("ops/account/" + cid));
          } catch (error: any) {
            setValue({ error: error.message });
          }
        }
      }}
    >
      <summary>Account brief</summary>
      {Object.keys(value).length ? show(value) : "Loading…"}
    </details>
  );
}
export function ProfileAssets({ api, user }: { api: any; user: R }) {
  const [open, toggle] = useState(false);
  return (
    <div className="growth operations">
      <details onToggle={(e) => toggle(e.currentTarget.open)}>
        <summary>Asset library</summary>
        {open && <Operations api={api} user={user} embedded />}
      </details>
    </div>
  );
}
export default function Operations({
  api,
  user,
  embedded = false,
}: {
  api: any;
  user: R;
  embedded?: boolean;
}) {
  const admin = user.role === "Admin",
    mgr = user.role === "Manager";
  const [tab, choose] = useState(
      embedded ? "assets" : admin ? "connections" : "today",
    ),
    [d, set] = useState<R>({}),
    [busy, lock] = useState(false),
    [msg, note] = useState(""),
    [out, result] = useState<R>({}),
    [preview, brief] = useState<R>({});
  const epoch = useRef(0);
  useEffect(() => {
    if (msg || Object.keys(out).length)
      document
        .querySelector(".opsnotice")
        ?.scrollIntoView({ block: "nearest" });
  }, [msg, out]);
  async function load() {
    const n = ++epoch.current;
    try {
      const r = await api("ops/" + tab);
      if (epoch.current === n) set({ ...r, tab });
    } catch (e: any) {
      if (epoch.current === n) note(e.message);
    }
  }
  useEffect(() => {
    note("");
    result({});
    brief({});
    load();
    let id = setInterval(() => {
      if (tab === "today" && !document.hidden) load();
    }, 60000);
    return () => {
      epoch.current++;
      clearInterval(id);
    };
  }, [tab]);
  async function send(v: R) {
    lock(true);
    note("");
    result({});
    try {
      const r = await (v.op === "account"
        ? api("ops/account/" + v.company)
        : api("ops", v));
      if (r.preview) brief({ ...v, brief: r.preview });
      else if (r.message) note(r.message);
      else result(r);
      if (!["account", "previewStep", "slots"].includes(v.op)) {
        brief({});
        await load();
      }
    } catch (e: any) {
      note(e.message);
    } finally {
      lock(false);
    }
  }
  const list = (title: string, rows: R[] = [], extra?: (r: R) => ReactNode) => (
    <section>
      <h3>
        {title} · {rows.length}
      </h3>
      {!rows.length && <p>No records yet.</p>}
      {rows.map((r, i) => (
        <details key={r.id || i}>
          <summary>
            {r.company ||
              r.title ||
              r.recipient ||
              r.contact ||
              r.event ||
              r.topic ||
              r.name ||
              "Record"}{" "}
            {r.company && r.title ? " · " + r.title : ""}{" "}
            {r.score != null ? " · " + r.score + "/100" : ""}{" "}
            {r.state || r.stage || r.channel} {r.due || ""}
          </summary>
          {show(r)}
          {extra?.(r)}
        </details>
      ))}
    </section>
  );
  const action = (text: string, v: R) => (
    <button type="button" disabled={busy} onClick={() => send(v)}>
      {text}
    </button>
  );
  const field = (key: string, v: any) => {
    const optional = key.endsWith("?"),
      name = key.replace("?", ""),
      type = typeof v === "string" ? v : "",
      props = { name, required: !optional };
    return (
      <label key={name} className={type === "check" ? "gcheck" : ""}>
        {label(name)}
        {optional ? " (optional)" : ""}
        {Array.isArray(v) ? (
          <select {...props}>
            <option value="">Choose…</option>
            {v.map((x: any, i) => (
              <option key={i} value={x.id ?? x}>
                {x.name ?? x.title ?? x.contact ?? x.id ?? x}{" "}
                {x.company ?? x.due ?? ""}
              </option>
            ))}
          </select>
        ) : type === "check" ? (
          <input name={name} type="checkbox" />
        ) : type === "area" ? (
          <textarea {...props} rows={4} />
        ) : (
          <input
            {...props}
            type={typeof v === "number" ? "number" : type || "text"}
            defaultValue={typeof v === "number" ? v : undefined}
          />
        )}
      </label>
    );
  };
  const form = (
    title: string,
    op: string,
    fields: R,
    fixed: R = {},
    help = "",
  ) => (
    <details>
      <summary>{title}</summary>
      {help && <p>{help}</p>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const fd = new FormData(e.currentTarget);
          let v: R = { op, ...fixed };
          for (let [key, t] of Object.entries(fields)) {
            let k = key.replace("?", "");
            if (t === "check") v[k] = fd.has(k);
            else if (fd.get(k)) v[k] = fd.get(k);
          }
          send(v);
        }}
      >
        {Object.entries(fields).map(([k, v]) => field(k, v))}
        <button className="gmain" disabled={busy}>
          {title}
        </button>
      </form>
    </details>
  );
  function panel() {
    const company = d.companies,
      service = d.services,
      id = d.associations,
      topic = d.topics;
    if (tab === "today")
      return (
        <>
          <div className="gstats">
            {Object.entries({
              Priorities: d.top.length,
              "In review": d.digest.approvals,
              "Due in 24h": d.digest.due.length,
              Replies: d.digest.replies.length,
              Overdue: d.digest.overdue.length,
            }).map(([k, v]) => (
              <div key={k}>
                {k}
                <strong>{String(v)}</strong>
              </div>
            ))}
          </div>
          <details>
            <summary>
              Daily briefing and alerts · {d.digest.alerts.length}
            </summary>
            {show(d.digest)}
          </details>
          {form("Open account brief", "account", { company })}
          {list("Priority queue", d.top, (r) =>
            action("Account brief", { op: "account", company: r.company_id }),
          )}
          {list(
            "Internal signals",
            d.internal.filter((r: R) => r.state === "Open"),
            (r) => (
              <>
                {action("Account brief", {
                  op: "account",
                  company: r.company_id,
                })}
                {r.data.introduction &&
                  form(
                    "Log referral",
                    "referral",
                    { company, contact: "", email: "email" },
                    { id: r.id },
                  )}
                {form("Mark reviewed", "dismiss", { reason: "" }, { id: r.id })}
              </>
            ),
          )}
          {list("All ranked signals", d.ranked)}
          {mgr &&
            form("Change priority weights", "weights", {
              ...d.weights,
              limit: d.limit,
            })}
        </>
      );
    if (tab === "watch")
      return (
        <>
          {!admin && (
            <>
              {form("Watch a company", "watch", {
                company,
                list: ["Targets", "Clients", "Partners"],
              })}
              {action("Check for signals", { op: "refresh" })}
            </>
          )}
          {list("Accounts", d.watch, (r) => (
            <>
              {!admin &&
                action(r.state === "Open" ? "Pause" : "Resume", {
                  op: "toggle",
                  id: r.id,
                })}
              {user.platform_admin &&
                form(
                  "Activate source",
                  "source",
                  { path: ["newsroom", "press", "careers"], terms: "check" },
                  { id: r.id },
                  "Confirm you reviewed the page and its terms before activation.",
                )}
            </>
          ))}
          {mgr && (
            <>
              {form(
                "Define chain",
                "chain",
                { name: "", types: "", days: 90, ordered: "check" },
                {},
                "Separate active types with commas. " + d.types.join(", "),
              )}
              {form("Refresh interval", "interval", { service, months: 12 })}
              {form("Record a confirmed move", "move", {
                old: d.contacts,
                new: d.contacts,
                evidence: "",
              })}
            </>
          )}
          {list("Signal chains", d.chains)}
          {show(d.intervals)}
        </>
      );
    if (tab === "assets")
      return (
        <>
          <p>
            Only shareable assets scoring at least {d.threshold}% appear on
            eligible steps. A sender must approve each offer.
          </p>
          {mgr && (
            <>
              {form("Save asset", "asset", {
                title: "",
                type: d.types,
                link: "url",
                date: "date",
                industries: "",
                topics: "",
                geographies: "",
                shareable: "check",
              })}
              {form(
                "Import assets",
                "assetCSV",
                { csv: "area" },
                {},
                "title,type,link,date,industries,topics,geographies,shareable",
              )}
              {form("Change match threshold", "threshold", {
                threshold: d.threshold,
              })}
            </>
          )}
          {list("Resource library", d.assets)}
        </>
      );
    if (tab === "sequences")
      return (
        <>
          <p>
            AI calls use a mock adapter. Country clearance and brief approval
            are required. Manual tasks wait for completion.
          </p>
          {admin &&
            form(
              "Configure country",
              "country",
              {
                country: "",
                registry: "",
                disclosure: "area",
                basis: "",
                approved: "",
                approved_on: "date",
                callback: "tel",
                language: "",
                start: 9,
                end: 17,
                attempts: 2,
                gap: 3,
                consent: "check",
                enabled: "check",
              },
              {},
              "Consent requires documented evidence when checked. Leave disabled until reviewed.",
            )}
          {(admin || mgr) &&
            form("Save phone evidence", "phone", {
              contact: d.contacts,
              country: "",
              number: "tel",
              provider: "",
              found: "date",
              type: ["Mobile", "Direct", "Switchboard", "Unknown"],
              status: [
                "Unverified",
                "Reachable",
                "Wrong number",
                "Do not call",
              ],
              "registry?": "",
              "consent?": "",
              clearance: "check",
              "until?": "date",
            })}
          {mgr &&
            form(
              "Save template",
              "template",
              { name: "", lane: "", steps: "area" },
              {},
              "One follow-up per line, e.g. 3 | Manual task | No reply | Review the account",
            )}
          {list("Pending steps", d.steps, (r) => {
            const key = { sequence: r.sequence, offset: r.offset };
            return (
              <>
                {r.state === "Queued" &&
                  form(
                    "Apply template",
                    "apply",
                    { template: d.templates },
                    { sequence: r.sequence },
                  )}
                {form(
                  "Review step",
                  "reviewStep",
                  {
                    channel: ["Email", "Manual task"],
                    instruction: "area",
                    confirm: "check",
                  },
                  key,
                  "Email uses the approved draft copy.",
                )}
                {action("Preview AI call", {
                  ...key,
                  op: "previewStep",
                  channel: "AI call",
                })}
                {preview.sequence === r.sequence &&
                  preview.offset === r.offset && (
                    <>
                      {show(preview.brief)}
                      {form(
                        "Approve brief",
                        "reviewStep",
                        { only: "check", confirm: "check" },
                        {
                          ...key,
                          channel: "AI call",
                          instruction: r.instruction,
                          brief: preview.brief,
                        },
                        "Check Only to wait if uncallable. Otherwise the approved email is the fallback.",
                      )}
                    </>
                  )}
                {r.asset &&
                  form(
                    "Include resource offer",
                    "attach",
                    { confirm: "check" },
                    { ...key, asset: r.asset.id, revision: r.asset.revision },
                  )}
                {form(
                  "Assign experiment",
                  "assign",
                  { experiment: d.experiments, confirm: "check" },
                  key,
                  "Review both variants below before confirming.",
                )}
              </>
            );
          })}
          {list(
            "Manual tasks",
            d.tasks,
            (r) =>
              r.state === "Open" &&
              form("Complete task", "task", { note: "" }, { id: r.id }),
          )}
          {list("Call history", d.calls, (r) =>
            form(
              "Record outcome",
              "result",
              {
                status: d.results,
                "outcome?": d.outcomes,
                duration: 0,
                "summary?": "area",
                "transcript?": "area",
                "recording?": "url",
                "callback?": "date",
                "time?": "time",
                "name?": "",
                "email?": "email",
                "reason?": "",
              },
              { id: r.id },
              "Duration in seconds. Corrections require a reason.",
            ),
          )}
          {list("Templates", d.templates)}
          {list("Experiments", d.experiments)}
          {list("Phone records", d.phones)}
          <details>
            <summary>Country rules</summary>
            {show(d.countries)}
          </details>
        </>
      );
    if (tab === "learning")
      return (
        <>
          <p>
            Reply and meeting rates appear after {d.minimum} sends. Manager
            decisions are recorded for follow-through.
          </p>
          {form("Record meeting held", "meeting", { deal: d.deals, note: "" })}
          {mgr && (
            <>
              {form("Set minimum sample", "minimum", { minimum: d.minimum })}
              {form(
                "Test two questions",
                "experiment",
                { title: "", step: 3, minimum: d.minimum, A: "", B: "" },
                {},
                "Step is the original follow-up day. Enter two claim-free questions.",
              )}
            </>
          )}
          {list(
            "Experiments",
            d.experiments,
            (r) =>
              mgr &&
              r.state === "Open" &&
              action("Approve leading variant", { op: "winner", id: r.id }),
          )}
          {list(
            "Suggestions",
            d.suggestions,
            (r) =>
              mgr &&
              form(
                "Record decision",
                "decide",
                { decision: ["Accepted", "Rejected"], reason: "" },
                { code: r.code },
              ),
          )}
          <section>
            <h3>What works</h3>
            {Object.entries(d.counts).map(([k, v]) => (
              <details key={k}>
                <summary>By {k}</summary>
                {show(v)}
              </details>
            ))}
          </section>
          <details>
            <summary>Cost per outcome</summary>
            {show(d.cost)}
          </details>
          {list("Decisions", d.decisions)}
          {list("Outcome ledger", d.events)}
        </>
      );
    if (tab === "connections")
      return (
        <>
          {!admin &&
            form(
              "Daily digest",
              "digest",
              { hour: d.digest.hour ?? 8, email: "check" },
              {},
              "Workspace time. Check Email to send to your own address through your connected mailbox. " +
                (d.digest.email ? "Currently on." : "Currently off."),
            )}
          {d.calendars.map((c: R) => (
            <section key={c.provider}>
              <h3>
                {c.provider === "Gmail"
                  ? "Google Calendar"
                  : "Outlook Calendar"}
              </h3>
              {!c.configured ? (
                "OAuth client required"
              ) : c.connected ? (
                <>
                  {form(
                    "Find 20-minute slots",
                    "slots",
                    { date: "date" },
                    { provider: c.provider },
                  )}
                  {action("Disconnect", {
                    op: "disconnect",
                    provider: c.provider,
                  })}
                </>
              ) : (
                action("Connect", { op: "calendar", provider: c.provider })
              )}
            </section>
          ))}
          {admin && (
            <>
              <section>
                <h3>Integration settings</h3>
                {["CRM", "API", "Webhook"].map((k) => (
                  <details key={k}>
                    <summary>{k}</summary>
                    {Object.keys(d[k]).length ? (
                      <>
                        {show(d[k])}
                        {action("Revoke " + k, { op: "revoke", provider: k })}
                      </>
                    ) : (
                      "Unconfigured"
                    )}
                  </details>
                ))}
              </section>
              {form(
                "Save CRM configuration",
                "crm",
                {
                  provider: "",
                  secret: "password",
                  directions: "area",
                  mapping: "area",
                  schedule: "",
                },
                {},
                'Configuration only. Use JSON such as {"contact":"Both"} and {"email":"EmailAddress"}.',
              )}
              {action("Test CRM configuration", { op: "testCRM" })}
              {form(
                "Issue or replace API token",
                "token",
                {
                  signals: "check",
                  contacts: "check",
                  handoffs: "check",
                  calls: "check",
                  enquiries: "check",
                  results: "check",
                },
                {},
                "Workspace-wide access. Select only required permissions. Save the token immediately.",
              )}
              {form(
                "Enable outbound webhook",
                "hook",
                {
                  url: "url",
                  topic: ["signals", "contacts", "calls", "handoffs"],
                  secret: "password",
                },
                {},
                "Sends existing and new records. Requires an allowlisted HTTPS host and a signing secret of 32+ characters.",
              )}
              {list("Sync log", d.sync)}
            </>
          )}
        </>
      );
    if (tab === "sessions")
      return (
        <>
          <p>
            {
              d.sessions.filter(
                (s: R) =>
                  s.due?.slice(0, 7) === new Date().toISOString().slice(0, 7),
              ).length
            }{" "}
            sessions this month · Goal {d.target}
          </p>
          {mgr && (
            <>
              {form("Save association", "association", {
                name: "",
                type: d.types,
                city: "",
                country: "",
                contact: "",
                email: "email",
                owner: d.members,
                status: ["New", "Approached", "Interested", "Booked", "Paused"],
                action: "",
                due: "date",
              })}
              {form(
                "Link topic to service",
                "topic",
                { name: "", service },
                {},
                "Suggested topics · " + d.seeds.join(", "),
              )}
              {form("Prepare session request", "approach", {
                association: id,
                topic,
              })}
              {form("Schedule session", "session", {
                association: id,
                topic,
                date: "date",
                place: "",
                speaker: "",
                coordinator: "",
                registrations: 0,
              })}
              {form("Set monthly target", "sessionGoal", { target: d.target })}
            </>
          )}
          {list("Knowledge sessions", d.sessions, (r) =>
            form(
              "Import attendees",
              "attendees",
              { csv: "area" },
              { id: r.id },
              "company,country,contact,title,email,phone,domain",
            ),
          )}
          {list("Associations", id)}
          {list("Topics", topic)}
        </>
      );
    return (
      <>
        {form(
          "Log enquiry",
          "enquiry",
          {
            source: d.sources,
            company,
            contact: "",
            "email?": "email",
            asked: "area",
            date: "date",
            "content?": d.content,
          },
          {},
          "Add new companies in the directory first. Continue qualification in Sales.",
        )}
        {form("Log content", "content", {
          topic: "",
          date: "date",
          link: "url",
          audience: "",
          reach: 0,
        })}
        {form(
          "Import content",
          "contentCSV",
          { csv: "area" },
          {},
          "topic,date,link,audience,reach",
        )}
        <div className="gstats">
          {["reach", "enquiries", "qualified"].map((k) => (
            <div key={k}>
              {label(k)}
              <strong>
                {d.content.reduce(
                  (n: number, r: R) => n + Number(r[k] ?? r.data[k] ?? 0),
                  0,
                )}
              </strong>
            </div>
          ))}
        </div>
        {list("Enquiry inbox", d.enquiries)}
        {list("Content log", d.content)}
        {list("Topic ideas · last seven days", d.ideas)}
      </>
    );
  }
  return (
    <div className="growth operations">
      <div className="grow">
        <h2>{tabs[tab]}</h2>
        {actionRefresh()}
      </div>
      {!embedded && (
        <nav className="gtabs">
          {Object.keys(tabs)
            .filter(
              (k) =>
                !admin || ["connections", "sequences", "watch"].includes(k),
            )
            .map((k) => (
              <button
                key={k}
                disabled={busy}
                aria-pressed={tab === k}
                onClick={() => choose(k)}
              >
                {tabs[k]}
              </button>
            ))}
        </nav>
      )}
      {msg && (
        <section role="status" className="opsnotice">
          {msg}
          <button onClick={() => note("")}>Dismiss</button>
        </section>
      )}
      {Object.keys(out).length > 0 && (
        <section role="status" className="opsnotice">
          <button onClick={() => result({})}>Close</button>
          {show(out)}
        </section>
      )}
      <div key={tab} className="gstack">
        {d.tab === tab ? panel() : msg ? null : "Loading…"}
      </div>
    </div>
  );
  function actionRefresh() {
    return (
      <button
        disabled={busy}
        onClick={() => {
          note("");
          load();
        }}
      >
        Refresh
      </button>
    );
  }
}
