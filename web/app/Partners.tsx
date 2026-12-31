"use client";
import { useState, useEffect, FormEvent } from "react";
import {
  ArrowLeft,
  Plus,
  MapPin,
  CalendarClock,
  Handshake,
  ArrowRight,
  Search,
  Settings2,
} from "lucide-react";
import { SignalContacts } from "./Contacts";
type R = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
const stages = ["Identify", "Qualify", "Pitch", "Activate", "Keep in touch"];
const split = (s: string) =>
  s
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
const date = (d: string) => d?.slice(0, 10) || "—";
const models = ["Referrals", "White-label execution", "Joint consulting"];
function values(e: FormEvent<HTMLFormElement>) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as R;
}
function field(
  name: string,
  label: string,
  v: any = "",
  req = true,
  type = "text",
) {
  return (
    <label key={name}>
      {label}
      <input
        name={name}
        defaultValue={v ?? ""}
        required={req}
        type={type}
        min={type === "number" ? 0 : undefined}
        step={name === "value" ? "0.01" : undefined}
      />
    </label>
  );
}
function select(
  name: string,
  label: string,
  items: any[],
  v?: string,
  blank?: string,
) {
  return (
    <label key={name}>
      {label}
      <select name={name} defaultValue={v || ""}>
        {blank && <option value="">{blank}</option>}
        {items.map((r) => (
          <option key={r.id || r} value={r.id || r}>
            {r.name || r.title || r}
          </option>
        ))}
      </select>
    </label>
  );
}
export default function Partners({
  api,
  user,
  draft,
}: {
  api: API;
  user: R;
  draft: (id: string) => void;
}) {
  const [x, set] = useState<R>(),
    [camp, scope] = useState("India"),
    [tab, view] = useState("Board"),
    [id, open] = useState(""),
    [msg, say] = useState(""),
    [err, fail] = useState(""),
    [busy, lock] = useState(false),
    [q, search] = useState(""),
    [lane, filter] = useState(""),
    [method, mode] = useState("Manual"),
    [batch, review] = useState<R[]>(),
    [note, write] = useState(""),
    [section, config] = useState("categories"),
    [key, choose] = useState(""),
    [mine, only] = useState(false);
  const manager = user.role === "Manager";
  async function run(op = "", body?: R) {
    lock(true);
    fail("");
    say("");
    try {
      if (op) {
        const res = await api("partners/" + op, body || {});
        say(res.message || "Saved");
        if (res.note) write(res.note);
        if (res.rows) {
          review(res.rows);
          return;
        }
        if (op === "import/add") {
          review(undefined);
          view("Board");
          search("");
          filter("");
        }
        if (res.review) {
          set(await api("partners"));
          return;
        }
      }
      set(await api("partners"));
    } catch (e) {
      fail(e instanceof Error ? e.message : "Please retry.");
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    run();
  }, []);
  function go(t: string, p?: R) {
    open(p?.id || "");
    view(t);
    fail("");
    say("");
    review(undefined);
    write(p?.details?.description || "");
    window.scrollTo(0, 0);
  }
  if (!x) return <div className="panel">{err || "Loading partners…"}</div>;
  const plan = x.plan,
    cat = (v: R) => plan.categories.find((a: R) => a.id === v.category),
    lan = (v: R) => plan.lanes.find((a: R) => a.id === cat(v).lane),
    campaign = plan.campaigns.find((a: R) => a.id === camp),
    today = x.today,
    now = Date.parse(today),
    start = now - ((new Date(now).getUTCDay() + 6) % 7) * 86400000,
    end = start + 7 * 86400000;
  const team: R[] = x.rows.filter(
    (r: R) => r.campaign === camp && (!mine || r.owner_id === user.id),
  );
  const priority = (p: R) =>
    camp === "International" &&
    cat(p).lane === "3" &&
    p.details.recurring &&
    p.details.viable;
  const rows = team
    .filter(
      (r) =>
        (!lane || cat(r).lane === lane) &&
        [r.name, r.owner, r.city, r.domain, cat(r).name]
          .join(" ")
          .toLowerCase()
          .includes(q.toLowerCase()),
    )
    .sort((a, b) => Number(priority(b)) - Number(priority(a)));
  const events = (r: R): R[] => r.events || [],
    week = (s: string) => Date.parse(s) >= start && Date.parse(s) < end;
  const metrics = [
    [
      "Identified",
      team.filter((r) => week(r.created_at)).length,
      campaign.identify,
    ],
    [
      "Approached",
      team.filter((r) =>
        events(r).some((e) => e.kind === "Pitch" && week(e.occurred_at)),
      ).length,
      campaign.approach,
    ],
    [
      "Meetings",
      team
        .flatMap(events)
        .filter((e) => e.kind === "Meeting" && week(e.occurred_at)).length,
      campaign.meet ? campaign.meet + "–" + campaign.upper : 0,
    ],
    [
      "Active · 90 days",
      team.filter(
        (r) =>
          r.active_since && Date.parse(r.active_since) > now - 90 * 86400000,
      ).length,
      campaign.active,
    ],
  ];
  const p = rows.find((r) => r.id === id) || x.rows.find((r: R) => r.id === id),
    d = p?.details || {},
    path = id + "/",
    gaps = plan.categories.filter(
      (c: R) => !x.services.some((s: R) => s.id === c.service),
    );
  const feedback = (
    <>
      {err && (
        <p role="alert" className="drWarn">
          {err}
        </p>
      )}
      {msg && (
        <p className="drNote" role="status">
          {msg}
        </p>
      )}
    </>
  );
  function card(r: R) {
    return (
      <button className="paCard" key={r.id} onClick={() => go(tab, r)}>
        <small>{cat(r).name}</small>
        <b>{r.name}</b>
        <small>
          <MapPin />
          {r.city} · {r.owner}
        </small>
        {priority(r) && <span className="drBadge Approved">Priority</span>}
        <p>{r.next_action}</p>
        <small className={r.due < today ? "late" : ""}>
          <CalendarClock />
          {r.due}
        </small>
      </button>
    );
  }
  function save(e: FormEvent<HTMLFormElement>) {
    const raw = new FormData(e.currentTarget),
      v = values(e);
    run(path + "save", {
      ...v,
      version: p.version,
      owner: v.owner || p.owner_id,
      checks: raw.getAll("checks"),
      relation: v.relation || null,
      model: v.model || null,
      notes: v.notes || null,
      linkedin: v.linkedin || null,
      description: note || null,
      cadence: v.cadence || null,
      introduces: !!v.introduces,
      recurring: !!v.recurring,
      viable: !!v.viable,
    });
  }
  const group = plan[section],
    item = group.find((r: R) => r.id === key) || group[0];
  function settings(e: FormEvent<HTMLFormElement>) {
    const v = values(e);
    for (const k in v) {
      if (typeof item[k] === "number") v[k] = Number(v[k]);
      else if (!v[k]) v[k] = null;
    }
    const list = group.map((r: R) => (r === item ? { ...item, ...v } : r));
    run("plan", { ...plan, [section]: list, version: x!.version });
  }
  function intake(e: FormEvent<HTMLFormElement>) {
    const v = values(e);
    v.campaign = camp;
    if (method === "Manual") {
      v.owner = v.owner || null;
      run("import/add", { rows: [v] });
    } else run("import/preview", v);
  }
  function rank(r: R) {
    return events(r)
      .filter(
        (e) =>
          ["Opportunity", "Introduction", "Recurring work"].includes(e.kind) &&
          e.status !== "Lost",
      )
      .reduce((n, e) => n + Number(e.value), 0);
  }
  const due = rows.filter((r) => r.touch_due && Date.parse(r.touch_due) < end);
  const tabs = [
    "Board",
    "Due this week",
    "Performance",
    "Sales prospects",
    "Playbooks",
  ];
  return (
    <div className="dr pa">
      <fieldset disabled={busy}>
        {p ? (
          <>
            <div className="drRow">
              <button className="drLink" onClick={() => go(tab)}>
                <ArrowLeft />
                Back to partners
              </button>
              <span className="drBadge">{p.stage}</span>
            </div>
            <h2>{p.name}</h2>
            <p>
              <a href={"https://" + p.domain} target="_blank" rel="noreferrer">
                {p.domain} ↗
              </a>{" "}
              · {cat(p).name} · {p.city} · {p.owner}
            </p>
            {feedback}
            {p.client && (
              <p className="drWarn">
                Existing client · Partnership outreach blocked
              </p>
            )}
            <div className="drGrid">
              <div>
                <section className="panel">
                  <h3>Relationship review</h3>
                  <p>
                    {lan(p).positioning} {lan(p).ask}
                  </p>
                  <form onSubmit={save} key={p.version}>
                    <div className="drPair">
                      {manager
                        ? select("owner", "Owner", x.members, p.owner_id)
                        : null}
                      {select(
                        "agreement",
                        "Agreement",
                        [
                          "None",
                          "Confidentiality agreed",
                          "Commercial terms agreed",
                        ],
                        d.agreement,
                      )}
                    </div>
                    {field(
                      "linkedin",
                      "LinkedIn profile",
                      d.linkedin,
                      false,
                      "url",
                    )}
                    <button
                      type="button"
                      className="drLink"
                      onClick={() => run(path + "note")}
                    >
                      Draft note from website <ArrowRight />
                    </button>
                    <label>
                      Firm description and qualification note
                      <textarea
                        rows={4}
                        value={note}
                        onChange={(e) => write(e.target.value)}
                        placeholder="Review the firm’s own website and confirm the fit."
                      />
                    </label>
                    {split(cat(p).check).map((s) => (
                      <label key={s} className="drTick">
                        <input
                          type="checkbox"
                          name="checks"
                          value={s}
                          defaultChecked={d.checks?.includes(s)}
                        />
                        {s}
                      </label>
                    ))}
                    {[
                      ["introduces", "Can introduce other clients"],
                      ["recurring", "Recurring assignments"],
                      ["viable", "Commercially viable work"],
                    ].map(([k, t]) => (
                      <label key={k} className="drTick">
                        <input type="checkbox" name={k} defaultChecked={d[k]} />
                        {t}
                      </label>
                    ))}
                    <div className="drPair">
                      {select(
                        "relation",
                        "Relationship",
                        ["Partner", "Direct client prospect", "Both"],
                        d.relation,
                        "Still qualifying",
                      )}
                      {select(
                        "model",
                        "Partnership model",
                        split(cat(p).models),
                        d.model,
                        "Select model",
                      )}
                    </div>
                    {field(
                      "action",
                      "Next action or project introduction",
                      p.next_action,
                    )}
                    <div className="drPair">
                      {field("due", "Action due", p.due, true, "date")}
                      {field(
                        "cadence",
                        "Custom cadence in days",
                        d.cadence,
                        false,
                        "number",
                      )}
                    </div>
                    <label>
                      Internal notes
                      <textarea name="notes" defaultValue={d.notes || ""} />
                    </label>
                    <small>
                      Keep client details out of notes and tasks. Only the
                      approved project reference may appear in outreach.
                    </small>
                    <button className="primary">Save review</button>
                  </form>
                </section>
                {p.review && (
                  <SignalContacts key={p.review} sid={p.review} api={api} />
                )}
              </div>
              <div>
                <section className="panel">
                  <h3>
                    <Handshake />
                    Partner outreach
                  </h3>
                  <p>{cat(p).offer}</p>
                  <b>
                    {x.services.find((s: R) => s.id === cat(p).service)
                      ?.title || "Manager service link needed"}
                  </b>
                  <p>Target roles · {cat(p).roles}</p>
                  <p>
                    {d.agreement && d.agreement !== "None"
                      ? "Project permissions apply"
                      : "Client references anonymised"}
                  </p>
                  {p.stage === "Sales prospects" ? (
                    <p className="drNote">
                      Handed to sales. Partnership pitches are blocked.
                    </p>
                  ) : (
                    <>
                      {p.stage === "Pitch" && (
                        <button
                          className="secondary"
                          onClick={() => run(path + "pitch")}
                        >
                          Prepare pitch
                        </button>
                      )}
                      {p.review && (
                        <button
                          className="primary"
                          onClick={() => draft(p.review)}
                        >
                          Open draft
                        </button>
                      )}
                      <p>
                        Last contact · {p.last_contact || "None"}
                        <br />
                        Next touch · {p.touch_due || "After first pitch"}
                      </p>
                      {p.reason && (
                        <p className="drNote">
                          {p.reason.kind} · {p.reason.title}
                        </p>
                      )}
                      {p.touch_due && p.touch_due <= today && (
                        <button
                          className="secondary"
                          onClick={() => run(path + "touch")}
                        >
                          Review due touch
                        </button>
                      )}
                    </>
                  )}
                  <small>Source · {p.source}</small>
                  {p.contacts?.map((c: R, i: number) => (
                    <div key={i} className="drLog">
                      <b>{c.name}</b>
                      <small>
                        {c.title} · {c.status}
                        <br />
                        {c.email} {c.phone}
                      </small>
                    </div>
                  ))}
                </section>
                <section className="panel">
                  <h3>Activity & outcomes</h3>
                  <form
                    onSubmit={(e) => {
                      const v = values(e);
                      e.currentTarget.reset();
                      run(path + "event", v);
                    }}
                  >
                    {select("kind", "Activity", [
                      "Meeting",
                      "Next step",
                      "Introduction",
                      "Opportunity",
                      "Recurring work",
                      "Reply",
                    ])}
                    {field("note", "Project, introduction or meeting note")}
                    {select("status", "Status", [
                      "Open",
                      "Won",
                      "Lost",
                      "Completed",
                    ])}
                    {field(
                      "value",
                      "Value in reporting currency",
                      "0",
                      true,
                      "number",
                    )}
                    <button className="secondary">Log activity</button>
                  </form>
                  {events(p).map((a) => (
                    <div className="drLog" key={a.id}>
                      <b>
                        {a.kind} · {date(a.occurred_at)}
                      </b>
                      <p>{a.note}</p>
                      {[
                        "Introduction",
                        "Opportunity",
                        "Recurring work",
                      ].includes(a.kind) ? (
                        <form
                          onSubmit={(e) =>
                            run(path + "event", {
                              ...values(e),
                              kind: a.kind,
                              note: a.note,
                              id: a.id,
                            })
                          }
                        >
                          {select(
                            "status",
                            "Status",
                            ["Open", "Won", "Lost", "Completed"],
                            a.status,
                          )}
                          {field("value", "Value", a.value, true, "number")}
                          <button className="drLink">Update outcome</button>
                        </form>
                      ) : (
                        <small>{a.status}</small>
                      )}
                    </div>
                  ))}
                </section>
              </div>
            </div>
            {feedback}
          </>
        ) : (
          <>
            <div className="drRow">
              <div className="paBar">
                <select
                  aria-label="Campaign"
                  value={camp}
                  onChange={(e) => {
                    scope(e.target.value);
                    review(undefined);
                  }}
                >
                  {plan.campaigns.map((c: R) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <label className="drTick">
                  <input
                    type="checkbox"
                    checked={mine}
                    onChange={(e) => only(e.target.checked)}
                  />
                  My partners
                </label>
              </div>
              <button className="primary" onClick={() => go("Add")}>
                <Plus />
                Add partner
              </button>
            </div>
            <p>{split(campaign.places).join(" → ")}</p>
            <div className="paMetrics">
              {metrics.map(([label, n, target]) => (
                <div key={label}>
                  <small>{label}</small>
                  <b>{n}</b> {target ? " / " + target : " · target unset"}
                </div>
              ))}
            </div>
            <div className="paBar paTabs">
              {tabs.map((t) => (
                <button key={t} aria-pressed={tab === t} onClick={() => go(t)}>
                  {t}
                  {t === "Due this week" ? " · " + due.length : ""}
                </button>
              ))}
            </div>
            {feedback}
            {!["Add", "Playbooks"].includes(tab) && (
              <div className="drRow">
                <div className="drSearch">
                  <Search />
                  <input
                    placeholder="Search firms or cities"
                    value={q}
                    onChange={(e) => search(e.target.value)}
                  />
                </div>
                <select
                  className="paFilter"
                  aria-label="Lane"
                  value={lane}
                  onChange={(e) => filter(e.target.value)}
                >
                  <option value="">All lanes</option>
                  {plan.lanes.map((l: R) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {tab === "Board" && (
              <div className="paBoard">
                {stages.map((t) => {
                  const list = rows.filter((r) => r.stage === t);
                  return (
                    <div key={t}>
                      <h4>
                        {t} · {list.length}
                      </h4>
                      {list.map(card)}
                      {!list.length && <small>No firms</small>}
                    </div>
                  );
                })}
              </div>
            )}
            {tab === "Sales prospects" && (
              <section className="panel">
                <h3>Sales handoffs</h3>
                <p>Direct prospects stay out of partnership outreach.</p>
                {rows
                  .filter(
                    (r) => r.stage === tab || r.details.relation === "Both",
                  )
                  .map(card)}
              </section>
            )}
            {tab === "Due this week" && (
              <div className="drGrid">
                <section className="panel">
                  <h3>Upcoming and overdue touches</h3>
                  {due.map((r) => (
                    <div key={r.id}>
                      <p>
                        {r.touch_due} ·{" "}
                        {r.reason?.title || "No current evidence"}
                      </p>
                      {card(r)}
                    </div>
                  ))}
                </section>
                <section className="panel">
                  <h3>Overdue next actions</h3>
                  {rows.filter((r) => r.due < today).map(card)}
                </section>
              </div>
            )}
            {tab === "Performance" && (
              <div className="drGrid">
                <section className="panel">
                  <h3>Partner contributions</h3>
                  <p>
                    Combined value of introductions, live opportunities and
                    recurring work excluding losses.
                  </p>
                  {[...rows]
                    .sort((a, b) => rank(b) - rank(a))
                    .map((r) => (
                      <button
                        key={r.id}
                        className="mqChoice"
                        onClick={() => go(tab, r)}
                      >
                        <span>
                          {r.name}
                          <small>
                            {
                              events(r).filter((a) => a.kind === "Introduction")
                                .length
                            }{" "}
                            introductions ·{" "}
                            {
                              events(r).filter((a) => a.kind === "Opportunity")
                                .length
                            }{" "}
                            opportunities
                          </small>
                        </span>
                        <b>{rank(r).toLocaleString()}</b>
                      </button>
                    ))}
                </section>
                <section className="panel">
                  {["Lane", "Category", "City"].map((k) => {
                    const items = rows.map((r) =>
                      k === "Lane"
                        ? lan(r).name
                        : k === "Category"
                          ? cat(r).name
                          : r.city,
                    );
                    return (
                      <div key={k}>
                        <h3>{k}</h3>
                        {[...new Set(items)].map((n) => (
                          <p key={n}>
                            {n} · {items.filter((i) => i === n).length}
                          </p>
                        ))}
                      </div>
                    );
                  })}
                </section>
              </div>
            )}
            {tab === "Add" && (
              <section className="panel">
                <h3>Identify partners</h3>
                <div className="paBar paTabs">
                  {["Manual", "CSV", "Discovery"].map((m) => (
                    <button
                      key={m}
                      aria-pressed={method === m}
                      onClick={() => {
                        mode(m);
                        review(undefined);
                      }}
                    >
                      {m}
                    </button>
                  ))}
                </div>
                <form onSubmit={intake} key={method + camp}>
                  {method === "Manual" && (
                    <>
                      {field("name", "Organisation")}
                      {field("domain", "Website or domain")}
                      {field(
                        "country",
                        "Country",
                        camp === "India" ? "India" : "",
                      )}
                      {field("source", "Source")}
                      {user.role !== "Executive" &&
                        select("owner", "Owner", x.members, user.id)}
                    </>
                  )}
                  {method === "CSV" && (
                    <>
                      <input
                        type="file"
                        accept=".csv"
                        onChange={async (e) => {
                          const el = e.currentTarget.form!.elements.namedItem(
                            "text",
                          ) as HTMLTextAreaElement;
                          el.value = await e.target.files![0].text();
                        }}
                      />
                      <label>
                        CSV including headers
                        <textarea
                          required
                          name="text"
                          rows={5}
                          placeholder={
                            "name,domain,city,country,category,source"
                          }
                        />
                      </label>
                    </>
                  )}
                  {method === "Discovery" && (
                    <>
                      <p>
                        Use saved pages from Knowledge Centre sources marked for
                        partner discovery. Review suggested firms before adding.
                      </p>
                      {select("source", "Discovery source", x.sources)}
                    </>
                  )}
                  <div className="drPair">
                    {select(
                      "category",
                      method === "Manual" ? "Category" : "Default category",
                      plan.categories,
                    )}
                    {field(
                      "city",
                      method === "Manual" ? "City" : "Default location",
                      split(campaign.places)[0],
                    )}
                  </div>
                  <button
                    disabled={method === "Discovery" && !x.sources.length}
                    className="primary"
                  >
                    {method === "Manual"
                      ? "Add organisation"
                      : "Review candidates"}
                  </button>
                </form>
                {batch?.map((r, i) => (
                  <div key={i} className="drLog">
                    <b>
                      {r.name} · {r.domain}
                    </b>
                    <small>
                      {cat(r).name} · {r.city} · {r.country}
                    </small>
                    <button
                      className="drLink"
                      onClick={() => review(batch.filter((_, j) => i !== j))}
                    >
                      Remove
                    </button>
                  </div>
                ))}
                {!!batch?.length && (
                  <button
                    className="primary"
                    onClick={() => run("import/add", { rows: batch })}
                  >
                    Add reviewed firms
                  </button>
                )}
              </section>
            )}
            {tab === "Playbooks" && (
              <div className="drGrid">
                <section className="panel">
                  <h3>
                    <Settings2 />
                    Partner settings
                  </h3>
                  <div className="paBar paTabs">
                    {["categories", "lanes", "campaigns"].map((k) => (
                      <button
                        key={k}
                        aria-pressed={k === section}
                        onClick={() => {
                          config(k);
                          choose("");
                        }}
                      >
                        {k}
                      </button>
                    ))}
                  </div>
                  <select
                    aria-label="Edit record"
                    value={item.id}
                    onChange={(e) => choose(e.target.value)}
                  >
                    {group.map((r: R) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                  {!manager && <p>Managers edit these settings.</p>}
                  <form onSubmit={settings} key={section + item.id + x.version}>
                    <fieldset disabled={!manager}>
                      {field("name", "Name", item.name)}
                      {section === "categories" ? (
                        <>
                          {select("lane", "Lane", plan.lanes, item.lane)}
                          {field(
                            "roles",
                            "Decision-maker titles, comma separated",
                            item.roles,
                          )}
                          {field("offer", "Offering", item.offer)}
                          {select(
                            "service",
                            "Linked service",
                            x.services,
                            item.service,
                            "Unlinked",
                          )}
                          {field(
                            "models",
                            "Allowed models · " + models.join(", "),
                            item.models,
                          )}
                          {field(
                            "check",
                            "Checklist, comma separated",
                            item.check,
                          )}
                          {field("notes", "Notes", item.notes, false)}
                        </>
                      ) : section === "lanes" ? (
                        <>
                          {field(
                            "positioning",
                            "Positioning",
                            item.positioning,
                          )}
                          {field("ask", "The ask", item.ask)}
                          {field("avoid", "Avoid", item.avoid)}
                          {field(
                            "active",
                            "Active cadence (days)",
                            item.active,
                            true,
                            "number",
                          )}
                          {field(
                            "other",
                            "Other cadence (days)",
                            item.other,
                            true,
                            "number",
                          )}
                        </>
                      ) : (
                        <>
                          {field(
                            "places",
                            "Ordered locations, comma separated",
                            item.places,
                          )}
                          <p>Use zero to leave a target unset.</p>
                          {[
                            ["identify", "Weekly identified"],
                            ["approach", "Weekly approached"],
                            ["meet", "Weekly meetings minimum"],
                            ["upper", "Weekly meetings maximum"],
                            ["active", "Active partners in 90 days"],
                          ].map(([k, t]) =>
                            field(k, t, item[k], true, "number"),
                          )}
                        </>
                      )}
                      {manager && (
                        <button className="primary">Save settings</button>
                      )}
                    </fieldset>
                  </form>
                  {feedback}
                </section>
                <section className="panel">
                  <h3>Service gaps · {gaps.length}</h3>
                  {gaps.map((g: R) => (
                    <button
                      className="mqChoice"
                      key={g.id}
                      onClick={() => {
                        config("categories");
                        choose(g.id);
                      }}
                    >
                      {g.name}
                      <ArrowRight />
                    </button>
                  ))}
                </section>
              </div>
            )}
          </>
        )}
      </fieldset>
    </div>
  );
}
