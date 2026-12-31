"use client";
import { useState, useEffect, FormEvent, ReactNode } from "react";
import {
  Plus,
  Upload,
  X,
  BookOpen,
  Layers,
  Inbox,
  Target,
  Settings2,
  ArrowUpRight,
  Trash2,
  Search,
  FileText,
  ChevronRight,
} from "lucide-react";
type R = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
const day = () => new Date().toISOString().slice(0, 10);
const stamp = (v: string) =>
  new Date(v).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const tabs = ["Overview", "Services", "Imports", "Match services", "Settings"];
const icons = [BookOpen, Layers, Inbox, Target, Settings2];
const lines = [
  "Full description",
  "Supporting proof",
  "Long description",
  "Medium description",
  "Exclusions",
  "Answer",
  "Response",
  "Methodology",
  "Deliverables",
  "Instructions",
  "Sample emails",
];
function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  return (
    <dialog
      className="masterModal"
      ref={(node) => {
        if (node && !node.open) node.showModal();
      }}
      onCancel={close}
      aria-label={title}
    >
      <div className="spread">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
async function read(file: File) {
  if (file.size > 8388608) throw Error("Select a file up to 8 MiB.");
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(Error("File could not be read"));
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.readAsDataURL(file);
  });
}
function Facts({ r }: { r: R }) {
  return (
    <div className="pfFacts">
      {Object.entries(r.data || {}).map(([k, v]) => (
        <div key={k}>
          <small>{k}</small>
          <p>{String(v)}</p>
        </div>
      ))}
      {r.triggers?.map((m: R, i: number) => (
        <div key={i}>
          <small>
            {m.kind} · {m.name}
          </small>
          <b>{m.reason}</b>
          <p>{m.pitch}</p>
        </div>
      ))}
      {r.evidence && (
        <small>
          Source · {r.evidence} · {r.evidence_date}
        </small>
      )}
      {r.shareable && <small>Approved for sharing</small>}
    </div>
  );
}
function Editor({
  entry,
  info,
  section,
  save,
  busy,
}: {
  entry: R;
  info: R;
  section: string;
  save: (d: R, f?: File) => void;
  busy: boolean;
}) {
  const [maps, update] = useState<R[]>(entry.triggers || []),
    [part, set] = useState(section),
    [field, select] = useState(entry.field || info.sections[section]?.[0]);
  const service = part === "Services",
    candidate = !!entry.candidate,
    others: R[] = info.entries.filter(
      (x: R) => x.section === "Services" && x.id !== entry.id,
    );
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget),
      d = Object.fromEntries(data) as R;
    const file = data.get("image") as File;
    const attrs: R = {};
    if (candidate) attrs[field] = d.value;
    else
      info.sections[part].forEach((k: string, i: number) => {
        if (d["info" + i]?.trim()) attrs[k] = d["info" + i];
      });
    save(
      {
        id: entry.id || null,
        version: entry.version || 0,
        section: part,
        title: d.title,
        data: attrs,
        evidence: d.evidence,
        evidence_date: d.date,
        shareable: !!d.shareable,
        signature_id: entry.signature_id || null,
        source_id: entry.source_id || null,
        candidate: entry.candidate || null,
        active: !service || !!d.active,
        related: data.getAll("related"),
        parent_id: d.parent || null,
        triggers: service ? maps : [],
        reason: d.reason,
      },
      file?.size ? file : undefined,
    );
  }
  return (
    <form onSubmit={submit}>
      {candidate && (
        <>
          <div className="pfQuote">
            <small>Original excerpt · {entry.source_title}</small>
            <p>{entry.excerpt}</p>
          </div>
          <div className="formGrid">
            <label>
              Section
              <select
                value={part}
                onChange={(e) => {
                  set(e.target.value);
                  select(info.sections[e.target.value][0]);
                }}
              >
                {Object.keys(info.sections).map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
            <label>
              Field
              <select value={field} onChange={(e) => select(e.target.value)}>
                {info.sections[part].map((k: string) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
          </div>
        </>
      )}
      <label>
        {service ? "Service name" : "Record title"}
        <input
          required
          name="title"
          maxLength={300}
          defaultValue={entry.title || ""}
          placeholder={service ? "As listed in your catalogue" : part}
        />
      </label>
      {candidate ? (
        <label>
          Proposed value
          <textarea
            required
            name="value"
            rows={4}
            defaultValue={entry.excerpt}
          />
        </label>
      ) : (
        <div className="formGrid">
          {info.sections[part].map((k: string, i: number) => (
            <label key={k} className={lines.includes(k) ? "wide" : ""}>
              {k}
              {k === "Project IDs" ? (
                <small>
                  {entry.linked_projects || 0} linked · Manage links in Project
                  Database
                </small>
              ) : lines.includes(k) ? (
                <textarea
                  name={"info" + i}
                  defaultValue={entry.data?.[k] || ""}
                  rows={3}
                />
              ) : k.endsWith("permission") ? (
                <select name={"info" + i} defaultValue={entry.data?.[k] || ""}>
                  <option value="">Unknown</option>
                  <option>Yes</option>
                  <option>No</option>
                </select>
              ) : (
                <input name={"info" + i} defaultValue={entry.data?.[k] || ""} />
              )}
            </label>
          ))}
        </div>
      )}
      {part === "Identity" && (
        <label>
          Private signatory image · PNG or JPEG
          <input type="file" accept="image/png,image/jpeg" name="image" />
          <small>
            {entry.signature_id
              ? "Image on file. Upload to replace."
              : "Stored privately. No signature is applied."}
          </small>
        </label>
      )}
      {service && (
        <>
          {entry.id && <small>Service ID · {entry.id}</small>}
          <label>
            Parent service
            <select name="parent" defaultValue={entry.parent_id || ""}>
              <option value="">Top level</option>
              {others.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.title}
                </option>
              ))}
            </select>
          </label>
          {others.length > 0 && (
            <details>
              <summary>Related services</summary>
              {others.map((x) => (
                <label key={x.id} className="check">
                  <input
                    type="checkbox"
                    name="related"
                    value={x.id}
                    defaultChecked={entry.related?.includes(x.id)}
                  />
                  {x.title}
                </label>
              ))}
            </details>
          )}
          <label className="check">
            <input
              type="checkbox"
              name="active"
              defaultChecked={entry.active ?? !candidate}
            />
            Active for matching
          </label>
          <div className="spread">
            <h3>Trigger map</h3>
            <button
              className="secondary"
              type="button"
              onClick={() =>
                update([
                  ...maps,
                  { kind: "Signal", name: "", reason: "", pitch: "" },
                ])
              }
            >
              <Plus />
              Add trigger
            </button>
          </div>
          <datalist id="pfKinds">
            {info.types.map((k: string) => (
              <option value={k} key={k} />
            ))}
          </datalist>
          {maps.map((m, i) => {
            const change = (k: string, v: string) =>
              update(maps.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
            return (
              <div key={i} className="pfQuote">
                <div className="spread">
                  <b>Trigger {i + 1}</b>
                  <button
                    aria-label="Remove trigger"
                    type="button"
                    onClick={() => update(maps.filter((_, j) => i !== j))}
                  >
                    <Trash2 size={17} />
                  </button>
                </div>
                <label>
                  Source
                  <select
                    value={m.kind}
                    onChange={(e) => change("kind", e.target.value)}
                  >
                    <option>Signal</option>
                    <option>Partner</option>
                  </select>
                </label>
                <label>
                  {m.kind === "Signal" ? "Signal type" : "Partner category"}
                  <input
                    required
                    list={m.kind === "Signal" ? "pfKinds" : undefined}
                    value={m.name}
                    onChange={(e) => change("name", e.target.value)}
                  />
                </label>
                <label>
                  Reason
                  <input
                    required
                    value={m.reason}
                    onChange={(e) => change("reason", e.target.value)}
                  />
                </label>
                <label>
                  Two-line pitch angle
                  <textarea
                    rows={2}
                    required
                    value={m.pitch}
                    onChange={(e) => change("pitch", e.target.value)}
                  />
                </label>
              </div>
            );
          })}
        </>
      )}
      <div className="formGrid">
        <label>
          Evidence source
          <input
            name="evidence"
            required
            defaultValue={entry.evidence || entry.source_title}
          />
        </label>
        <label>
          Evidence date
          <input
            name="date"
            type="date"
            required
            defaultValue={entry.evidence_date || day()}
          />
        </label>
      </div>
      {part !== "Rate card" && (
        <label className="check">
          <input
            type="checkbox"
            name="shareable"
            defaultChecked={entry.shareable}
          />
          Approved for sharing
        </label>
      )}
      <label>
        Reason for change
        <input
          name="reason"
          required
          defaultValue={
            candidate
              ? "Reviewed source extract"
              : entry.id
                ? ""
                : "Initial entry"
          }
        />
      </label>
      <div className="endRow">
        <button disabled={busy} className="primary">
          {candidate
            ? "Approve entry"
            : service
              ? "Save service"
              : "Save entry"}
        </button>
      </div>
    </form>
  );
}
export default function Profile({
  api,
  notify,
  user,
}: {
  api: API;
  notify: (v: string) => void;
  user: R;
}) {
  const [data, set] = useState<R>(),
    [tab, go] = useState("Overview"),
    [modal, show] = useState(""),
    [entry, pick] = useState<R>({}),
    [sec, section] = useState("Identity"),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [q, search] = useState(""),
    [result, answer] = useState<R>(),
    [mode, choose] = useState("Signal"),
    [signal, signalTo] = useState(""),
    [file, upload] = useState<File>(),
    [source, select] = useState("");
  const admin = user.role === "Admin",
    manager = user.role === "Manager",
    edit = manager || admin;
  const refresh = () =>
    api("profile")
      .then(set)
      .catch((e) => fail(e.message));
  useEffect(() => {
    refresh();
    const timer = setInterval(() => {
      if (tab === "Imports") refresh();
    }, 8000);
    return () => clearInterval(timer);
  }, [tab]);
  if (!data) return <p>{error || "Loading company profile…"}</p>;
  const info = data,
    entries: R[] = data.entries,
    services = entries.filter((x) => x.section === "Services"),
    all = Object.keys(data.sections),
    sections = all.filter((x) => x !== "Services"),
    queue: R[] = data.queue || [];
  const serviceName = (id: string) =>
    services.find((x) => x.id === id)?.title || "Unknown service";
  function percent(k: string) {
    const f: string[] = info.sections[k];
    return Math.round(
      (100 *
        f.filter((name) =>
          entries.some(
            (x) =>
              x.section === k &&
              (name === "Project IDs" ? x.linked_projects > 0 : !!x.data[name]),
          ),
        ).length) /
        f.length,
    );
  }
  const score = all.length
    ? Math.round(all.reduce((a, k) => a + percent(k), 0) / all.length)
    : 0;
  const gaps = services
    .map((x) => ({
      x,
      list: [
        !x.triggers.length ? "Trigger map" : "",
        !x.data["Full description"] ? "Description" : "",
        !x.linked_projects ? "Project link" : "",
      ].filter(Boolean),
    }))
    .filter((x) => x.list.length);
  const pending = (info.matches as R[]).filter(
    (x) => x.override_id && !x.reviewed,
  );
  function open(title: string, k = sec, row: R = {}) {
    show(title);
    pick(row);
    section(k);
    fail("");
    upload(undefined);
  }
  function close() {
    show("");
    fail("");
    upload(undefined);
  }
  function view(k: string) {
    go(k);
    search("");
    fail("");
    if (k === "Services") section(k);
    else if (k === "Overview") section(sections[0] || "Identity");
  }
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function save(path: string, d: R) {
    run(async () => {
      const response = await api("profile/" + path, d);
      notify(response.message || "Saved");
      close();
      await refresh();
    });
  }
  function editEntry(d: R, f?: File) {
    run(async () => {
      if (f)
        d.signature_id = (
          await api("profile/import", {
            signature: true,
            title: f.name,
            content: await read(f),
          })
        ).id;
      const r = await api("profile/entry", d);
      close();
      notify(r.message);
      await refresh();
      if (!d.candidate) {
        view(d.section === "Services" ? "Services" : "Overview");
        section(d.section);
      }
    });
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.currentTarget)) as R;
    if (modal === "Import source")
      return run(async () => {
        if (!file && !d.url) throw Error("Choose a file or enter a URL.");
        await api(
          "profile/import",
          file
            ? { title: file.name, content: await read(file) }
            : { url: d.url },
        );
        close();
        view("Imports");
        await refresh();
        notify("Source queued for extraction");
      });
    if (modal === "Add field")
      return save("schema", { section: d.section, field: d.field });
    if (modal === "Change service")
      return run(async () => {
        const r = await api("profile/override/" + entry.id, d);
        answer({ ...entry, override_id: d.service, reason: d.reason });
        close();
        notify(r.message);
        await refresh();
      });
    if (tab === "Settings")
      return save("policy", {
        provider: d.provider,
        model: d.model || null,
        threshold: +d.threshold,
        enabled: !!d.enabled,
        input_rate: d.input_rate || null,
        output_rate: d.output_rate || null,
      });
    if (tab === "Match services")
      run(async () => {
        answer(undefined);
        const r = await api(
          "profile/match",
          signal
            ? {
                kind: "Signal",
                name: "Saved",
                body: "Saved",
                signal_id: signal,
              }
            : { kind: mode, name: d.name, body: d.body },
        );
        answer(r);
        await refresh();
      });
  }
  function list(rows: R[]) {
    return (
      <div className="typeList">
        {rows.length === 0 && (
          <div className="pfEmpty">
            <FileText size={25} />
            <p>{q ? "No matching entries." : "No entries yet."}</p>
          </div>
        )}
        {rows.map((x) => (
          <section key={x.id}>
            <div className="spread">
              <button
                className="typeTitle"
                onClick={() => open("Details", x.section, x)}
              >
                {x.indent ? "↳ ".repeat(x.indent) : ""}
                {x.title}
                <ChevronRight size={16} />
              </button>
              {x.section === "Services" && (
                <span className={"kcBadge " + (x.active ? "Active" : "")}>
                  {x.active ? "Active" : "Paused"}
                </span>
              )}
            </div>
            <p>
              {x.data["One-line description"] ||
                Object.values(x.data).slice(0, 2).join(" · ").slice(0, 190)}
            </p>
            <small>
              {x.parent_id && serviceName(x.parent_id) + " / "}
              {x.section === "Services" &&
                x.triggers.length +
                  " triggers · " +
                  (x.linked_projects || 0) +
                  " projects · "}
              v{x.version} · {stamp(x.updated_at)}
            </small>
            {edit && (
              <div className="typeActions">
                <button onClick={() => open("Edit entry", x.section, x)}>
                  Edit
                </button>
                <button
                  onClick={() =>
                    run(async () =>
                      open("History", x.section, {
                        ...x,
                        history: await api("profile/history/" + x.id),
                      }),
                    )
                  }
                >
                  History
                </button>
              </div>
            )}
          </section>
        ))}
      </div>
    );
  }
  const visible = entries.filter(
    (x) =>
      x.section === sec &&
      [x.title, ...Object.values(x.data)]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  function serviceTree(id: string | null = null, depth = 0): R[] {
    return services
      .filter((x) => (x.parent_id || null) === id)
      .flatMap((x) => [
        { ...x, indent: depth },
        ...serviceTree(x.id, depth + 1),
      ]);
  }
  const prefs = info.policy;
  return (
    <div className="master kc pf">
      <div className="tabs">
        {tabs.map((k, i) => {
          if ((k === "Settings" && !admin) || (k === "Imports" && !edit))
            return null;
          const Icon = icons[i];
          return (
            <button key={k} aria-pressed={k === tab} onClick={() => view(k)}>
              <Icon size={16} />
              {k}
              {k === "Imports" && queue.length > 0 && (
                <span>{queue.length}</span>
              )}
            </button>
          );
        })}
      </div>
      {error && !modal && <p role="alert">{error}</p>}
      {tab === "Overview" && (
        <>
          <div className="pfMetrics">
            {[
              ["Profile complete", score + "%"],
              ["Active services", services.filter((x) => x.active).length],
              ["Services with gaps", gaps.length],
              ["Pending review", queue.length],
            ].map(([k, n]) => (
              <div key={k}>
                <small>{k}</small>
                <strong>{n}</strong>
              </div>
            ))}
          </div>
          <div className="spread tools">
            <h2>Profile sections</h2>
            <div className="typeActions">
              {admin && (
                <button onClick={() => open("Add field")}>Customize</button>
              )}
              {edit && (
                <button
                  className="secondary"
                  onClick={() => open("Import source")}
                >
                  <Upload />
                  Import
                </button>
              )}
            </div>
          </div>
          <div className="pfLayout">
            <div className="pfMenu">
              {sections.map((k) => (
                <button
                  key={k}
                  aria-pressed={sec === k}
                  onClick={() => {
                    section(k);
                    search("");
                  }}
                >
                  <span>{k}</span>
                  <small>{percent(k)}%</small>
                  <progress max={100} value={percent(k)} />
                </button>
              ))}
            </div>
            <div>
              <div className="spread tools">
                <b>{sec}</b>
                {edit && (
                  <button className="primary" onClick={() => open("New entry")}>
                    <Plus />
                    Add entry
                  </button>
                )}
              </div>
              {list(visible)}
              {!all.length && <p>No profile information is shared yet.</p>}
            </div>
          </div>
        </>
      )}
      {tab === "Services" && (
        <>
          <div className="tools">
            <div className="field">
              <Search />
              <input
                placeholder="Find a service"
                value={q}
                onChange={(e) => search(e.target.value)}
              />
            </div>
            {edit && (
              <button
                className="primary"
                onClick={() => open("New service", "Services")}
              >
                <Plus />
                Add service
              </button>
            )}
          </div>
          <p>Catalogue completeness · {percent("Services")}%</p>
          {gaps.length > 0 && (
            <details className="pfQuote">
              <summary>{gaps.length} services with gaps</summary>
              {gaps.map(({ x, list }) => (
                <p key={x.id}>
                  {x.title} · {list.join(", ")}
                </p>
              ))}
            </details>
          )}
          {manager && pending.length > 0 && (
            <div className="pfQuote">
              <h3>Suggested trigger edits</h3>
              {pending.map((x) => (
                <div key={x.id}>
                  <p>
                    {x.trigger_name} → {serviceName(x.override_id)} · {x.reason}
                  </p>
                  <div className="typeActions">
                    <button
                      onClick={() =>
                        open(
                          "Edit entry",
                          "Services",
                          services.find((s) => s.id === x.override_id),
                        )
                      }
                    >
                      Edit trigger map
                    </button>
                    <button onClick={() => save("review/" + x.id, {})}>
                      Mark reviewed
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          {list(q ? visible : serviceTree())}
        </>
      )}
      {tab === "Imports" && (
        <>
          <div className="spread tools">
            <h2>Source documents</h2>
            <button className="primary" onClick={() => open("Import source")}>
              <Upload />
              Import source
            </button>
          </div>
          <p>
            Each excerpt requires Manager approval. Check the source and correct
            the suggested field before approving.
          </p>
          <div className="typeList">
            {(info.sources as R[])
              .filter((x) => x.status !== "Signature")
              .map((x) => (
                <section key={x.id}>
                  <div className="spread">
                    <b>{x.title}</b>
                    <span className={"kcBadge " + x.status}>{x.status}</span>
                  </div>
                  <small>
                    {stamp(x.created_at)} {x.problem}
                  </small>
                  {x.status === "Ready" && !info.demo && (
                    <a href={"/api/profile/source/" + x.id}>
                      Download source <ArrowUpRight size={15} />
                    </a>
                  )}
                </section>
              ))}
          </div>
          <div className="spread tools">
            <h2>Review queue</h2>
            <select
              aria-label="Filter source"
              value={source}
              onChange={(e) => select(e.target.value)}
            >
              <option value="">All sources</option>
              {info.sources
                .filter((s: R) => s.status === "Ready")
                .map((s: R) => (
                  <option value={s.id} key={s.id}>
                    {s.title}
                  </option>
                ))}
            </select>
          </div>
          <div className="typeList">
            {!queue.length && <p className="pfEmpty">No pending proposals.</p>}
            {queue
              .filter((x) => !source || x.source_id === source)
              .map((x) => (
                <section key={x.id}>
                  <small>{x.source_title}</small>
                  <b>
                    {x.section} · {x.field}
                  </b>
                  <p>{x.excerpt}</p>
                  {manager && (
                    <div className="typeActions">
                      <button
                        onClick={() =>
                          open("Review proposal", x.section, {
                            ...x,
                            candidate: x.id,
                            id: null,
                            title: x.section === "Services" ? "" : x.field,
                          })
                        }
                      >
                        Review
                      </button>
                      <button onClick={() => save("reject/" + x.id, {})}>
                        Reject
                      </button>
                    </div>
                  )}
                </section>
              ))}
          </div>
        </>
      )}
      {tab === "Match services" && (
        <>
          <div className="pfLayout pfMatch">
            <form className="panel" onSubmit={submit}>
              <h2>Test a match</h2>
              <label>
                Input
                <select
                  value={mode}
                  onChange={(e) => {
                    choose(e.target.value);
                    signalTo("");
                  }}
                >
                  <option>Signal</option>
                  <option>Partner</option>
                </select>
              </label>
              {mode === "Signal" && (
                <label>
                  Repository signal
                  <select
                    value={signal}
                    onChange={(e) => signalTo(e.target.value)}
                  >
                    <option value="">Paste a signal</option>
                    {info.signals.map((s: R) => (
                      <option key={s.id} value={s.id}>
                        {s.headline}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {!signal && (
                <>
                  <label>
                    {mode === "Signal" ? "Signal type" : "Partner category"}
                    <input
                      name="name"
                      key={mode}
                      required
                      list={mode === "Signal" ? "triggerOptions" : undefined}
                    />
                  </label>
                  <datalist id="triggerOptions">
                    {info.types.map((k: string) => (
                      <option value={k} key={k} />
                    ))}
                  </datalist>
                  <label>
                    Context
                    <textarea
                      required
                      name="body"
                      rows={5}
                      placeholder="Paste the event or partner details here"
                    />
                  </label>
                </>
              )}
              <small>
                Minimum fit · {prefs.threshold}/100 ·{" "}
                {info.demo
                  ? "Simulation"
                  : prefs.enabled
                    ? prefs.provider
                    : "Ranking off"}
              </small>
              <button disabled={busy} className="primary">
                Find services
              </button>
            </form>
            <div className="panel">
              <h2>Recommendation</h2>
              {!result ? (
                <p>
                  Run a test to see the selected service, reason and pitch
                  angle.
                </p>
              ) : (
                <>
                  <p>
                    {result.status} · {result.candidates.length} candidates
                  </p>
                  {result.result.map((x: R, i: number) => (
                    <div key={x.id} className="pfQuote">
                      <small>
                        {i === 0 ? "Primary" : "Secondary"} · {x.score}/100
                      </small>
                      <b>{x.title}</b>
                      <p>{x.reason}</p>
                      <p>{x.pitch}</p>
                      <small>{x.id}</small>
                    </div>
                  ))}
                  {result.override_id && (
                    <p>
                      Changed to {serviceName(result.override_id)} ·{" "}
                      {result.reason}
                    </p>
                  )}
                  {user.id === result.actor && (
                    <button
                      className="secondary"
                      onClick={() => open("Change service", sec, result)}
                    >
                      Change service
                    </button>
                  )}
                </>
              )}
            </div>
          </div>
          <h3>Recent matches</h3>
          <div className="typeList">
            {info.matches.map((x: R) => (
              <section key={x.id}>
                <button className="typeTitle" onClick={() => answer(x)}>
                  {x.trigger_name}
                  <ChevronRight size={16} />
                </button>
                <small>
                  {x.status} · {stamp(x.created_at)}
                </small>
              </section>
            ))}
          </div>
        </>
      )}
      {tab === "Settings" && (
        <form className="panel narrow" onSubmit={submit}>
          <h2>Service ranking</h2>
          <p>
            Match requests share the submitted context and shortlisted service
            details with the chosen model. Only use approved information.
          </p>
          <div className="formGrid">
            <label>
              Minimum score
              <input
                type="number"
                required
                name="threshold"
                min={1}
                max={100}
                defaultValue={prefs.threshold}
              />
            </label>
            <label>
              Provider
              <select name="provider" defaultValue={prefs.provider}>
                <option value="OpenAI">OpenAI compatible</option>
                <option>Claude</option>
              </select>
            </label>
            <label className="wide">
              Model ID
              <input name="model" defaultValue={prefs.model || ""} />
            </label>
            {["input", "output"].map((k) => (
              <label key={k}>
                USD per million {k} tokens
                <input
                  min={0}
                  name={k + "_rate"}
                  type="number"
                  step="any"
                  defaultValue={prefs[k + "_rate"] ?? ""}
                />
              </label>
            ))}
          </div>
          <label className="check">
            <input
              name="enabled"
              type="checkbox"
              defaultChecked={prefs.enabled}
            />
            Enable model ranking
          </label>
          <p>
            This month · {info.usage?.calls || 0} calls · Estimated USD{" "}
            {Number(info.usage?.cost || 0).toFixed(4)} ·{" "}
            {info.usage?.unpriced || 0} unpriced
          </p>
          <button className="primary" disabled={busy}>
            Save settings
          </button>
        </form>
      )}
      {modal && (
        <Dialog title={modal} close={close}>
          {[
            "New entry",
            "Edit entry",
            "New service",
            "Review proposal",
          ].includes(modal) && (
            <Editor
              entry={entry}
              info={info}
              section={sec}
              save={editEntry}
              busy={busy}
            />
          )}
          {modal === "Details" && (
            <>
              <h3>{entry.title}</h3>
              <Facts r={entry} />
              {entry.section === "Services" && (
                <>
                  <small>Service ID · {entry.id}</small>
                  {entry.related?.length > 0 && (
                    <p>Related · {entry.related.map(serviceName).join(", ")}</p>
                  )}
                </>
              )}
              {entry.source_id && !info.demo && (
                <a href={"/api/profile/source/" + entry.source_id}>
                  Download source
                </a>
              )}
            </>
          )}
          {modal === "History" &&
            entry.history.map((x: R, i: number) => (
              <details key={i}>
                <summary>
                  v{x.current_value.version} · {x.actor} · {stamp(x.at)}
                </summary>
                <p>{x.reason}</p>
                <b>{x.current_value.title}</b>
                <Facts r={x.current_value} />
                {x.previous && (
                  <>
                    <b>Previously · {x.previous.title}</b>
                    <Facts r={x.previous} />
                  </>
                )}
              </details>
            ))}
          {["Import source", "Add field", "Change service"].includes(modal) && (
            <form onSubmit={submit}>
              {modal === "Import source" && (
                <>
                  <p>
                    Import one public page or a PDF, DOCX or PPTX file up to 8
                    MiB.
                  </p>
                  <label>
                    Public website URL
                    <input
                      disabled={!!file}
                      type="url"
                      name="url"
                      placeholder="https://"
                    />
                  </label>
                  <label>
                    Document
                    <input
                      type="file"
                      accept=".pdf,.docx,.pptx"
                      onChange={(e) => upload(e.target.files?.[0])}
                    />
                  </label>
                </>
              )}
              {modal === "Add field" && (
                <>
                  <p>Enter an existing section or create a new one.</p>
                  <label>
                    Section name
                    <input
                      name="section"
                      required
                      list="pfSections"
                      defaultValue={sec}
                    />
                  </label>
                  <datalist id="pfSections">
                    {all.map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </datalist>
                  <label>
                    Field name
                    <input name="field" required />
                  </label>
                </>
              )}
              {modal === "Change service" && (
                <>
                  <label>
                    Service
                    <select required name="service" defaultValue="">
                      <option value="">Choose a service</option>
                      {services
                        .filter((x) => x.active)
                        .map((x) => (
                          <option key={x.id} value={x.id}>
                            {x.title}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Reason
                    <textarea required name="reason" />
                  </label>
                  <small>
                    This will suggest a trigger map edit to a Manager.
                  </small>
                </>
              )}
              <div className="endRow">
                <button className="primary" disabled={busy}>
                  {modal === "Import source"
                    ? "Extract proposals"
                    : modal === "Add field"
                      ? "Save field"
                      : "Save override"}
                </button>
              </div>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
        </Dialog>
      )}
    </div>
  );
}
