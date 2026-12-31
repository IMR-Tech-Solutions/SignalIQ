"use client";
import { useState, useEffect, FormEvent, ReactNode } from "react";
import {
  ChartNoAxesCombined,
  History,
  Library,
  ShieldCheck,
  ListChecks,
  ArrowRight,
} from "lucide-react";
import { SignalContacts } from "./Contacts";
type R = Record<string, any>;
const tabs = [
  ["scorecard", "Scorecard", ChartNoAxesCombined],
  ["relationships", "Reactivation", History],
  ["dossiers", "Dossiers", Library],
  ["health", "Mailbox health", ShieldCheck],
  ["claims", "Claim checks", ListChecks],
] as const;
const labels: R = {
  india: "India / day",
  international: "International / day",
  partners: "Active partners / 90 days",
  bookings: "Bookings / month ₹",
  budget: "Monthly budget ₹",
  fx: "₹ per model cost unit",
  credit: "₹ per provider credit",
  minute: "₹ per call minute",
  initial: "Starting sends / day",
  weekly: "Weekly increase",
  minimum: "Minimum sample",
  threshold: "Pause above %",
  window: "Rolling days",
  domain: "Per domain / day",
  company: "People per company / week",
  client: "Client or opportunity · days",
  active: "Active or watched · days",
  other: "Other · days",
  input_rate: "Input / million tokens",
  output_rate: "Output / million tokens",
  spend: "Model cap / company",
  monthlySpend: "Monthly model cap",
  fetches: "Fetch cap / company",
  monthly: "Monthly fetch cap",
  date: "History date",
  timing: "Next project date",
  owner: "Owner email",
  reason: "Loss reason",
  value: "Proposal value",
  contact: "Contact name",
};
const channels = [
  "Signal",
  "Partner",
  "Reactivation",
  "Association",
  "Awareness",
  "Manual",
];
const money = (n: any) =>
  "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const date = (v: any) => v?.slice(0, 10) || "—";
function field(
  k: string,
  v: any = "",
  type = "text",
  title = "",
  required = false,
) {
  return (
    <label key={k}>
      {title || labels[k] || k}
      <input
        type={type}
        name={k}
        defaultValue={v ?? ""}
        required={required}
        step={type === "number" ? "any" : undefined}
        min={type === "number" ? 0 : undefined}
      />
    </label>
  );
}
function select(k: string, items: any[], v = "", title = "", empty = "") {
  return (
    <label key={k}>
      {title || k}
      <select name={k} defaultValue={v}>
        {empty && <option value="">{empty}</option>}
        {items.map((i) => (
          <option value={i.id ?? i} key={i.id ?? i}>
            {i.name ?? i}
          </option>
        ))}
      </select>
    </label>
  );
}
function toggle(k: string, title: string, v = false) {
  return (
    <label key={k} className="gcheck">
      <input type="checkbox" name={k} defaultChecked={v} />
      {title}
    </label>
  );
}
function nums(p: R) {
  return Object.keys(p)
    .filter((k) => typeof p[k] === "number")
    .map((k) => field(k, p[k], "number", "", true));
}
function table(head: string, rows: any[][]) {
  return rows.length ? (
    <div className="gtable">
      <table>
        <thead>
          <tr>
            {head.split("|").map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{v ?? "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <p>No records yet.</p>
  );
}
function stats(o: R) {
  return (
    <div className="gstats">
      {Object.entries(o).map(([k, v]) => (
        <div key={k}>
          <small>{k}</small>
          <strong>{v}</strong>
        </div>
      ))}
    </div>
  );
}
function file64(f: File) {
  return new Promise<string>((ok, no) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = no;
    r.readAsDataURL(f);
  });
}
export default function Growth({
  initial,
  api,
  user,
  draft,
  go,
}: {
  initial: string;
  api: (path: string, data?: object) => Promise<any>;
  user: R;
  draft: (sid: string) => void;
  go: (name: string) => void;
}) {
  const [tab, pick] = useState(initial ? "dossiers" : "scorecard"),
    [company, choose] = useState(initial),
    [days, period] = useState(30),
    [q, ask] = useState(""),
    [data, set] = useState<R>(),
    [busy, work] = useState(false),
    [note, say] = useState(""),
    [rev, refresh] = useState(0),
    [sheet, map] = useState<R>(),
    [gap, focus] = useState(""),
    [checks, show] = useState<R[]>([]);
  const manager = user.role === "Manager";
  const path =
    "growth/" +
    tab +
    "?days=" +
    days +
    (company ? "&company=" + company : "") +
    "&q=" +
    encodeURIComponent(q);
  useEffect(() => {
    let alive = true;
    set(undefined);
    api(path)
      .then((x) => {
        if (alive) set({ ...x, loadedPath: path });
      })
      .catch((e) => {
        if (alive) say(e.message);
      });
    return () => {
      alive = false;
    };
  }, [path, rev, api]);
  function open(c: string) {
    choose(c);
    ask("");
    focus("");
    pick("dossiers");
  }
  async function run(d: R) {
    work(true);
    say("");
    try {
      if (d.file instanceof File) {
        if (d.file.size > 10000000) throw Error("Choose a file under 10 MB.");
        if (d.file.size) {
          d.source = d.file.name;
          d.file = await file64(d.file);
        } else delete d.file;
      }
      const x = await api("growth", { company, ...d });
      if (d.op === "read") {
        map({ ...x, file: d.file, index: d.sheet || 0 });
        return;
      }
      if (x.checks) show(x.checks);
      if (d.op === "import") map(undefined);
      say(x.message || "Saved");
      set(undefined);
      refresh((v) => v + 1);
    } catch (e: any) {
      say(e.message);
    } finally {
      work(false);
    }
  }
  function form(
    action: string | ((v: R) => void),
    children: ReactNode,
    label = "Save",
    extra: R = {},
  ) {
    return (
      <form
        onSubmit={(e: FormEvent<HTMLFormElement>) => {
          e.preventDefault();
          const f = e.currentTarget;
          const d: R = Object.fromEntries(new FormData(f));
          for (const t of Array.from(
            f.querySelectorAll<HTMLInputElement>("input[type=checkbox]"),
          ))
            d[t.name] = t.checked;
          typeof action === "string"
            ? run({ ...d, ...extra, op: action })
            : action(d);
        }}
      >
        {children}
        <button className="gmain" disabled={busy}>
          {label}
        </button>
      </form>
    );
  }
  function score(x: R) {
    const { money: m, plan: p, daily: a } = x;
    const pct = (n: number, d: number) =>
      d ? (((n || 0) * 100) / d).toFixed(1) + "%" : "—";
    const name = (id: string) =>
      x.members.find((m: R) => m.id === id)?.name || "Team";
    return (
      <>
        <div className="grow">
          <div>
            <small>Week of {x.week}</small>
            <h2>Monday review</h2>
          </div>
          <button onClick={() => go("Sales")}>
            Open pipeline <ArrowRight size={15} />
          </button>
        </div>
        {stats({
          "Signed this month": money(m.Booking),
          "Monthly goal": money(p.bookings),
          "Cash collected": money(m.Payment),
          "Priced spend":
            user.role === "Executive" ? "Manager view" : money(m.priced),
        })}
        <section>
          <h3>Weekly scorecard</h3>
          <p>Planning targets · Change compares this week with last week.</p>
          {table(
            "Activity|Owner|Target|Actual|Gap|Change",
            x.weekly.map((r: R) => [
              r.metric,
              name(r.owner),
              r.target,
              r.actual,
              <span className={r.gap ? "gwarn" : "gok"}>{r.gap}</span>,
              (r.trend > 0 ? "+" : "") + r.trend,
            ]),
          )}
          {!!x.byOwner?.length && (
            <details>
              <summary>Activity by owner</summary>
              {table(
                "Owner|Activity|Actual|Change",
                x.byOwner.map((r: R) => [
                  name(r.owner),
                  r.metric,
                  r.actual,
                  r.trend,
                ]),
              )}
            </details>
          )}
          <div className="grow">
            <b>
              Today · India {a.india || 0} / {p.india}
            </b>
            <b>
              International {a.international || 0} / {p.international}
            </b>
            <b>
              Active partners · 90 days {a.partners || 0} / {p.partners}
            </b>
          </div>
          <small>
            Illustrative mix · 2 feasibility projects at ₹3.5 lakh and 1
            diligence project at ₹3 lakh. Weekly ranges start at 2–3 partner
            meetings, 4–5 opportunities and 2–3 proposals.
          </small>
        </section>
        <section>
          <h3>
            Open opportunities · {x.pipeline.filter((r: R) => !r.action).length}{" "}
            without a next action
          </h3>
          {table(
            "Company|Stage|Owner|Value|Expected close|Next action|Due",
            x.pipeline.map((r: R) => [
              r.company,
              r.stage,
              r.owner,
              money(r.value),
              r.close,
              r.action || <b className="gwarn">Missing</b>,
              r.due,
            ]),
          )}
        </section>
        <section>
          <div className="grow">
            <h3>Channel review</h3>
            <div>
              {[30, 60, 90].map((n) => (
                <button
                  key={n}
                  aria-pressed={days === n}
                  onClick={() => period(n)}
                >
                  {n} days
                </button>
              ))}
            </div>
          </div>
          {table(
            "Channel|Prospects|Replies|Positive rate|Baseline|Qualified|Pipeline|Proposals|Wins|Booked|Margin|Hours|Spend",
            Object.keys(x.channels).map((k) => {
              const v = x.channels[k],
                b = x.baseline[k];
              return [
                k,
                v.prospects || 0,
                v.replies || 0,
                pct(v.positive, v.touches),
                b ? pct(b[1], b[0]) : "—",
                v.qualified || 0,
                money(v.pipeline),
                v.proposed || 0,
                v.wins || 0,
                money(v.value),
                v.costed ? money(v.margin) : "—",
                v.hours || 0,
                money(v.spend),
              ];
            }),
          )}
          <small>
            Positive replies per email sent. Signal pilot · 2 positive responses
            from 200. Margin includes costed bookings only. Channel spend
            includes logged expenses and priced minutes.
          </small>
          {manager && (
            <details>
              <summary>Benchmark and opportunity costs</summary>
              {form(
                "baseline",
                <>
                  {select("channel", channels)}
                  {field("sent", "", "number")}
                  {field("positive", "", "number")}
                </>,
                "Save benchmark",
              )}
              {x.deals.length > 0 &&
                form(
                  "cost",
                  <>
                    {select(
                      "id",
                      x.deals.map((r: R) => ({
                        id: r.id,
                        name: r.company + " · " + r.stage,
                      })),
                      "",
                      "Opportunity",
                    )}
                    {field("cost", "", "number", "Delivery cost ₹")}
                  </>,
                  "Save cost",
                )}
            </details>
          )}
        </section>
        {user.role !== "Executive" && (
          <section>
            <h3>
              Monthly budget · {money(m.priced)} of {money(p.budget)}
            </h3>
            <progress max={p.budget || 1} value={m.priced || 0} />
            <p>
              {money(p.budget - (m.priced || 0))} remaining · excluding salaries
            </p>
            {table("Expense|Usage|Priced amount", [
              ["Manual entries", "Events, travel, materials", money(m.Expense)],
              [
                "Model calls",
                m.modelUnits || 0,
                p.fx ? money(p.fx * m.modelUnits) : "Rate unset",
              ],
              [
                "Provider credits",
                m.credits || 0,
                p.credit ? money(p.credit * m.credits) : "Rate unset",
              ],
              [
                "Calls",
                m.unpricedMinutes
                  ? m.unpricedMinutes + " unpriced minutes"
                  : "Logged minutes",
                p.minute ? money(m["Call minutes"]) : "Rate unset",
              ],
            ])}
            <small>
              Unpriced usage excluded · {m.unpricedCalls || 0} model calls
              without cost. Platform classification costs visible to platform
              admins.
            </small>
          </section>
        )}
        <details>
          <summary>Log activity or an expense</summary>
          {form(
            "activity",
            <>
              {select("kind", [
                "Expense",
                "Call minutes",
                "Hours",
                "Association contacts",
                "Videos",
              ])}
              {select("channel", channels)}
              {field("day", x.today, "date")}
              {field("n", "", "number", "Amount ₹ or units", true)}
              {field("note", "", "text", "Description", true)}
            </>,
            "Record",
          )}
          {table(
            "Day|Channel|Entry|Units|Note",
            x.entries.map((r: R) => [r.day, r.channel, r.kind, r.n, r.note]),
          )}
        </details>
        {manager && (
          <details>
            <summary>Goals, owners and rates</summary>
            {form(
              "goals",
              <>
                {nums(p)}
                {Object.keys(x.goals).map((k) => (
                  <div key={k}>
                    {field(k, x.goals[k], "number", "", true)}
                    {select(
                      "owner" + k,
                      x.members,
                      x.owners[k],
                      "Owner",
                      "Team",
                    )}
                  </div>
                ))}
              </>,
              "Save goals",
            )}
          </details>
        )}
      </>
    );
  }
  function warm(x: R) {
    return (
      <>
        <h2>Client reactivation</h2>
        {stats({
          Relationships: x.rows.length,
          "With history": x.rows.filter((r: R) => r.history && r.discussed)
            .length,
          "To fix": x.issues.length,
        })}
        {manager && (
          <>
            <details open={!!sheet}>
              <summary>Import a worksheet or CSV</summary>
              <p>
                Use work contact details only. Include country for new
                companies, ISO dates and owner email. Match by email first, then
                company and name.
              </p>
              {form(
                "read",
                <input type="file" required name="file" accept=".xlsx,.csv" />,
                "Preview",
              )}
              {sheet && (
                <>
                  <select
                    aria-label="Worksheet"
                    value={sheet.index}
                    onChange={(e) =>
                      run({
                        op: "read",
                        file: sheet.file,
                        sheet: +e.target.value,
                      })
                    }
                  >
                    {sheet.sheets.map((n: string, i: number) => (
                      <option key={i} value={i}>
                        {n}
                      </option>
                    ))}
                  </select>
                  {table(sheet.headers.join("|"), sheet.rows.slice(0, 3))}
                  <div key={sheet.index}>
                    {form(
                      (v) =>
                        run({
                          op: "import",
                          rows: sheet.rows.map((row: any[]) =>
                            Object.fromEntries(
                              x.fields.map((k: string) => [k, row[v[k]] || ""]),
                            ),
                          ),
                        }),
                      x.fields.map((k: string) =>
                        select(
                          k,
                          sheet.headers.map((n: string, i: number) => ({
                            id: String(i),
                            name: n,
                          })),
                          String(
                            sheet.headers.findIndex(
                              (n: string) => n.toLowerCase().trim() === k,
                            ),
                          ),
                          labels[k] || k,
                          "Skip",
                        ),
                      ),
                      "Link " + sheet.rows.length + " rows",
                    )}
                  </div>
                </>
              )}
            </details>
            {[
              ...x.issues,
              { fields: {}, problem: "Add or update one relationship" },
            ].map((r: R) => (
              <details key={r.id || "new"}>
                <summary>
                  {r.fields.company} · {r.problem}
                </summary>
                {form(
                  (v) => run({ op: "import", rows: [{ ...v, issue: r.id }] }),
                  <>
                    {x.fields.map((k: string) =>
                      k === "segment"
                        ? select(
                            k,
                            x.segments,
                            r.fields[k] || "Business contact",
                          )
                        : k === "strength"
                          ? select(
                              k,
                              ["Strong", "Medium", "Weak"],
                              r.fields[k] || "Medium",
                            )
                          : k === "service"
                            ? select(
                                k,
                                x.services,
                                r.fields[k],
                                "Service",
                                "Unlinked",
                              )
                            : field(
                                k,
                                r.fields[k],
                                ["date", "timing"].includes(k)
                                  ? "date"
                                  : "text",
                              ),
                    )}
                    {r.id &&
                      toggle("use_existing", "Confirm existing contact match")}
                  </>,
                  "Link record",
                )}
              </details>
            ))}
            <details>
              <summary>Default question</summary>
              {form(
                "question",
                <textarea name="question" defaultValue={x.question} />,
              )}
            </details>
          </>
        )}
        {!!x.past?.length && (
          <details>
            <summary>Lost proposals to revisit</summary>
            {table(
              "Company|Reference|Service|Reason",
              x.past.map((r: R) => [
                r.company,
                r.reference,
                r.service,
                r.reason,
              ]),
            )}
          </details>
        )}
        <p>{x.question}</p>
        {x.rows.map((r: R) => (
          <section key={r.id}>
            <div className="grow">
              <div>
                <small>
                  {r.segment} · {r.strength} · Priority {r.priority}
                </small>
                <h3>
                  {r.contact} · {r.company}
                </h3>
                <p>
                  {r.email || r.phone} · {r.owner} · {r.service || "No service"}
                </p>
              </div>
              <button onClick={() => open(r.company_id)}>Dossier</button>
            </div>
            <p>
              {date(r.discussed)} ·{" "}
              {r.history ||
                "No previous conversation. Use Signal Engine for normal outreach."}
            </p>
            <small>
              {r.projects?.join(" · ")}{" "}
              {Object.values(r.details || {}).join(" · ")}
            </small>
            {r.review ? (
              <>
                <SignalContacts sid={r.review} api={api} />
                <button onClick={() => draft(r.review)}>Review draft</button>
              </>
            ) : r.history &&
              r.discussed &&
              r.service &&
              r.owner_id === user.id ? (
              <button onClick={() => run({ op: "prepare", id: r.id })}>
                Verify contact
              </button>
            ) : (
              <button onClick={() => go("Signal Engine")}>Signal Engine</button>
            )}
          </section>
        ))}
        {!x.rows.length && (
          <p>Import a relationship to start a personalised sequence.</p>
        )}
      </>
    );
  }
  function dossier(x: R) {
    const cfg = x.settings,
      keys = Object.keys(x.fields || {}),
      sections = [...new Set(keys.map((k) => k.split(" / ")[0]))];
    function rows(a: R[]) {
      return a.map((r: R, i: number) => (
        <article key={i}>
          <small>
            {r.field} · {r.conflict ? "Conflicting · " : ""}
            {r.stale ? "Out of date · " : ""}
            {r.status} {r.confidence}
          </small>
          <b>{r.val}</b>
          <p>{r.excerpt}</p>
          <small>
            {r.source} · Published {date(r.published)} · Retrieved {date(r.at)}{" "}
            {r.actor} · {r.public ? "Public directory" : "Workspace"} {r.id}
          </small>
          {(manager || user.platform_admin) &&
            r.id &&
            (r.conflict || r.status === "AI-extracted") && (
              <button onClick={() => run({ op: "resolve", id: r.id })}>
                Confirm this value
              </button>
            )}
        </article>
      ));
    }
    return (
      <>
        <h2>Company dossiers</h2>
        <select
          aria-label="Company"
          value={company}
          onChange={(e) => open(e.target.value)}
        >
          <option value="">Select a directory company</option>
          {x.companies.map((r: R) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>
        {manager && (
          <details>
            <summary>Research settings and integrations</summary>
            <p>
              Saved sources and uploads work locally. External research requires
              a permitted HTTPS link. AI extraction sends selected text to the
              configured server provider. Set both rates in the same currency
              per million tokens.
            </p>
            {form(
              "settings",
              <>
                {toggle("light", "Light depth", cfg.light)}
                {toggle("external", "Enable external links", cfg.external)}
                {toggle("ai", "Enable AI extraction", cfg.ai)}
                {select("provider", ["Claude", "OpenAI"], cfg.provider)}
                {field("model", cfg.model)}
                {nums(cfg)}
              </>,
            )}
            {form(
              "field",
              <>
                {field("field", gap, "text", "Section / Field", true)}
                {field("weight", x.fields?.[gap]?.weight || 1, "number")}
                {field(
                  "days",
                  x.fields?.[gap]?.days || 90,
                  "number",
                  "Age limit in days",
                )}
              </>,
              "Save field",
            )}
          </details>
        )}
        {x.alerts.length > 0 && (
          <details>
            <summary>Material signals · {x.alerts.length}</summary>
            {x.alerts.map((r: R) => (
              <button key={r.id} onClick={() => open(r.company_id)}>
                {date(r.at)} · {r.legal_name} · {r.val}
              </button>
            ))}
          </details>
        )}
        {!company ? (
          <p>Choose a company to see its evidence, gaps and timeline.</p>
        ) : (
          <>
            <div className="grow">
              <div>
                <h3>{x.company.legal_name}</h3>
                <small>
                  {cfg.light ? "Light" : "Full"} · Refresh every {x.refresh}{" "}
                  days · Compatibility {x.eligible ? "ready" : "on hold"}
                </small>
              </div>
              <button onClick={() => run({ op: "build" })}>
                Build dossier
              </button>
              {!x.offline &&
                ["pdf", "docx"].map((f) => (
                  <a
                    key={f}
                    href={"/api/growth/export/" + company + "/" + f}
                    download
                  >
                    {f.toUpperCase()}
                  </a>
                ))}
            </div>
            {stats({
              Completeness: x.complete + "%",
              Freshness: x.fresh + "%",
              "Missing or stale": x.gaps.length,
            })}
            <section>
              {form(
                (v) => ask(v.q),
                field("q", q, "search", "Search stored facts", true),
                "Ask dossier",
              )}
              {q &&
                (x.answers.length ? (
                  rows(x.answers)
                ) : (
                  <p>No current sourced answer found.</p>
                ))}
            </section>
            <section>
              <h3>Research a field</h3>
              <select
                aria-label="Research field"
                value={gap || keys[0]}
                onChange={(e) => focus(e.target.value)}
              >
                {keys.map((k) => (
                  <option key={k} value={k}>
                    {k}
                    {x.gaps.includes(k) ? " · gap" : ""}
                  </option>
                ))}
              </select>
              {form(
                "research",
                <>
                  <input
                    name="file"
                    aria-label="Business document"
                    type="file"
                    accept=".pdf,.docx,.pptx"
                  />
                  {manager && cfg.external && (
                    <>
                      {field("url", "", "url", "Permitted HTTPS link")}
                      {toggle("terms", "Site terms permit retrieval")}
                    </>
                  )}
                  {manager && cfg.ai && toggle("ai", "Extract with AI")}
                </>,
                "Research",
                { field: gap || keys[0] },
              )}
              <small>
                Leave the file and link empty to search the Knowledge Centre.
                Only upload business information.
              </small>
              <details>
                <summary>Add a sourced fact</summary>
                {form(
                  "fact",
                  <>
                    {user.platform_admin &&
                      toggle(
                        "public",
                        "Publish verified public URL evidence to the shared directory. Never include uploads or private notes.",
                      )}
                    {field("val", "", "text", "Value", true)}
                    {field("source", "", "text", "Source or URL", true)}
                    {field("published", "", "date")}
                    {field("excerpt", "", "text", "Supporting excerpt", true)}
                    {select("confidence", ["High", "Medium", "Low"])}
                    {select(
                      "contact_id",
                      x.contacts,
                      "",
                      "Business contact",
                      "None",
                    )}
                  </>,
                  "Add fact",
                  { field: gap || keys[0] },
                )}
              </details>
              <details>
                <summary>Research history · {x.sources.length}</summary>
                {x.sources.map((r: R) => (
                  <article key={r.id}>
                    {date(r.at)} · {r.scope} · {r.state}
                    <p>{r.source}</p>
                    <pre>{r.preview}</pre>
                    {r.preview && cfg.ai && manager && (
                      <button
                        onClick={() =>
                          run({
                            op: "research",
                            saved: r.id,
                            ai: true,
                            field: gap || keys[0],
                          })
                        }
                      >
                        Extract with AI
                      </button>
                    )}
                  </article>
                ))}
              </details>
            </section>
            {sections.map((s) => (
              <details key={s}>
                <summary>
                  {s} ·{" "}
                  {
                    x.rows.filter((r: R) => r.field.startsWith(s + " / "))
                      .length
                  }
                </summary>
                {s === "Analysis" && (
                  <>
                    <p>AI analysis · Interpretations based on cited facts</p>
                    <pre>{x.analysis?.body}</pre>
                    {manager && cfg.ai && (
                      <button
                        onClick={() => run({ op: "research", analysis: true })}
                      >
                        Analyse confirmed facts
                      </button>
                    )}
                  </>
                )}
                {s === "Risks and sensitivities" && (
                  <p>Private context. Excluded from outreach.</p>
                )}
                {rows(x.rows.filter((r: R) => r.field.startsWith(s + " / ")))}
                {s === "Timeline" &&
                  table(
                    "Date|Event|Source",
                    x.timeline.map((r: R) => [r.day, r.title, r.source]),
                  )}
                {s === "Relationship" &&
                  x.projects.map((r: R) => <p key={r.id}>{r.title}</p>)}
                {keys
                  .filter((k) => k.startsWith(s + " / "))
                  .map((k) => (
                    <button
                      key={k}
                      onClick={() => {
                        focus(k);
                        document
                          .querySelector('[aria-label="Research field"]')
                          ?.scrollIntoView({ block: "center" });
                      }}
                    >
                      {k.split(" / ")[1]} · {x.fields[k].weight} pts ·{" "}
                      {x.fields[k].days}d {x.gaps.includes(k) ? " · gap" : ""}
                    </button>
                  ))}
              </details>
            ))}
          </>
        )}
      </>
    );
  }
  function health(x: R) {
    return (
      <>
        <h2>Mailbox health</h2>
        <p>
          Use a separate sending domain for cold outreach. Review DNS with your
          mail provider before enabling sends.
        </p>
        {stats({
          "Starting limit": x.settings.initial + "/day",
          "Weekly increase": "+" + x.settings.weekly,
          "Recipient domain": x.settings.domain + "/day",
          "Pause above": x.settings.threshold + "%",
        })}
        {(manager || user.role === "Admin") && (
          <details>
            <summary>Safety limits</summary>
            {form("safety", nums(x.settings))}
          </details>
        )}
        <section>
          <h3>Sending domains</h3>
          {!x.boxes.length && (
            <button onClick={() => go("Sequences")}>Connect a mailbox</button>
          )}
          {x.boxes.map((b: R) => (
            <article key={b.address}>
              <b>
                {b.address} · {b.paused ? "Paused" : "Connected"}
              </b>
              <p>
                {b.limit} per day · {b.bounced} bounces / {b.sent} sends in{" "}
                {x.settings.window} days
              </p>
              {b.problem}
              {Object.entries({
                SPF: "Authorise the mail provider in SPF",
                DKIM: "Publish the provider selector and enable signing",
                DMARC: "Publish a _dmarc policy",
              }).map(([k, msg]) => (
                <p key={k} className={b.records[k] ? "gok" : "gwarn"}>
                  {k} · {b.records[k] ? "Pass" : "Fail · " + msg}
                </p>
              ))}
            </article>
          ))}
        </section>
        <details>
          <summary>Health history</summary>
          {table(
            "Date|Domain|Check|Passed",
            x.history.map((r: R) => [
              date(r.at),
              r.domain,
              r.reason,
              Object.keys(r.records)
                .filter((k) => r.records[k])
                .join(", "),
            ]),
          )}
        </details>
        <div className="grow">
          <h3>Reply review</h3>
          <button onClick={() => go("Sales")}>Sales handoff</button>
        </div>
        {!x.replies.length && <p>Matched inbox replies will appear here.</p>}
        {x.replies.map((r: R) => (
          <section key={r.id}>
            <b>
              {r.recipient} · {r.kind}
            </b>
            <p>{r.excerpt}</p>
            <small>{r.data.issue || r.data.intro}</small>
            {r.data.relationship && (
              <button onClick={() => pick("relationships")}>
                Verify introduction in Reactivation
              </button>
            )}
            {r.kind === "Interested" && (
              <small>
                Choose an available time from your calendar and record the
                agreed slot below.
              </small>
            )}
            {r.kind === "Plan or proposal" && (
              <button onClick={() => go("Sales")}>
                Review requirement and qualification
              </button>
            )}
            {form(
              "correct",
              <>
                {select("kind", x.kinds, r.kind)}
                {field("date", r.data.date, "date", "Return or follow-up date")}
                {field("name", r.data.name, "text", "Referral name")}
                {field("email", r.data.email, "email", "Referral email")}
                {field("requirement", r.data.requirement)}
                {select(
                  "service",
                  x.services,
                  r.data.service,
                  "Service",
                  "None",
                )}
                {field("meeting", r.data.meeting, "datetime-local")}
              </>,
              "Save review",
              { id: r.sequence_id, uid: r.uid },
            )}
          </section>
        ))}
      </>
    );
  }
  function log(x: R) {
    const result = (a: R[]) =>
      table(
        "Statement|Evidence",
        a.map((r) => [
          r.text,
          <span className={r.ok ? "gok" : "gwarn"}>{r.source}</span>,
        ]),
      );
    return (
      <>
        <h2>Claim checks</h2>
        <p>
          Remove unsupported statements or use the exact wording of a current
          confirmed record. Review revised text again before approval.
        </p>
        <section>
          {form(
            (v) => run({ op: "brief", ...v }),
            <>
              {select("company", x.companies, company, "Company")}
              <textarea
                required
                name="text"
                placeholder="Call brief to check"
              />
            </>,
            "Check brief",
          )}
          {checks.length > 0 && result(checks)}
        </section>
        {x.rows.map((r: R) => (
          <details key={r.id}>
            <summary>
              <span
                className={r.checks.every((v: R) => v.ok) ? "gok" : "gwarn"}
              >
                {r.checks.every((v: R) => v.ok) ? "Clear" : "Blocked"}
              </span>{" "}
              · {r.kind} · {date(r.at)}
            </summary>
            <small>{r.ref}</small>
            {result(r.checks)}
          </details>
        ))}
      </>
    );
  }
  return (
    <div className="growth">
      <div className="gtabs">
        {tabs.map(([k, title, Icon]) => (
          <button
            key={k}
            disabled={busy}
            aria-pressed={tab === k}
            onClick={() => {
              pick(k);
              say("");
            }}
          >
            <Icon size={17} />
            {title}
          </button>
        ))}
      </div>
      {(note || busy) && (
        <div role="status" onClick={() => say("")}>
          {busy ? "Working…" : note}
        </div>
      )}
      {!data || data.loadedPath !== path ? (
        <p>{!busy && "Loading…"}</p>
      ) : (
        <div key={path + rev} className="gstack" inert={busy} aria-busy={busy}>
          {tab === "scorecard"
            ? score(data)
            : tab === "relationships"
              ? warm(data)
              : tab === "dossiers"
                ? dossier(data)
                : tab === "health"
                  ? health(data)
                  : log(data)}
        </div>
      )}
    </div>
  );
}
