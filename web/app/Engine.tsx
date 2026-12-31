"use client";
import { SignalContacts } from "./Contacts";
import { useEffect, useState, FormEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bookmark,
  Check,
  ChevronRight,
  ExternalLink,
  Filter,
  Plus,
  Radio,
  RefreshCw,
  Search,
  Settings2,
  X,
} from "lucide-react";
type R = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
const unique = (rows: R[], k: string) =>
  Array.from(new Set<string>(rows.map((r) => r[k]).filter(Boolean))).sort();
const levels = ["High", "Medium", "Low"];
const reasons = [
  "Wrong industry",
  "Already a client",
  "Too early",
  "Too late",
  "No fit",
  "Wrong service",
  "Other",
];
const toggle = (items: string[], v: string) =>
  items.includes(v) ? items.filter((x) => x !== v) : [...items, v];
const options = (values: string[]) =>
  values.map((x) => <option key={x}>{x}</option>);
function Links({ links }: { links: string[] }) {
  return (
    <div className="seLinks">
      {links.map((x, i) => (
        <a key={x} href={x} target="_blank" rel="noopener noreferrer" title={x}>
          <ExternalLink size={13} />
          {new URL(x).hostname.replace(/^www\./, "")}
          {links.length > 1 ? " · " + (i + 1) : ""}
        </a>
      ))}
    </div>
  );
}
export default function Engine({
  onDossier, onDraft,
  api,
  user,
  notify,
}: {
  onDossier:(cid:string)=>void;
  onDraft: (sid:string)=>void;
  api: API;
  user: R;
  notify: (s: string) => void;
}) {
  const [meta, set] = useState<R>(),
    [filters, filter] = useState<R>({ types: [], industries: [] }),
    [result, show] = useState<R>(),
    [page, move] = useState(0),
    [modal, open] = useState(""),
    [err, fail] = useState(""),
    [busy, wait] = useState(false),
    [detail, review] = useState<R>(),
    [version, tick] = useState(0),
    [chosen, choose] = useState<string[]>([]),
    [view, pick] = useState(""),
    [draft, edit] = useState<R>({}),
    [progress, report] = useState("");
  const all: string[] = meta?.types.map((t: R) => t.name) || [],
    companies: R[] = meta?.companies || [],
    cfg = meta?.settings || {};
  const reload = () => tick((i) => i + 1);
  function change(f: R, name = "") {
    filter(f);
    move(0);
    choose([]);
    pick(name);
    fail("");
  }
  function dialog(name: string) {
    fail("");
    edit(filters);
    open(name);
  }
  async function run(fn: () => Promise<void>) {
    wait(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
      report("");
    }
  }
  useEffect(() => {
    let alive = true;
    api("engine")
      .then((m) => {
        if (!alive) return;
        set(m);
        filter((f) =>
          version === 0
            ? { types: m.types.map((t: R) => t.name), industries: [] }
            : f,
        );
      })
      .catch((e) => fail(e.message));
    return () => {
      alive = false;
    };
  }, [version]);
  useEffect(() => {
    let alive = true;
    show(undefined);
    if (!filters.types.length) return;
    const id = setTimeout(
      () =>
        api("engine/list?offset=" + page * 25, filters)
          .then((r) => {
            if (alive) show(r);
          })
          .catch((e) => {
            if (alive) fail(e.message);
          }),
      200,
    );
    return () => {
      alive = false;
      clearTimeout(id);
    };
  }, [filters, page, version]);
  const count = Object.keys(filters).filter(
    (k) => !["search", "types"].includes(k) && !!filters[k]?.length,
  ).length;
  const rows: R[] = result?.rows || [];
  function loadView(name: string) {
    const f = meta?.views.find((v: R) => v.name === name)?.filters;
    change(
      f
        ? { ...f, types: f.types.filter((x: string) => all.includes(x)) }
        : { types: all, industries: [] },
      name,
    );
  }
  function assess(ids: string[]) {
    run(async () => {
      let first: R | undefined;
      const skipped: string[] = [];
      for (let i = 0; i < ids.length; i++) {
        report("Checking " + (i + 1) + " of " + ids.length);
        try {
          const r = await api("engine/" + ids[i] + "/assess", {});
          if (!first) first = r;
        } catch (e) {
          if (ids.length === 1) throw e;
          skipped.push((e as Error).message);
        }
      }
      review(first);
      choose([]);
      reload();
      if (skipped.length)
        fail(
          ids.length -
            skipped.length +
            " assessed · " +
            skipped.length +
            " skipped. " +
            skipped[0],
        );
      else if (ids.length > 1)
        notify(ids.length + " assessed · Open each signal for its review");
    });
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget),
      d = Object.fromEntries(fields) as R;
    run(async () => {
      if (modal === "Filters") {
        change({
          ...filters,
          region: null,
          city: null,
          ...Object.fromEntries(
            Object.entries(d).map(([k, v]) => [k, v || null]),
          ),
          industries: fields.getAll("industries"),
        });
      } else if (modal === "Save view") {
        notify(
          (await api("engine/view", { name: d.name.trim(), filters })).message,
        );
        pick(d.name.trim());
        reload();
      } else if (modal === "Add signal") {
        const r = await api("engine/manual", d);
        notify(r.action);
        change({ types: [d.kind], industries: [] });
        reload();
      } else if (modal === "Compatibility settings") {
        notify(
          (
            await api("engine/settings", {
              ...d,
              model: d.model || null,
              enabled: !!d.enabled,
              input_rate: d.input_rate || null,
              output_rate: d.output_rate || null,
            })
          ).message,
        );
        reload();
      } else if (modal === "Override") {
        const [service_id, trigger] = d.service.split(":");
        review(
          await api("engine/" + detail!.signal.id + "/override", {
            version: detail!.work.version,
            reason: d.reason,
            recommendation: d.recommendation || null,
            service_id: service_id || null,
            trigger: Number(trigger || 0),
          }),
        );
        notify("Decision saved");
      }
      open("");
    });
  }
  const s = detail?.signal,
    w = detail?.work,
    a = detail?.fit?.assessment,
    override = detail?.services.find((x: R) => x.id === w?.service_id);
  const locations = companies.filter(
    (c) => !draft.country || c.country === draft.country,
  );
  const cities = locations.filter(
    (c) => !draft.region || c.region === draft.region,
  );
  const alert = err && <p role="alert">{err}</p>;
  return (
    <div className="master kc se" aria-busy={busy}>
      {!modal && alert}
      {detail ? (
        <>
          <div className="spread seBack">
            <button
              className="secondary"
              disabled={busy}
              onClick={() => {
                review(undefined);
                fail("");
              }}
            >
              <ArrowLeft />
              Signals
            </button>
            <small>
              Owner · {w.owner} · {w.status}
            </small>
          </div>
          <div className="panel seEvent">
            <div className="spread">
              <span className="seTag">{s.kind}</span>
              <small>
                {s.event_date} · {s.confidence} confidence
              </small>
            </div>
            <h2>{s.headline}</h2>
            <b>
              {[s.company, s.city, s.country, s.industry]
                .filter(Boolean)
                .join(" · ")}
            </b>
            <p>{s.summary}</p>
            <Links links={s.links} />
          </div>
          <SignalContacts key={s.id} sid={s.id} api={api}/>
          <div className="drRow drStart"><b>Company research</b><button className="primary" onClick={()=>onDossier(s.company_id)}>Open dossier →</button></div>
          <div className="drRow drStart"><b>Email draft & approval</b><button className="primary" onClick={()=>onDraft(s.id)}>Open draft →</button></div>
          <div className="seReview">
            <section className="panel">
              <div className="spread">
                <h2>IMR compatibility</h2>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => assess([s.id])}
                >
                  {progress || (a ? "Reassess" : "Assess fit")}
                </button>
              </div>
              {s.already_client && (
                <p className="seWarn">
                  Already a client · Cold outreach blocked
                </p>
              )}
              {!a ? (
                <p>
                  Compatibility scoring requires a full company dossier. You can
                  still check active services and permitted projects. Configured
                  service ranking may incur charges.
                </p>
              ) : (
                <>
                  <div className="seScore">
                    {a.awaiting_dossier ? (
                      <b>Awaiting full dossier</b>
                    ) : (
                      <strong>
                        {a.score ?? "—"}
                        <small> / 100</small>
                      </strong>
                    )}
                    <span className={"seTag " + detail.decision}>
                      {detail.decision}
                    </span>
                  </div>
                  {a.issue && <p className="seWarn">{a.issue}</p>}
                  {!a.awaiting_dossier && (
                    <>
                      {a.reasoning?.map((x: string, i: number) => (
                        <p key={i}>{x}</p>
                      ))}
                      <h3>Business decision</h3>
                      <p>{a.decision || "Unknown"}</p>
                      <h3>Purchasing capacity</h3>
                      <p>{a.capacity}</p>
                      <h3>Urgency</h3>
                      <p>
                        {[a.urgency || "Unknown", a.urgency_reason]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                      <h3>Target segment</h3>
                      <p>{a.segment}</p>
                      <h3>Evidence</h3>
                      {a.citations.map((x: R, i: number) => (
                        <div key={i} className="seFact">
                          <p>{x.text}</p>
                          <small>{x.source}</small>
                        </div>
                      ))}
                      <small>
                        Reassess after updating the company dossier. Missing
                        facts remain unknown.
                      </small>
                    </>
                  )}
                  <div className="seFact">
                    {a.awaiting_dossier ? (
                      <b>
                        {w.recommendation
                          ? "Manual decision"
                          : "No model recommendation"}
                      </b>
                    ) : (
                      <b>Model recommendation · {a.recommendation}</b>
                    )}
                    {w.reason && <p>Override · {w.reason}</p>}
                    <button
                      className="secondary"
                      disabled={busy}
                      onClick={() => dialog("Override")}
                    >
                      Override
                    </button>
                  </div>
                </>
              )}
            </section>
            <div>
              <section className="panel">
                <h2>Service match</h2>
                {w.service_id && (
                  <div className="seFact">
                    <small>Selected service</small>
                    <b>{override?.title || "Service unavailable"}</b>
                    <p>{override && w.pitch}</p>
                  </div>
                )}
                {!detail.fit?.result.length && (
                  <p>
                    {detail.fit?.status ||
                      "Assess fit to find a service and pitch."}
                  </p>
                )}
                {detail.fit?.result.map((v: R, i: number) => (
                  <div className="seFact" key={v.id}>
                    <small>
                      {i ? "Secondary" : "Primary"} · {v.score}/100
                    </small>
                    <b>{v.title}</b>
                    <p>{v.reason}</p>
                    <blockquote>{v.pitch}</blockquote>
                  </div>
                ))}
              </section>
              <section className="panel">
                <h2>Project references</h2>
                {!detail.projects.length && (
                  <p>
                    {a
                      ? "No eligible references."
                      : "Assess fit to see up to three studies."}
                  </p>
                )}
                {detail.projects.map((p: R) => (
                  <div className="seFact" key={p.id}>
                    <small>
                      {p.score}% similarity · {p.permission}
                    </small>
                    <b>{p.title}</b>
                    <p>
                      {p.label}
                      {p.year ? " · " + p.year : ""}
                    </p>
                    <small>{p.reason}</small>
                  </div>
                ))}
              </section>
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="seActions">
            <div>
              <select
                aria-label="Saved views"
                value={view}
                onChange={(e) => loadView(e.target.value)}
              >
                <option value="">All signals</option>
                {options(meta?.views.map((v: R) => v.name) || [])}
              </select>
              <button
                className="secondary"
                disabled={!filters.types.length}
                onClick={() => dialog("Save view")}
              >
                <Bookmark />
                Save view
              </button>
              {view && (
                <button
                  className="secondary"
                  onClick={() => dialog("Remove view")}
                >
                  Remove view
                </button>
              )}
            </div>
            <div>
              {user.role === "Admin" && (
                <button
                  className="secondary"
                  title="Compatibility settings"
                  aria-label="Compatibility settings"
                  onClick={() => dialog("Compatibility settings")}
                >
                  <Settings2 />
                </button>
              )}
              <button
                className="secondary"
                disabled={!filters.types.length || busy}
                onClick={() =>
                  run(async () => {
                    notify((await api("engine/fetch", filters)).message);
                    reload();
                  })
                }
              >
                <RefreshCw />
                Fetch now
              </button>
              <button
                className="primary"
                disabled={!all.length}
                onClick={() => dialog("Add signal")}
              >
                <Plus size={16} />
                Add signal
              </button>
            </div>
          </div>
          <section className="seTypes">
            <div className="spread">
              <b>
                Signal types · {filters.types.length} of {all.length}
              </b>
              <button
                onClick={() =>
                  change({
                    ...filters,
                    types: filters.types.length === all.length ? [] : all,
                  })
                }
              >
                {filters.types.length === all.length
                  ? "Clear selection"
                  : "Select all"}
              </button>
            </div>
            <div>
              {all.map((k) => (
                <button
                  key={k}
                  aria-pressed={filters.types.includes(k)}
                  onClick={() =>
                    change({ ...filters, types: toggle(filters.types, k) })
                  }
                >
                  {filters.types.includes(k) && <Check size={14} />}
                  {k}
                </button>
              ))}
            </div>
          </section>
          <div className="tools">
            <div className="field">
              <Search />
              <input
                placeholder="Search companies and signals"
                value={filters.search || ""}
                onChange={(e) =>
                  change({ ...filters, search: e.target.value || null })
                }
              />
            </div>
            <button className="secondary" onClick={() => dialog("Filters")}>
              <Filter />
              Filters{count ? " · " + count : ""}
            </button>
            {count > 0 && (
              <button
                onClick={() => change({ types: filters.types, industries: [] })}
              >
                Reset filters
              </button>
            )}
            <button
              className="secondary"
              title="Reload signals"
              aria-label="Reload signals"
              onClick={reload}
            >
              <RefreshCw />
            </button>
          </div>
          <div className="seList">
            <div className="spread">
              <label className="seCheck">
                <input
                  type="checkbox"
                  disabled={!rows.length || busy}
                  checked={!!rows.length && chosen.length === rows.length}
                  onChange={(e) =>
                    choose(e.target.checked ? rows.map((x) => x.id) : [])
                  }
                />
                {chosen.length
                  ? chosen.length + " selected"
                  : (result?.total || 0) + " signals"}
              </label>
              {chosen.length ? (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => assess(chosen)}
                >
                  {progress || "Assess selected"}
                </button>
              ) : (
                <small>Newest first</small>
              )}
            </div>
            {rows.map((x) => (
              <article key={x.id}>
                <input
                  type="checkbox"
                  aria-label={"Select " + x.headline}
                  disabled={busy}
                  checked={chosen.includes(x.id)}
                  onChange={() => choose(toggle(chosen, x.id))}
                />
                <div>
                  <div className="seSub">
                    <b>{x.company}</b>
                    {x.already_client && (
                      <span className="seTag Hold">Already a client</span>
                    )}
                    <small>
                      {[x.city, x.country].filter(Boolean).join(", ")}
                    </small>
                  </div>
                  <button
                    className="seTitle"
                    disabled={busy}
                    onClick={() =>
                      run(async () =>
                        review(await api("engine/" + x.id + "/open", {})),
                      )
                    }
                  >
                    {x.headline}
                    <ChevronRight size={16} />
                  </button>
                  <div className="seSub">
                    <small>{x.kind}</small>
                    <span>·</span>
                    <small>
                      {x.links.length} source{x.links.length === 1 ? "" : "s"}
                    </small>
                    <Links links={x.links} />
                  </div>
                </div>
                <div>
                  <time>{x.event_date}</time>
                  <span className={"seTag " + x.confidence}>
                    {x.confidence} confidence
                  </span>
                </div>
              </article>
            ))}
            {!rows.length && (
              <div className="empty">
                <Radio />
                <h2>
                  {!meta
                    ? "Loading signal types…"
                    : !filters.types.length
                      ? "Choose a signal type"
                      : !result
                        ? "Loading signals…"
                        : "No matching signals"}
                </h2>
                <p>
                  {meta && !all.length
                    ? "Enable or publish a signal type."
                    : "Try another filter, refresh your sources or add a sourced signal."}
                </p>
              </div>
            )}
            {result && result.total > 25 && (
              <div className="spread">
                <button
                  disabled={page === 0}
                  onClick={() => {
                    move(page - 1);
                    choose([]);
                  }}
                >
                  <ArrowLeft />
                </button>
                Page {page + 1} of {Math.ceil(result.total / 25)}
                <button
                  disabled={(page + 1) * 25 >= result.total}
                  onClick={() => {
                    move(page + 1);
                    choose([]);
                  }}
                >
                  <ArrowRight />
                </button>
              </div>
            )}
          </div>
        </>
      )}
      {modal && (
        <dialog
          className="masterModal"
          aria-label={modal}
          ref={(n) => {
            if (n && !n.open) n.showModal();
          }}
          onCancel={() => open("")}
        >
          <div className="spread">
            <h2>{modal}</h2>
            <button aria-label="Close" onClick={() => open("")}>
              <X />
            </button>
          </div>
          {alert}
          {modal === "Remove view" ? (
            <>
              <p>
                Remove “{view}” from your saved views? Signals stay in the
                repository.
              </p>
              <button
                className="secondary"
                onClick={() =>
                  run(async () => {
                    await api("engine/view", { name: view });
                    open("");
                    loadView("");
                    reload();
                  })
                }
              >
                Confirm removal
              </button>
            </>
          ) : (
            <form onSubmit={submit}>
              <div className="formGrid">
                {modal === "Filters" && (
                  <>
                    <fieldset className="wide">
                      <legend>Industries</legend>
                      <div className="seChoices">
                        {unique(companies, "industry").map((i) => (
                          <label className="seCheck" key={i}>
                            <input
                              type="checkbox"
                              name="industries"
                              value={i}
                              defaultChecked={filters.industries.includes(i)}
                            />
                            {i}
                          </label>
                        ))}
                        {!unique(companies, "industry").length && (
                          <small>No recorded industries</small>
                        )}
                      </div>
                    </fieldset>
                    <label>
                      Country
                      <select
                        name="country"
                        value={draft.country || ""}
                        onChange={(e) =>
                          edit({
                            ...draft,
                            country: e.target.value,
                            region: "",
                            city: "",
                          })
                        }
                      >
                        <option value="">All countries</option>
                        {options(unique(companies, "country"))}
                      </select>
                    </label>
                    <label>
                      State or province
                      <select
                        name="region"
                        disabled={!draft.country}
                        value={draft.region || ""}
                        onChange={(e) =>
                          edit({ ...draft, region: e.target.value, city: "" })
                        }
                      >
                        <option value="">All states</option>
                        {options(unique(locations, "region"))}
                      </select>
                    </label>
                    <label>
                      City
                      <select
                        name="city"
                        disabled={!draft.country}
                        value={draft.city || ""}
                        onChange={(e) =>
                          edit({ ...draft, city: e.target.value })
                        }
                      >
                        <option value="">All cities</option>
                        {options(unique(cities, "city"))}
                      </select>
                    </label>
                    <label>
                      Confidence
                      <select
                        name="confidence"
                        defaultValue={filters.confidence || ""}
                      >
                        <option value="">Any confidence</option>
                        {options(levels)}
                      </select>
                    </label>
                    <label>
                      From
                      <input
                        type="date"
                        name="start"
                        defaultValue={filters.start || ""}
                      />
                    </label>
                    <label>
                      Through
                      <input
                        type="date"
                        name="end"
                        defaultValue={filters.end || ""}
                      />
                    </label>
                    <label className="wide">
                      Source URL contains
                      <input
                        name="source"
                        defaultValue={filters.source || ""}
                      />
                    </label>
                  </>
                )}
                {modal === "Save view" && (
                  <label className="wide">
                    View name
                    <input
                      name="name"
                      required
                      maxLength={100}
                      defaultValue={view}
                    />
                    <small>Reuse a name to update your saved filters.</small>
                  </label>
                )}
                {modal === "Add signal" && (
                  <>
                    <label>
                      Company
                      <select name="company_id" required defaultValue="">
                        <option value="">Choose from directory</option>
                        {companies.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.legal_name} · {c.country}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Signal type
                      <select name="kind" defaultValue={filters.types[0]}>
                        {options(all)}
                      </select>
                    </label>
                    {!companies.length && (
                      <small className="wide">
                        A Platform Admin must add the company to the Master
                        database first.
                      </small>
                    )}
                    <label className="wide">
                      Headline
                      <input name="headline" required maxLength={2000} />
                    </label>
                    <label className="wide">
                      Summary
                      <textarea name="summary" required maxLength={2000} />
                    </label>
                    <label>
                      Event date
                      <input name="event_date" required type="date" />
                    </label>
                    <label>
                      Confidence
                      <select name="confidence" defaultValue="Medium">
                        {options(levels)}
                      </select>
                    </label>
                    <label className="wide">
                      Public source link
                      <input
                        name="source"
                        required
                        type="url"
                        pattern="https?://.+"
                        placeholder="https://"
                      />
                    </label>
                    <small className="wide">
                      Only enter public facts. The shared repository checks for
                      duplicates before adding the event.
                    </small>
                  </>
                )}
                {modal === "Compatibility settings" && (
                  <>
                    <label>
                      Provider
                      <select name="provider" defaultValue={cfg.provider}>
                        <option value="OpenAI">OpenAI compatible</option>
                        <option>Claude</option>
                      </select>
                    </label>
                    <label>
                      Model ID
                      <input name="model" defaultValue={cfg.model || ""} />
                    </label>
                    {["input", "output"].map((k) => (
                      <label key={k}>
                        USD per million {k} tokens
                        <input
                          name={k + "_rate"}
                          type="number"
                          step="any"
                          min={0}
                          defaultValue={cfg[k + "_rate"] ?? ""}
                        />
                      </label>
                    ))}
                    <label className="wide seCheck">
                      <input
                        type="checkbox"
                        name="enabled"
                        defaultChecked={cfg.enabled}
                      />
                      Enable AI scoring for companies with full dossiers
                    </label>
                    <p className="wide">
                      Scoring stays on hold until a full dossier is available,
                      even when enabled. Service ranking has its own settings in
                      Company Profile and may incur charges.
                    </p>
                    <small className="wide">
                      {meta?.usage.calls} calls this month · Estimated USD{" "}
                      {Number(meta?.usage.cost).toFixed(4)} ·{" "}
                      {meta?.usage.unpriced} unpriced
                    </small>
                  </>
                )}
                {modal === "Override" && (
                  <>
                    <label>
                      Recommendation
                      <select name="recommendation">
                        <option value="">Keep current</option>
                        {options(["Pursue", "Hold", "Discard"])}
                      </select>
                    </label>
                    <label>
                      Reason code
                      <select name="reason" required defaultValue="">
                        <option value="">Choose reason</option>
                        {options(reasons)}
                      </select>
                    </label>
                    <label className="wide">
                      Service and pitch
                      <select name="service">
                        <option value="">Keep current</option>
                        {detail?.services.flatMap((v: R) =>
                          v.triggers
                            .filter((t: R) => t.kind === "Signal")
                            .map((t: R, i: number) => (
                              <option key={v.id + i} value={v.id + ":" + i}>
                                {v.title} · {t.name} · {t.pitch}
                              </option>
                            )),
                        )}
                      </select>
                    </label>
                  </>
                )}
              </div>
              <div className="endRow">
                <button type="button" onClick={() => open("")}>
                  Cancel
                </button>
                <button className="primary" disabled={busy}>
                  {modal === "Filters"
                    ? "Apply filters"
                    : modal === "Override"
                      ? "Save override"
                      : modal === "Compatibility settings"
                        ? "Save settings"
                        : modal}
                </button>
              </div>
            </form>
          )}
        </dialog>
      )}
    </div>
  );
}
