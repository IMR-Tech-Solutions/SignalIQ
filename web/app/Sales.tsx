"use client";
import {AccountBrief} from "./Operations";
import { useState, useEffect, FormEvent, ReactNode } from "react";
import { ArrowRight, ArrowLeft, Plus, Inbox } from "lucide-react";
type R = Record<string, any>;
type Api = (s: string, d?: object) => Promise<any>;
const today = new Date().toISOString().slice(0, 10);
const money = (v: any) =>
  "₹" + Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const label = (s: string) =>
  s[0].toUpperCase() + s.slice(1).replaceAll("_", " ");
const stringify = (v: any): string =>
  v == null
    ? "—"
    : Array.isArray(v)
      ? v.map(stringify).join(", ")
      : typeof v === "object"
        ? Object.entries(v)
            .map(([k, x]) => label(k) + " · " + stringify(x))
            .join("\n")
        : String(v);
function input(
  k: string,
  l = label(k),
  v: any = "",
  type = "text",
  req = true,
) {
  return (
    <label key={k}>
      {l}
      {type === "area" ? (
        <textarea name={k} rows={4} defaultValue={v || ""} required={req} />
      ) : (
        <input
          name={k}
          type={type}
          required={req}
          defaultValue={v ?? ""}
          min={type === "number" ? 0 : undefined}
          step={type === "number" ? ".01" : undefined}
        />
      )}
    </label>
  );
}
function pick(k: string, l: string, a: any[], v?: string, blank?: string) {
  return (
    <label key={k}>
      {l}
      <select name={k} defaultValue={v || ""} required={!blank}>
        {blank && <option value="">{blank}</option>}
        {a.map((o) => (
          <option key={o.id || o} value={o.id || o}>
            {o.name || o.title || o}
          </option>
        ))}
      </select>
    </label>
  );
}
function tick(k: string, l: string, req = true, v = false) {
  return (
    <label className="tick">
      <input name={k} type="checkbox" defaultChecked={v} required={req} />
      {l}
    </label>
  );
}
function tabs(names: string[], value: string, choose: (s: string) => void) {
  return (
    <div className="slTabs">
      {names.map((n) => (
        <button key={n} aria-pressed={value === n} onClick={() => choose(n)}>
          {n}
        </button>
      ))}
    </div>
  );
}
function table(rows: R[], cols: string) {
  const names = cols.split(" ");
  return rows.length ? (
    <div className="slTable">
      <table>
        <thead>
          <tr>
            {names.map((n) => (
              <th key={n}>{label(n)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {names.map((n) => (
                <td key={n}>{stringify(r[n])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <p className="slEmpty">No records yet</p>
  );
}
function panel(name: string, body: ReactNode) {
  return (
    <section className="panel">
      <h3>{name}</h3>
      {body}
    </section>
  );
}
function button(s: string) {
  return <button className="primary">{s}</button>;
}
function vals(e: FormEvent<HTMLFormElement>): R {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget));
}
function upload(fn: (s: string) => void, accept = ".pdf,.docx") {
  return (
    <input
      type="file"
      accept={accept}
      onChange={(e) => {
        let f = e.target.files?.[0];
        if (f) {
          const r = new FileReader();
          r.onload = () => fn(String(r.result));
          r.readAsDataURL(f);
        }
      }}
    />
  );
}
const next: R = {
  Qualified: "Discovery and scope",
  "Discovery and scope": "Methodology",
  "Proposal sent": "Negotiation",
  Signed: "Delivery handover",
  "Delivery handover": "Delivered",
};
export default function Sales({
  api,
  user,
  studio,
  go,
}: {
  api: Api;
  user: R;
  studio: boolean;
  go: (n: string) => void;
}) {
  const [x, set] = useState<R>({}),
    [tab, view] = useState(studio ? "Opportunities" : "Dashboard"),
    [id, choose] = useState(""),
    [y, detail] = useState<R>({}),
    [z, doc] = useState<R>({}),
    [msg, say] = useState(""),
    [busy, lock] = useState(false),
    [q, search] = useState(""),
    [key, select] = useState(""),
    [mode, section] = useState("Brief"),
    [sub, subtab] = useState("Segments"),
    [kind, changeKind] = useState("Proposal"),
    [link, share] = useState(""),
    [error, fail] = useState(false);
  const manager = user.role === "Manager",
    owner = user.commercial_owner;
  async function run(fn: () => Promise<any>) {
    lock(true);
    say("");
    fail(false);
    try {
      await fn();
    } catch (e) {
      say((e as Error).message);
      fail(true);
    } finally {
      lock(false);
    }
  }
  async function load(t = tab, i = id) {
    const data = await api("sales");
    if (t === "Library") data.library = await api("studio");
    if (t === "Re-match") data.matches = await api("sales/matches");
    if (i) {
      const r = await api("sales/" + i);
      detail(r);
      if (t === "Opportunities") doc(await api("studio/" + i));
    }
    set(data);
    choose(i);
    view(t);
  }
  useEffect(() => {
    run(() => load());
  }, []);
  function nav(t: string, i = "") {
    search("");
    section("Brief");
    share("");
    window.scrollTo(0, 0);
    run(() => load(t, i));
  }
  const p = y.deal,
    a = p?.data || {},
    rows: R[] = x.rows || [],
    services = x.services || [],
    sign = !!a.signed;
  function act(op: string, d: R, route = "sales") {
    run(async () => {
      const res = await api(route, {
        ...d,
        op,
        ...(id
          ? { id, ...(route === "sales" ? { version: p.version } : {}) }
          : {}),
      });
      if (res.error) throw Error(res.error);
      if (res.token) share(res.token);
      if (["version", "revoke", "brief"].includes(op)) share("");
      const dest = op === "new" ? "Pipeline" : tab;
      await load(dest, route === "studio" ? id : res.id || "");
      if (op === "brief") section("Document");
      if (op === "qualify" && !res.id) {
        say("Qualified and assigned to the commercial owner.");
        return;
      }
      if (op === "version") section("Review");
      say(
        res.token ? "New link ready. Earlier links no longer work." : "Saved",
      );
    });
  }
  const send = (op: string, d: R) => act(op, d, "studio");
  const submit =
    (op: string, transform: (v: R) => R = (v) => v, studioForm = false) =>
    (e: FormEvent<HTMLFormElement>) => {
      try {
        act(op, transform(vals(e)), studioForm ? "studio" : "sales");
      } catch (e) {
        say((e as Error).message);
        fail(true);
      }
    };
  const notice = msg && (
    <div className={error ? "slNotice bad" : "slNotice"} role="status">
      {msg}
    </div>
  );
  if (!x.rows) return <div className="sl">{notice || "Loading sales…"}</div>;
  const tabsList = studio
    ? ["Opportunities", "Library"]
    : [
        "Dashboard",
        "Replies",
        "Pipeline",
        ...(manager ? ["Revenue", "Targets"] : []),
        "Sources",
        "Re-match",
        ...(user.role !== "Executive" ? ["Audit"] : []),
      ];
  const filter = (r: R) => stringify(r).toLowerCase().includes(q.toLowerCase());
  const found = rows.filter(
    (r) =>
      filter(r) &&
      (studio
        ? r.stage !== "Nurture"
        : tab !== "Replies" || r.channel.endsWith(" reply")),
  );
  const kpis = (values: any[][]) => (
    <div className="slMetrics">
      {values.map(([l, n]) => (
        <div key={l}>
          <small>{l}</small>
          <strong>{n}</strong>
        </div>
      ))}
    </div>
  );
  const list = (rs: R[]) =>
    rs.length ? (
      rs.map((r) => (
        <button
          className="slItem"
          key={r.id}
          onClick={() => nav(studio ? "Opportunities" : "Pipeline", r.id)}
        >
          <span>
            <b>{r.company}</b>
            <small>
              {r.contact || r.channel} · {r.owner}
            </small>
          </span>
          <span>
            {r.data.action || r.data.outcome || r.channel}
            <small className={r.data.due < today ? "late" : ""}>
              {r.data.due}
            </small>
          </span>
          <span className="slTag">{r.stage}</span>
          <ArrowRight />
        </button>
      ))
    ) : (
      <div className="slEmpty">
        <Inbox />
        No matching records
      </div>
    );
  const dashboard = () => {
    const total = x.actual.reduce((n: number, r: R) => n + Number(r.n), 0);
    const due = rows.filter(
      (r) =>
        r.data.due <= today && !["Closed lost", "Delivered"].includes(r.stage),
    );
    const priority = (r: R) => {
      const c = x.accounts.find((v: R) => v.id === r.company_id);
      return c?.excluded ? -1 : Number(!!c?.target);
    };
    return (
      <>
        {kpis([
          ["Replies this week", x.replies],
          ["Due today or earlier", due.length],
          [
            "Open opportunities",
            rows.filter(
              (r) => !["Delivered", "Nurture", "Closed lost"].includes(r.stage),
            ).length,
          ],
          ["Signed bookings", rows.filter((r) => r.data.signed).length],
        ])}
        <div className="slGrid">
          {panel("Today", list(due.sort((a, b) => priority(b) - priority(a))))}
          {panel(
            "Service focus · this month",
            Object.entries(x.focus).map(([name, t]) => {
              const n = x.actual
                .filter((r: R) => x.lines[r.service] === name)
                .reduce((a: number, r: R) => a + Number(r.n), 0);
              const pct = total ? Math.round((n * 100) / total) : 0;
              return (
                <div className="slFocus" key={name}>
                  {name}
                  <b>
                    {pct}% / {String(t)}%
                  </b>
                  <progress value={pct} max={100} />
                </div>
              );
            }),
          )}
          {panel("Signals", table(x.pipeline, "status n"))}
          {manager &&
            panel(
              "Proposal alerts",
              table(
                (x.outcomes || [])
                  .map((r: R) => ({
                    ...r,
                    alert: [
                      !r.opens && r.age >= 3 ? "Unopened after three days" : "",
                      r.opens ? "Opened" : "",
                      r.devices > 1 ? "New device" : "",
                      r.commercials > 1 ? "Returned to commercials" : "",
                      r.questions ? "Client question" : "",
                    ]
                      .filter(Boolean)
                      .join(" · "),
                  }))
                  .filter((r: R) => r.alert),
                "ref version alert",
              ),
            )}
          {panel(
            "Mailbox sends today · " + x.daily + " limit",
            table(x.sends, "name n"),
          )}
          {panel(
            "Partner targets",
            <>
              <p>Weekly partner activity and activations over 90 days.</p>
              {table(x.partners || [], "campaign pitched meetings active")}
              <button className="secondary" onClick={() => go("Partners")}>
                View partner targets
              </button>
            </>,
          )}
          {user.role !== "Executive" &&
            panel(
              "Provider usage · this month",
              <>
                {table(
                  x.spend.filter((r: R) => r.calls),
                  "name calls cost unpriced",
                )}
                {table(x.credits, "provider credits unit")}
              </>,
            )}
        </div>
      </>
    );
  };
  function lead() {
    return (
      <div key={p.version}>
        <div className="slHeading">
          <div>
            <h2>{p.company}</h2>
            <p>
              {p.channel} · {p.owner} · {p.email}
            </p>
          </div>
          <b className="slTag">{p.stage}</b>
        </div>
        {p.company_id && user.role!=="Admin" && <AccountBrief key={p.company_id} api={api} cid={p.company_id}/>}
        <div className="slGrid">
          <div>
            {y.thread &&
              panel(
                "Conversation",
                y.thread.map((r: R, i: number) => (
                  <details open={i === y.thread.length - 1} key={i}>
                    <summary>
                      {r.subject} · {r.at.slice(0, 10)}
                    </summary>
                    <p>{r.body}</p>
                  </details>
                )),
              )}
            {y.evidence &&
              panel(
                "Evidence",
                <>
                  <p>{stringify(y.evidence)}</p>
                  {y.evidence.signal?.links?.map((l: string) => (
                    <a key={l} href={l} target="_blank" rel="noreferrer">
                      Source ↗{" "}
                    </a>
                  ))}
                </>,
              )}
            {p.stage === "Nurture" &&
              panel(
                "Review & assign",
                <form onSubmit={submit("review")}>
                  {pick(
                    "outcome",
                    "Outcome",
                    [
                      "Interested",
                      "Requests proposal",
                      "Wants information",
                      "Not now",
                      "Referral",
                      "Out of office",
                      "Wrong person",
                      "Not interested",
                      "Unsubscribe",
                    ],
                    a.outcome,
                  )}
                  {user.role !== "Executive" &&
                    pick("owner", "Assigned to", x.members, p.owner_id)}
                  {input("action", "Next action", a.action)}
                  {input("due", "Due date", a.due || today, "date")}
                  {input("note", "Contact history note", "", "area", false)}
                  {button("Save handoff")}
                </form>,
              )}
            {panel(
              "Activity",
              y.events.map((r: R) => (
                <details key={r.id}>
                  <summary>
                    {r.kind} · {r.at.slice(0, 10)}
                  </summary>
                  <p>
                    {stringify({
                      ...r.detail,
                      copy: r.detail.copy ? "Attached" : undefined,
                    })}
                  </p>
                </details>
              )),
            )}
          </div>
          <div>
            {p.stage === "Nurture" ? (
              panel(
                "Qualification gate",
                <form
                  onSubmit={submit("qualify", (v) => ({
                    ...v,
                    channel: p.channel,
                  }))}
                >
                  <p>
                    Who approves the project, what are they deciding and when do
                    they need an answer?
                  </p>
                  {input("contact", "Key contact", p.contact)}
                  {input("email", "Work email", p.email, "email")}
                  {input("role", "Decision-maker role", p.role)}
                  {input(
                    "decision",
                    "Business decision",
                    y.evidence?.signal?.headline,
                    "area",
                  )}
                  {pick("service", "Relevant service", services, p.service_id)}
                  {input("capacity", "Purchasing capacity", "Unknown")}
                  {input("evidence", "Capacity evidence", "", "text", false)}
                  {input("timing", "Timing")}
                  {input("objective", "Meeting objective")}
                  {input("value", "Opportunity value · INR", "", "number")}
                  {input("close", "Expected close", today, "date")}
                  {input("schedule", "Milestone percentages", x.schedule)}
                  {input("action", "Next action", a.action)}
                  {input("due", "Next action date", a.due || today, "date")}
                  {tick(
                    "confirmed",
                    "I confirm each line above, including unknowns.",
                  )}
                  {button("Qualify opportunity")}
                </form>,
              )
            ) : (
              <>
                {panel(
                  "Opportunity",
                  <>
                    <h2>{money(a.value)}</h2>
                    <p>
                      {a.decision} · {p.role}
                    </p>
                    <p>
                      {a.action} · {a.due}
                    </p>
                    {a.handover && <p>{stringify(a.handover)}</p>}
                    {a.advance && (
                      <p>Advance invoice due · {money(a.advance)}</p>
                    )}
                    {p.stage === "Delivered" && (
                      <button
                        className="primary"
                        onClick={() => go("Project Database")}
                      >
                        Add completed study
                      </button>
                    )}
                    {a.loss && <p>{stringify(a.loss)}</p>}
                    {manager && !sign && !a.loss && (
                      <button
                        className="secondary"
                        onClick={() => nav("Opportunities", p.id)}
                      >
                        Open Proposal Studio
                      </button>
                    )}
                  </>,
                )}
                {owner &&
                  !a.loss &&
                  p.stage !== "Delivered" &&
                  panel(
                    "Next step",
                    <form onSubmit={submit("progress")}>
                      {pick(
                        "stage",
                        "Stage",
                        [p.stage, next[p.stage]].filter(Boolean),
                      )}
                      {input("action", "Next action", a.action)}
                      {input("due", "Due", a.due, "date")}
                      {button("Update opportunity")}
                    </form>,
                  )}
                {owner &&
                  sign &&
                  panel(
                    "Invoices and receipts",
                    <>
                      {table(
                        x.ledger.filter((r: R) => r.deal_id === id),
                        "day kind ref milestone amount",
                      )}
                      <form onSubmit={submit("ledger")}>
                        {pick("kind", "Record", ["Invoice", "Payment"])}
                        {input("ref", "Reference")}
                        {input("amount", "Amount · INR", a.advance, "number")}
                        {input("milestone", "Milestone", "Advance")}
                        {input("day", "Transaction date", today, "date")}
                        {button("Record entry")}
                      </form>
                      <form onSubmit={submit("ledger")}>
                        {input(
                          "csv",
                          "Paste CSV with kind,ref,day,amount,milestone",
                          "",
                          "area",
                        )}
                        {button("Import entries")}
                      </form>
                    </>,
                  )}
                {owner &&
                  !sign &&
                  !a.loss &&
                  panel(
                    "Decision",
                    <>
                      <details>
                        <summary>Record external signed agreement</summary>
                        <form onSubmit={submit("signed")}>
                          {input("ref", "Contract reference")}
                          {input("day", "Date signed", today, "date")}
                          {input("amount", "Signed value", a.value, "number")}
                          {input("scope")}
                          {input("deliverables")}
                          {input("dates")}
                          {input("evidence", "Signed evidence location")}
                          {button("Record booking")}
                        </form>
                      </details>
                      <details>
                        <summary>Close lost</summary>
                        <form onSubmit={submit("lost")}>
                          {pick("reason", "Reason", [
                            "Price",
                            "Timing",
                            "Chose another firm",
                            "Project cancelled",
                            "No response",
                          ])}
                          {input("competitor", "Other firm", "", "text", false)}
                          {input("price", "Their price", "", "number", false)}
                          {button("Close lost")}
                        </form>
                      </details>
                    </>,
                  )}
              </>
            )}
          </div>
        </div>
      </div>
    );
  }
  function targets() {
    const a = sub === "Segments" ? x.segments : x.accounts;
    const item = a.find((r: R) => r.id === key) || a[0];
    return (
      <>
        {tabs(["Segments", "Company owners", "Service focus"], sub, (t) => {
          subtab(t);
          select("");
        })}
        {sub === "Service focus" ? (
          panel(
            "Monthly effort",
            <form
              onSubmit={submit("targets", (v) => ({
                focus: Object.fromEntries(
                  Object.keys(x.focus).map((k) => [k, v[k]]),
                ),
                lines: Object.fromEntries(
                  services.map((r: R) => [r.id, v[r.id]]),
                ),
              }))}
            >
              {Object.keys(x.focus).map((k) =>
                input(k, k + " %", x.focus[k], "number"),
              )}
              {services.map((r: R) =>
                pick(
                  r.id,
                  r.title,
                  Object.keys(x.focus),
                  x.lines[r.id],
                  "Unassigned",
                ),
              )}
              {button("Save focus")}
            </form>,
          )
        ) : (
          <div className="slGrid">
            {panel(
              sub,
              <>
                <input
                  placeholder="Search"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                />
                {a.filter(filter).map((r: R) => (
                  <button
                    key={r.id}
                    className="slItem"
                    onClick={() => select(r.id)}
                  >
                    <span>
                      {r.name}
                      <small>{r.target || r.offer || r.country}</small>
                    </span>
                    <b>
                      {r.excluded
                        ? "Excluded"
                        : sub === "Segments" && !r.service
                          ? "Link service"
                          : ""}
                    </b>
                  </button>
                ))}
              </>,
            )}
            {item &&
              panel(
                item.name,
                <form
                  key={item.id}
                  onSubmit={submit("targets", (v) =>
                    sub === "Segments"
                      ? { ...v, segment: item.id }
                      : { ...v, company: item.id },
                  )}
                >
                  {sub === "Segments" ? (
                    <>
                      {input("name", "Segment name", item.name)}
                      {input(
                        "match",
                        "Industry contains",
                        item.match,
                        "text",
                        false,
                      )}
                      {input(
                        "roles",
                        "Decision-maker titles",
                        item.roles,
                        "text",
                        false,
                      )}
                      {input(
                        "offer",
                        "Lead offering",
                        item.offer,
                        "text",
                        false,
                      )}
                      {input(
                        "geo",
                        "Countries, comma separated",
                        item.geo,
                        "text",
                        false,
                      )}
                      {pick(
                        "service",
                        "Service",
                        services,
                        item.service,
                        "Unlinked",
                      )}
                      {tick(
                        "excluded",
                        "Exclude from outreach",
                        false,
                        item.excluded,
                      )}
                    </>
                  ) : (
                    <>
                      {pick("owner", "Company owner", x.members, item.owner_id)}
                      {pick(
                        "segment",
                        "Segment",
                        x.segments,
                        item.segment,
                        "Match by industry",
                      )}
                    </>
                  )}
                  {button("Save changes")}
                </form>,
              )}
          </div>
        )}
      </>
    );
  }
  function library() {
    const l = x.library;
    return (
      <div className="slGrid">
        {panel(
          "Method library",
          <>
            <form onSubmit={submit("methods", (v) => v, true)}>
              {pick("service", "Service", services)}
              {[
                "phases",
                "sampling",
                "timeline",
                "deliverables",
                "quality",
                "credentials",
                "assumptions",
              ].map((k) => input(k))}
              {button("Approve method version")}
            </form>
            <details>
              <summary>Approved versions</summary>
              <p>{stringify(l.methods)}</p>
            </details>
          </>,
        )}
        <div>
          {owner &&
            panel(
              "Commercial rules",
              <>
                <form onSubmit={submit("rates", (v) => v, true)}>
                  {pick("service", "Service", services)}
                  {input("min", "Lower fee · INR", "", "number")}
                  {input("max", "Upper fee · INR", "", "number")}
                  {input("drivers", "Scope and pricing drivers")}
                  {button("Save fee band")}
                </form>
                <form onSubmit={submit("schedule")}>
                  {input(
                    "schedule",
                    "Default milestone percentages",
                    x.schedule,
                  )}
                  {button("Update schedule")}
                </form>
                <form onSubmit={submit("model", (v) => v, true)}>
                  {input("model", "Claude model ID", l.model)}
                  {input(
                    "input_rate",
                    "Input price per million tokens",
                    l.ratesPerMillion?.input_rate,
                    "number",
                    false,
                  )}
                  {input(
                    "output_rate",
                    "Output price per million tokens",
                    l.ratesPerMillion?.output_rate,
                    "number",
                    false,
                  )}
                  {button("Save model")}
                </form>
              </>,
            )}
          {panel(
            "Signature authorisation",
            <Signature send={send} name={l.theme.signatory} />,
          )}
        </div>
        {panel(
          "Templates & theme",
          <form
            onSubmit={submit(
              "theme",
              (v) => ({ theme: JSON.parse(v.theme) }),
              true,
            )}
          >
            {input(
              "theme",
              "Ordered sections, guidance, colours and reference format",
              JSON.stringify(l.theme, null, 2),
              "area",
            )}
            {button("Save templates")}
          </form>,
        )}
        {panel(
          "Past proposals",
          <>
            <form onSubmit={submit("history", (v) => v, true)}>
              {input(
                "csv",
                "Paste CSV with reference,client,service,date,fee,outcome,reason,scope",
                "",
                "area",
              )}
              {button("Import for review")}
            </form>
            {l.history.map((r: R) => (
              <details key={r.id}>
                <summary>
                  {r.data.reference} · {r.confirmed_by ? "Confirmed" : "Review"}
                </summary>
                <p>{stringify(r.data)}</p>
                <History r={r} send={send} />
              </details>
            ))}
          </>,
        )}
      </div>
    );
  }
  const sum = (k: string) =>
    money(
      x.ledger
        .filter((r: R) => r.kind === k)
        .reduce((n: number, r: R) => n + Number(r.amount), 0),
    );
  return (
    <div className="sl">
      {notice}
      <fieldset disabled={busy}>
        {id ? (
          <>
            <button className="slBack" onClick={() => nav(tab)}>
              <ArrowLeft />
              Back to {tab}
            </button>
            {tab === "Opportunities" ? (
              <Editor
                {...{
                  p,
                  z,
                  y,
                  mode,
                  section,
                  kind,
                  changeKind,
                  link,
                  share,
                  api,
                  send,
                  run,
                  owner,
                }}
              />
            ) : (
              lead()
            )}
          </>
        ) : (
          <>
            <div className="slHeading">
              <div>
                <small>{studio ? "PROPOSALS" : "COMMERCIAL OVERVIEW"}</small>
                <h2>{tab}</h2>
              </div>
              {!studio && (
                <button className="primary" onClick={() => nav("New lead")}>
                  <Plus />
                  New lead
                </button>
              )}
            </div>
            {tabs(tabsList, tab, (t) => nav(t))}
            {tab === "Dashboard" && dashboard()}
            {tab === "Targets" && targets()}
            {tab === "Revenue" &&
              panel(
                "Proposals · turnaround in days",
                table(
                  x.outcomes || [],
                  "ref version service channel value sent turnaround stage loss",
                ),
              )}
            {tab === "Library" && library()}
            {tab === "New lead" &&
              panel(
                "New sales handoff",
                <form onSubmit={submit("new")}>
                  {pick("company", "Company", x.companies)}
                  {pick("channel", "Channel", [
                    "Inbound",
                    "Referral",
                    "Manual",
                    "Partner",
                    "Session",
                    "Reactivation",
                    "Signal",
                  ])}
                  {input(
                    "source",
                    "Enquiry or source reference",
                    "",
                    "area",
                    false,
                  )}
                  {input("contact")}
                  {input("role", "Role", "", "text", false)}
                  {input("email", "Work email", "", "email")}
                  {button("Add lead")}
                </form>,
              )}
            {tab === "Revenue" && (
              <>
                {kpis([
                  ["Bookings", sum("Booking")],
                  ["Invoices", sum("Invoice")],
                  ["Cash received", sum("Payment")],
                  [
                    "Repeat bookings",
                    rows.filter((r) => r.data.signed).length -
                      new Set(
                        rows
                          .filter((r) => r.data.signed)
                          .map((r) => r.company_id),
                      ).size,
                  ],
                ])}
                {panel(
                  "Transactions",
                  table(
                    x.ledger.map((r: R) => ({
                      ...r,
                      company: rows.find((a) => a.id === r.deal_id)?.company,
                    })),
                    "day company kind ref milestone amount",
                  ),
                )}
              </>
            )}
            {[
              "Audit",
              "Sources",
              "Re-match",
              "Replies",
              "Pipeline",
              "Opportunities",
            ].includes(tab) && (
              <>
                <input
                  placeholder="Search records"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                />
                {tab === "Audit"
                  ? table(
                      x.audit.filter(filter),
                      "occurred_at actor entity action reason",
                    )
                  : tab === "Sources"
                    ? table(
                        x.sources.filter(filter),
                        "name status items signals opened replies",
                      )
                    : tab === "Re-match"
                      ? panel(
                          "Recent service triggers and project candidates",
                          table(
                            x.matches.filter(filter),
                            "event_date headline services projects",
                          ),
                        )
                      : list(found)}
              </>
            )}
          </>
        )}
      </fieldset>
    </div>
  );
}
function Signature({ send, name }: R) {
  const [img, set] = useState("");
  return (
    <form
      onSubmit={(e) => {
        const v = vals(e);
        send("signature", {
          image: img,
          verified: !!v.verified,
          standing: !!v.standing,
        });
      }}
    >
      <p>Only {name} can register this image. Saving with no file clears it.</p>
      {upload(set, "image/png,image/jpeg")}
      {img &&
        tick("verified", "I have verified that this image is my signature.")}
      {tick(
        "standing",
        "Authorise the commercial owner to apply my signature",
        false,
      )}
      {button("Save authorisation")}
    </form>
  );
}
function History({ send, r }: R) {
  const [file, set] = useState("");
  return (
    <form onSubmit={(e) => send("confirm", { ...vals(e), row: r.id, file })}>
      {input("fee", "Confirmed fee", r.data.fee, "number")}
      {input("outcome", "Confirmed outcome", r.data.outcome)}
      {upload(set)}
      {button("Confirm record")}
    </form>
  );
}
function Editor({
  p,
  z,
  y,
  mode,
  section,
  kind,
  changeKind,
  link,
  share,
  api,
  send,
  run,
  owner,
}: R) {
  const [brief, set] = useState<R>({
      ...{
        client: p.company,
        contact: p.contact,
        decision: p.data.decision,
        request: p.data.source || y.thread?.at(-1)?.body,
      },
      ...z.brief,
    }),
    [notes, write] = useState(""),
    [name, focus] = useState(""),
    [calls, track] = useState<R>({}),
    [content, edit] = useState<R>({}),
    [hint, guide] = useState(""),
    [copy, attach] = useState("");
  const docs = z.docs.filter((r: R) => r.kind === kind),
    r = docs[0],
    c = r?.content || {},
    costs = z.costs.find((a: R) => a.doc_id === r?.id)?.data || {},
    full = kind === "Proposal",
    indianProposal =
      full && ["india", "in"].includes(p.country?.trim().toLowerCase()),
    headings = z.theme[kind],
    selected = headings.includes(name) ? name : headings[0],
    base = { id: p.id, kind, version: r?.version || 0 };
  const update = (op: string, v: R = {}) => send(op, { ...base, ...v });
  function ai(op: string, extra: R) {
    run(async () => {
      const res = await api("studio", { ...base, op, ...extra });
      if (res.error) throw Error(res.error);
      if (op === "extract") {
        const b = { ...brief };
        for (const k of z.fields)
          if (typeof res.output[k] === "string") b[k] = res.output[k];
        set(b);
      } else if (op === "file") write(notes + "\n" + res.text);
      else {
        if (!res.output.text) throw Error("No usable section returned");
        edit({ ...content, [selected]: res.output.text });
        track({ ...calls, [selected]: res.call });
      }
    });
  }
  const closed = p.data.signed || p.data.loss;
  const events = y.events.filter((e: R) => e.detail.doc === r?.id && r);
  const opens = events.filter((e: R) => e.kind === "Open");
  const read = events.filter(
    (e: R) => e.detail.section === "Commercials and Payment Terms",
  );
  return (
    <>
      <div className="slHeading">
        <div>
          <small>
            {p.company} · {z.service.title}
          </small>
          <h2>{p.data.decision}</h2>
        </div>
        <b>{p.stage}</b>
      </div>
      {tabs(["Brief", "Document", "Review", "Sharing"], mode, section)}
      {mode !== "Brief" &&
        tabs(["Proposal", "Plan"], kind, (k) => {
          changeKind(k);
          edit({});
          track({});
          share("");
        })}
      <div className="slEditor">
        <div>
          {mode === "Brief" &&
            panel(
              "Requirement brief",
              <>
                <label>
                  Meeting notes, transcript or request
                  <textarea
                    value={notes}
                    onChange={(e) => write(e.target.value)}
                  />
                </label>
                {owner && (
                  <>
                    {upload((file) => ai("file", { file }))}
                    <button
                      className="secondary"
                      onClick={() => ai("extract", { notes })}
                    >
                      Extract with Claude
                    </button>
                  </>
                )}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    update("brief", {
                      brief,
                      dealVersion: p.version,
                      confirm: true,
                    });
                  }}
                >
                  {z.fields.map((k: string) => (
                    <label key={k}>
                      {(
                        {
                          request: "Client’s own words and source",
                          approval: "Decision process and approver",
                          questions: "Open questions",
                          audience: "Who or what to study",
                        } as R
                      )[k] || label(k)}
                      <textarea
                        rows={2}
                        required={[
                          "client",
                          "contact",
                          "decision",
                          "request",
                          "objectives",
                        ].includes(k)}
                        value={brief[k] || ""}
                        onChange={(e) => set({ ...brief, [k]: e.target.value })}
                      />
                    </label>
                  ))}
                  {owner && !closed && (
                    <>
                      {tick(
                        "confirm",
                        "I have checked every source and recorded unresolved questions.",
                      )}
                      {button("Confirm brief")}
                    </>
                  )}
                </form>
              </>,
            )}
          {mode === "Document" &&
            (!p.data.confirmed ? (
              <p>Confirm the brief before drafting.</p>
            ) : (
              panel(
                "Document builder",
                <form
                  key={kind + r?.version}
                  onSubmit={(e) => {
                    const v = vals(e);
                    update("version", {
                      ...v,
                      sections: Object.fromEntries(
                        headings.map((k: string) => [
                          k,
                          content[k] ?? c.sections?.[k] ?? "",
                        ]),
                      ),
                      calls,
                      cost: {
                        effort: v.effort,
                        fieldwork: v.fieldwork,
                        other: v.other,
                        margin: v.margin,
                      },
                      options: full
                        ? [1, 2, 3].map((n) => ({
                            scope: v["option" + n],
                            fee: v["fee" + n],
                          }))
                        : [],
                    });
                  }}
                >
                  {input("title", "Title", c.title || p.data.decision)}
                  {full && input("letter", "Cover letter", c.letter, "area")}
                  <label>
                    Section
                    <select
                      value={selected}
                      onChange={(e) => focus(e.target.value)}
                    >
                      {headings.map((h: string, i: number) => (
                        <option key={h} value={h}>
                          {i + 1}. {h}
                          {(content[h] ?? c.sections?.[h]) ? " ✓" : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p>{z.theme.guidance[selected]}</p>
                  <textarea
                    aria-label="Section content"
                    rows={10}
                    value={content[selected] ?? c.sections?.[selected] ?? ""}
                    onChange={(e) =>
                      edit({ ...content, [selected]: e.target.value })
                    }
                  />
                  <input
                    placeholder="Optional instruction for this section"
                    value={hint}
                    onChange={(e) => guide(e.target.value)}
                  />
                  {owner && (
                    <button
                      className="secondary"
                      type="button"
                      onClick={() =>
                        ai("generate", { section: selected, instruction: hint })
                      }
                    >
                      Draft this section with Claude
                    </button>
                  )}
                  {full && (
                    <>
                      {input(
                        "figures",
                        "At a glance · one label | figure per line",
                        c.figures,
                        "area",
                      )}
                      {input(
                        "timeline",
                        "Gantt · one phase | first week | last week per line",
                        c.timeline,
                        "area",
                      )}
                      {input("scope", "Included scope lines", c.scope, "area")}
                    </>
                  )}
                  {input("fee", "Total fee · INR", c.fee, "number", full)}
                  <label>
                    GST rate %
                    <input
                      name="gst"
                      type="number"
                      min="0"
                      max="100"
                      step="0.01"
                      required={indianProposal}
                      readOnly={!owner}
                      defaultValue={c.gst ?? (indianProposal ? "18" : "")}
                    />
                  </label>
                  {full && (
                    <details>
                      <summary>Optional scope alternatives</summary>
                      {[1, 2, 3].map((n) => (
                        <div key={n}>
                          {input(
                            "option" + n,
                            "Scope " + n,
                            c.options?.[n - 1]?.scope,
                            "text",
                            false,
                          )}
                          {input(
                            "fee" + n,
                            "Fee",
                            c.options?.[n - 1]?.fee,
                            "number",
                            false,
                          )}
                        </div>
                      ))}
                    </details>
                  )}
                  <details>
                    <summary>Internal costing · Managers only</summary>
                    {["effort", "fieldwork", "other", "margin"].map((k) =>
                      input(k, label(k), costs[k], "text", false),
                    )}
                  </details>
                  {input(
                    "annex",
                    "Approved annexure text",
                    c.annex,
                    "area",
                    false,
                  )}
                  {input("summary", "What changed?")}
                  {owner && !closed && button("Save version")}
                </form>,
              )
            ))}
          {mode === "Review" &&
            panel(
              "Version history",
              <>
                {!r && <p>Save a document version to review it.</p>}
                {docs.map((doc: R, i: number) => (
                  <details key={doc.id} open={i === 0}>
                    <summary>
                      {doc.ref} · v{doc.version} ·{" "}
                      {doc.revoked
                        ? "Superseded"
                        : doc.approved_at
                          ? "Approved"
                          : "Draft"}
                    </summary>
                    <p>{doc.content.summary}</p>
                    <h3>{doc.content.title}</h3>
                    <p>{doc.content.letter}</p>
                    {Object.entries(doc.content.sections).map(([k, v]) => (
                      <div key={k}>
                        <h4>{k}</h4>
                        <p>{String(v) || "Incomplete"}</p>
                        {docs[i + 1] &&
                          docs[i + 1].content.sections[k] !== v && (
                            <details>
                              <summary>Compare previous text</summary>
                              <p>{docs[i + 1].content.sections[k]}</p>
                            </details>
                          )}
                        <small>
                          Evidence · {stringify(doc.content.sources?.[k])}
                        </small>
                      </div>
                    ))}
                    <p>
                      {stringify({
                        figures: doc.content.figures,
                        timeline: doc.content.timeline,
                        fee: doc.content.fee,
                        gst: doc.content.gst,
                        schedule: doc.content.schedule,
                        options: doc.content.options,
                        questions: doc.content.questions,
                        annex: doc.content.annex,
                      })}
                    </p>
                  </details>
                ))}
                {r && owner && !closed && !r.approved_at && !r.revoked && (
                  <form
                    onSubmit={(e) => {
                      const v = vals(e);
                      update("approve", {
                        confirmed: true,
                        signature: !!v.signature,
                      });
                    }}
                  >
                    {tick(
                      "confirmed",
                      "I approve the evidence, scope, wording and final fee for this version.",
                    )}
                    {full &&
                      (r.signature_allowed ? (
                        tick(
                          "signature",
                          "Apply authorised signature to this version",
                          false,
                        )
                      ) : (
                        <p>
                          This version will be unsigned. The signatory must
                          verify and authorise an image before it can be
                          applied.
                        </p>
                      ))}
                    {button("Approve version")}
                  </form>
                )}
                {!closed && (
                  <form onSubmit={(e) => update("comment", vals(e))}>
                    {input("note", "Review comment")}
                    {button("Add comment")}
                  </form>
                )}
                {y.events
                  .filter((e: R) => e.kind === "Comment")
                  .map((e: R) => (
                    <p key={e.id}>{e.detail.note}</p>
                  ))}
              </>,
            )}
          {mode === "Sharing" &&
            panel(
              "Client access",
              !r?.approved_at || r.revoked ? (
                <p>Approve the current version before sharing.</p>
              ) : (
                <>
                  <p>
                    {r.ref} · v{r.version}
                  </p>
                  {!z.demo && (
                    <div className="slTabs">
                      {["pdf", "word"].map((f) => (
                        <a key={f} href={"/api/export/" + r.id + "/" + f}>
                          Download {f.toUpperCase()}
                        </a>
                      ))}
                    </div>
                  )}
                  {owner && !closed && (
                    <>
                      <form onSubmit={(e) => update("share", vals(e))}>
                        {input(
                          "days",
                          "Expires in days",
                          c.theme.validity,
                          "number",
                        )}
                        {input(
                          "passcode",
                          "Optional passcode, 8+ characters",
                          "",
                          "password",
                          false,
                        )}
                        {button(
                          r.shared_at ? "Replace link" : "Create secure link",
                        )}
                      </form>
                      {link && (
                        <>
                          {z.demo ? (
                            <p>Simulation only · no external link</p>
                          ) : (
                            <label>
                              Copy this private link now
                              <input
                                readOnly
                                onFocus={(e) => e.target.select()}
                                value={location.origin + "/share#" + link}
                              />
                            </label>
                          )}
                        </>
                      )}
                      {r.shared_at && (
                        <>
                          <button
                            className="secondary"
                            onClick={() => update("revoke")}
                          >
                            Revoke link
                          </button>
                          {!link && (
                            <label>
                              Paste the existing private link to approve a
                              follow-up
                              <input
                                type="url"
                                onChange={(e) => {
                                  if (e.target.value.includes("#"))
                                    share(e.target.value.split("#").pop());
                                }}
                              />
                            </label>
                          )}
                          {link &&
                            [
                              {
                                day: 0,
                                text:
                                  "Please review " +
                                  r.ref +
                                  " v" +
                                  r.version +
                                  ".",
                                due: true,
                              },
                              ...r.followups,
                            ].map((s: R) => (
                              <details key={s.day}>
                                <summary>
                                  {s.day ? "Day " + s.day : "Send proposal"} ·{" "}
                                  {s.due ? "Available" : "Upcoming"}
                                </summary>
                                <form
                                  onSubmit={(e) =>
                                    update("send", {
                                      ...vals(e),
                                      token: link,
                                      step: s.day,
                                      confirm: true,
                                    })
                                  }
                                >
                                  {input("body", "Email", s.text, "area")}
                                  {input(
                                    "zone",
                                    "Recipient timezone",
                                    "Asia/Kolkata",
                                  )}
                                  {tick(
                                    "approved",
                                    "I approve this message to " + p.email,
                                  )}
                                  {s.due && button("Queue approved email")}
                                </form>
                              </details>
                            ))}
                          {full && (
                            <details>
                              <summary>Record client acceptance</summary>
                              <form
                                onSubmit={(e) =>
                                  update("accept", {
                                    ...vals(e),
                                    copy,
                                    accepted: true,
                                  })
                                }
                              >
                                {input("name", "Client name", p.contact)}
                                {input("company", "Company", p.company)}
                                {input("designation", "Designation", p.role)}
                                {input(
                                  "date",
                                  "Acceptance date",
                                  today,
                                  "date",
                                )}
                                {input(
                                  "po",
                                  "Purchase order",
                                  "",
                                  "text",
                                  false,
                                )}
                                <label>
                                  Signed PDF or email evidence
                                  {upload(attach, ".pdf,.eml")}
                                </label>
                                {tick("accepted", "Acceptance verified")}
                                {button("Create booking")}
                              </form>
                            </details>
                          )}
                        </>
                      )}
                    </>
                  )}
                  {r.shared_at && (
                    <>
                      <p>
                        {opens.length
                          ? opens.length +
                            " opens · " +
                            new Set(opens.map((e: R) => e.detail.viewer)).size +
                            " devices"
                          : r.age >= 3
                            ? "Alert · unopened after three days"
                            : "Not opened"}
                        {read.length > 1 ? " · Returned to commercials" : ""}
                      </p>
                      {table(events, "at kind detail")}
                      {table(z.dispatch, "step state reason sent_at")}
                    </>
                  )}
                </>
              ),
            )}
        </div>
        <div className="slEvidence">
          {panel(
            "Evidence",
            <>
              <p>
                {p.contact} · {p.email}
              </p>
              <p>{stringify(z.brief)}</p>
              <h4>Service</h4>
              <p>{z.service.title}</p>
              <h4>Approved method</h4>
              <p>
                {z.method
                  ? stringify(z.method)
                  : "Approve a method in Library first."}
              </p>
              <h4>Permitted projects</h4>
              {z.projects.map((v: R) => (
                <p key={v.id}>
                  {v.title} · {v.label}
                </p>
              ))}
              {y.thread?.map((v: R, i: number) => (
                <details key={i}>
                  <summary>{v.subject}</summary>
                  <p>{v.body}</p>
                </details>
              ))}
            </>,
          )}
          {z.pricing &&
            panel(
              "Fee guidance · internal",
              <>
                <h3>
                  {z.pricing.suggested
                    ? money(z.pricing.suggested) + " suggested"
                    : "No suggestion"}
                </h3>
                <p>{stringify(z.pricing.rate)}</p>
                {table(z.pricing.past, "reference fee")}
              </>,
            )}
        </div>
      </div>
    </>
  );
}
