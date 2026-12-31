"use client";
import { useState, useEffect, FormEvent, ReactNode } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Upload,
  Download,
  Search,
  RefreshCw,
  FolderKanban,
  Users,
  ScanSearch,
  History,
  Settings2,
  X,
  ChevronRight,
} from "lucide-react";
type R = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
const permissions = ["Name the client", "Anonymise", "Do not reference"];
const fields: Record<string, string> = {
  industry: "Industry",
  sub_industry: "Sub-industry",
  geography: "Geography covered",
  keywords: "Topic keywords",
  service_id: "Catalogue service",
};
const titles = {
  projects: "Projects",
  clients: "Clients",
  match: "Test match",
  recent: "Recent signals",
  settings: "Settings",
};
const icons = {
  projects: FolderKanban,
  clients: Users,
  match: ScanSearch,
  recent: History,
  settings: Settings2,
};
type Tab = keyof typeof titles;
const file64 = (file: File) =>
  new Promise<string>((resolve, reject) => {
    if (file.size > 8388608) return reject(Error("Choose a file under 8 MiB."));
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1]);
    r.onerror = () => reject(Error("Cannot read file."));
    r.readAsDataURL(file);
  });
function Permission({ value }: { value?: string }) {
  return (
    <label>
      {value ? "Naming permission" : "Default naming permission"}
      <select name="permission" required defaultValue={value || ""}>
        <option value="">Choose permission</option>
        {permissions.map((v) => (
          <option key={v}>{v}</option>
        ))}
      </select>
    </label>
  );
}
function Badge({ text }: { text: string }) {
  return (
    <span
      className={
        "kcBadge " +
        (text === "Anonymise"
          ? "Manual"
          : text === "Name the client"
            ? "Active"
            : "")
      }
    >
      {text}
    </span>
  );
}
function Modal({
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
      aria-label={title}
      onCancel={close}
      ref={(el) => {
        if (el && !el.open) el.showModal();
      }}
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
function Matches({ rows }: { rows: R[] }) {
  return (
    <div className="prResults">
      {rows.length === 0 ? (
        <p>No projects are eligible for reference.</p>
      ) : (
        rows.map((x, i) => (
          <section key={x.id}>
            <div>
              <b>
                {i + 1}. {x.title}
              </b>
              <p>
                {x.label}
                {x.year ? " · " + x.year : ""}
              </p>
              <Badge text={x.permission} />
            </div>
            <div>
              <strong>{x.score}%</strong>
              <progress max={100} value={x.score} />
            </div>
          </section>
        ))
      )}
    </div>
  );
}
export default function Projects({
  api,
  user,
  notify,
}: {
  api: API;
  user: R;
  notify: (v: string) => void;
}) {
  const [tab, to] = useState<Tab>("projects"),
    [data, set] = useState<R>(),
    [version, tick] = useState(0),
    [q, search] = useState(""),
    [offset, move] = useState(0),
    [modal, show] = useState(""),
    [item, pick] = useState<R>({}),
    [preview, review] = useState<R>(),
    [payload, keep] = useState<R>(),
    [file, choose] = useState<File>(),
    [paste, fill] = useState(""),
    [matches, results] = useState<R[]>(),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  const editor = user.role !== "Executive",
    admin = user.role === "Admin";
  const refresh = () => tick((v) => v + 1);
  useEffect(() => {
    let live = true;
    const load = () =>
      api(
        "projects?" +
          new URLSearchParams({
            tab: tab === "settings" || tab === "match" ? "projects" : tab,
            q,
            offset: String(offset),
          }),
      )
        .then((r) => {
          if (live) set(r);
        })
        .catch((e) => {
          if (live) fail(e.message);
        });
    const timeout = setTimeout(load, 150),
      timer = setInterval(load, 7000);
    return () => {
      live = false;
      clearTimeout(timeout);
      clearInterval(timer);
    };
  }, [tab, version, q, offset]);
  function go(t: Tab) {
    to(t);
    search("");
    move(0);
    set(undefined);
    results(undefined);
    fail("");
    refresh();
  }
  function close() {
    show("");
    fail("");
    pick({});
    review(undefined);
    choose(undefined);
    keep(undefined);
    fill("");
  }
  function open(name: string, r: R = {}) {
    show(name);
    pick(r);
    fail("");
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
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      d = Object.fromEntries(f) as R;
    run(async () => {
      if (modal === "Import projects") {
        if (!preview) {
          const request = {
            default: d.permission,
            ...(file
              ? { filename: file.name, content: await file64(file) }
              : { text: paste }),
          };
          keep(request);
          review(await api("projects/import", request));
          return;
        }
        const r = await api("projects/import", { ...payload, commit: true });
        close();
        go("projects");
        notify(r.ready + " imported · " + r.skipped + " skipped");
        return;
      }
      if (modal === "Review project") {
        const attrs = Object.fromEntries(
          Object.keys(fields).map((k) => [k, d[k]?.trim() || null]),
        );
        await api(
          "projects/" + item.id,
          {
            ...attrs,
            version: item.version,
            permission: d.permission,
            confirm: f.getAll("confirm"),
          },
          "PATCH",
        );
        close();
        notify("Project updated");
        refresh();
        return;
      }
      if (tab === "match") {
        results(await api("projects/match", { text: d.text }));
        return;
      }
      if (tab === "settings") {
        const r = await api("projects/settings", {
          provider: d.provider,
          days: +d.days,
          enabled: !!d.enabled,
          model: d.model || null,
          input_rate: d.input_rate || null,
          output_rate: d.output_rate || null,
        });
        notify(r.message);
        refresh();
      }
    });
  }
  const rows: R[] = data?.rows || [],
    stats = data?.stats || {},
    cfg = data?.settings;
  const columns =
    tab === "clients"
      ? ["Client", "Country", "Projects", "Latest year"]
      : tab === "recent"
        ? ["Signal", "Company", "Closest eligible project", ""]
        : editor
          ? ["Project", "Client", "Permission", "Enrichment", ""]
          : ["Project", "Reference", "Permission"];
  function cells(x: R) {
    if (tab === "clients")
      return (
        <>
          <td>
            <b>{x.name}</b>
            <small className="prClient">
              Already a client · No cold outreach
            </small>
          </td>
          <td>{x.country}</td>
          <td>{x.projects}</td>
          <td>{x.latest || "Unknown"}</td>
        </>
      );
    if (tab === "recent")
      return (
        <>
          <td>
            <button
              className="kcName"
              onClick={() => open("Signal matches", x)}
            >
              {x.headline}
            </button>
            <small>{x.event_date}</small>
          </td>
          <td>
            {x.company}
            {x.already_client && (
              <small className="prClient">
                Already a client · No cold outreach
              </small>
            )}
          </td>
          <td>
            {x.matches[0]?.title || "No reference"}
            <small>
              {x.matches.length ? x.matches[0].score + "% similarity" : ""}
            </small>
          </td>
          <td>
            <button onClick={() => open("Signal matches", x)}>View</button>
          </td>
        </>
      );
    if (!editor)
      return (
        <>
          <td>{x.title}</td>
          <td>{x.label}</td>
          <td>
            <Badge text={x.permission} />
          </td>
        </>
      );
    return (
      <>
        <td>
          <button className="kcName" onClick={() => open("Review project", x)}>
            {x.title}
          </button>
          <small>
            {x.year || "Year unknown"} ·{" "}
            {x.service || x.service_type || "No service linked"}
          </small>
        </td>
        <td>
          {x.client}
          <small>{x.country}</small>
        </td>
        <td>
          <Badge text={x.permission} />
        </td>
        <td>
          {x.state}
          <small>
            {x.inferred.length
              ? x.inferred.length + " inferred fields"
              : x.issue || ""}
          </small>
        </td>
        <td>
          <button
            aria-label={"Review " + x.title}
            onClick={() => open("Review project", x)}
          >
            <ChevronRight size={18} />
          </button>
        </td>
      </>
    );
  }
  return (
    <div className="master kc pf projects">
      <div className="tabs">
        {(Object.keys(titles) as Tab[]).map((t) => {
          const Icon = icons[t];
          return (t === "settings" && !admin) ||
            (t === "clients" && !editor) ? null : (
            <button key={t} aria-pressed={tab === t} onClick={() => go(t)}>
              <Icon size={16} />
              {titles[t]}
            </button>
          );
        })}
      </div>
      {error && !modal && <p role="alert">{error}</p>}
      {(tab === "projects" || tab === "clients" || tab === "recent") && (
        <>
          {editor && (
            <div className="pfMetrics">
              {[
                ["Completed projects", stats.total],
                ["Clients", stats.clients],
                ["Eligible references", stats.usable],
                ["Enrichment queue", stats.queued],
              ].map(([k, n]) => (
                <div key={k}>
                  <small>{k}</small>
                  <strong>{n ?? "—"}</strong>
                </div>
              ))}
            </div>
          )}
          {tab === "recent" && (
            <p>
              Signals from the past {data?.days} days, matched against the
              current reference library.
            </p>
          )}
          {tab === "clients" && (
            <p>
              Every imported client is excluded from cold outreach, including
              clients whose projects cannot be cited.
            </p>
          )}
          <div className="tools">
            <div className="field">
              <Search />
              <input
                type="search"
                aria-label="Search records"
                value={q}
                placeholder={"Search " + titles[tab].toLowerCase()}
                onChange={(e) => {
                  search(e.target.value);
                  move(0);
                }}
              />
            </div>
            <button
              aria-label="Refresh"
              className="secondary"
              onClick={refresh}
            >
              <RefreshCw />
            </button>
            {tab === "projects" && editor && (
              <button
                className="primary"
                onClick={() => open("Import projects")}
              >
                <Upload />
                Import projects
              </button>
            )}
          </div>
          {!data ? (
            <p>Loading…</p>
          ) : rows.length === 0 ? (
            <div className="panel empty">
              <FolderKanban size={32} />
              <p>
                {q
                  ? "No records match your search."
                  : tab === "projects"
                    ? "No completed projects yet."
                    : tab === "clients"
                      ? "Import projects to fill the client list."
                      : "No recent signals."}
              </p>
            </div>
          ) : (
            <>
              <div className="table">
                <table>
                  <thead>
                    <tr>
                      {columns.map((t) => (
                        <th key={t}>{t}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={x.id}>{cells(x)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="spread pager">
                <small>
                  {offset + 1}–{offset + rows.length} of {data.total}
                </small>
                <div className="endRow">
                  <button
                    aria-label="Previous"
                    onClick={() => move(offset - 25)}
                    disabled={!offset}
                  >
                    <ArrowLeft />
                  </button>
                  <button
                    aria-label="Next"
                    onClick={() => move(offset + 25)}
                    disabled={offset + 25 >= data.total}
                  >
                    <ArrowRight />
                  </button>
                </div>
              </div>
            </>
          )}
        </>
      )}
      {tab === "match" && (
        <div className="pfLayout pfMatch">
          <form onSubmit={submit} className="panel">
            <h2>Test project coverage</h2>
            <label>
              Signal text
              <textarea
                name="text"
                rows={7}
                required
                maxLength={6000}
                placeholder="Paste the event, industry and location"
                onChange={() => results(undefined)}
              />
            </label>
            <button className="primary" disabled={busy}>
              Find projects
            </button>
            <p>
              Similarity measures text overlap. Only permitted references
              appear.
            </p>
          </form>
          <div className="panel">
            <h2>Closest references</h2>
            {matches ? (
              <Matches rows={matches} />
            ) : (
              <p>Run a test to see up to five projects ranked by similarity.</p>
            )}
          </div>
        </div>
      )}
      {tab === "settings" && cfg && (
        <form className="panel narrow" onSubmit={submit}>
          <h2>Matching and enrichment</h2>
          <label>
            Recheck signals from the past (days)
            <input
              type="number"
              name="days"
              min={1}
              max={3650}
              required
              defaultValue={cfg.days}
            />
          </label>
          <div className="formGrid">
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
                  min={0}
                  step="any"
                  defaultValue={cfg[k + "_rate"] ?? ""}
                />
              </label>
            ))}
          </div>
          <label className="check">
            <input
              type="checkbox"
              name="enabled"
              defaultChecked={cfg.enabled}
            />
            Enable enrichment for waiting and new projects
          </label>
          <p>
            Project titles and active service names and IDs go to the selected
            model. Check title confidentiality before enabling. Usage may incur
            charges.
          </p>
          <small>
            {data?.usage.calls} calls this month · Estimated USD{" "}
            {Number(data?.usage.cost).toFixed(4)} · {data?.usage.unpriced}{" "}
            unpriced
          </small>
          <button className="primary" disabled={busy}>
            Save settings
          </button>
        </form>
      )}
      {modal && (
        <Modal title={modal} close={close}>
          {modal === "Signal matches" && (
            <>
              <h3>{item.headline}</h3>
              <Matches rows={item.matches} />
            </>
          )}
          {modal === "Import projects" && (
            <form onSubmit={submit}>
              {!preview ? (
                <>
                  <p>
                    Start with project title, client name and client country.
                    Optional columns are year, service ID or type, and naming
                    permission.
                  </p>
                  <a
                    href="data:text/csv;charset=utf-8,Project%20title%2CClient%20name%2CClient%20country%2CYear%2CService%20type%2CNaming%20permission%0A"
                    download="SignalIQ-projects.csv"
                  >
                    <Download size={16} />
                    CSV template
                  </a>
                  <label>
                    CSV or Excel file
                    <input
                      type="file"
                      accept=".csv,.xlsx"
                      onChange={(e) => choose(e.target.files?.[0])}
                    />
                  </label>
                  <small>
                    First visible Excel sheet · Values only · Up to 2,000 rows
                    and 8 MiB
                  </small>
                  <label>
                    Or paste one project per line
                    <textarea
                      rows={4}
                      required={!file}
                      disabled={!!file}
                      value={paste}
                      onChange={(e) => fill(e.target.value)}
                      placeholder="Project title | Client name | Country"
                    />
                  </label>
                  <Permission />
                  <small>
                    Explicit row permissions take precedence. Choose Do not
                    reference when permission is unknown.
                  </small>
                </>
              ) : (
                <>
                  <h3>
                    {preview.ready} ready · {preview.skipped} skipped
                  </h3>
                  <small>
                    Check the permissions and skipped rows before importing.
                  </small>
                  <div className="prPreview">
                    {preview.rows.map((x: R) => (
                      <div key={x.row}>
                        <small>
                          Row {x.row} · {x.client} {x.country}
                        </small>
                        <b>{x.title || "Missing title"}</b>
                        {x.error ? (
                          <p role="alert">{x.error}</p>
                        ) : (
                          <>
                            <Badge text={x.permission} />
                            <small>{x.service || x.note}</small>
                          </>
                        )}
                      </div>
                    ))}
                  </div>
                </>
              )}
              <div className="endRow">
                <button
                  type="button"
                  onClick={() => {
                    if (preview) {
                      review(undefined);
                      choose(undefined);
                    } else close();
                  }}
                >
                  {preview ? "Back" : "Cancel"}
                </button>
                <button
                  className="primary"
                  disabled={busy || preview?.ready === 0}
                >
                  {preview
                    ? "Import " + preview.ready + " projects"
                    : "Preview rows"}
                </button>
              </div>
            </form>
          )}
          {modal === "Review project" && (
            <form onSubmit={submit}>
              <h3>{item.title}</h3>
              <p>
                {item.client} · {item.country} · {item.year || "Year unknown"}
              </p>
              <small>
                {item.source} · Row {item.source_row} · {item.id}
              </small>
              <Permission value={item.permission} />
              <div className="pfQuote">
                <small>Current citation</small>
                {item.reference ? (
                  <p>
                    {item.reference.title} · {item.reference.label}
                  </p>
                ) : (
                  <p>Excluded from references</p>
                )}
              </div>
              {item.service_type && !item.service && (
                <p>Imported service type · {item.service_type}</p>
              )}
              {Object.entries(fields).map(([k, label]) => (
                <div key={k}>
                  <label>
                    {label}
                    {item.inferred.includes(k) && (
                      <span className="kcBadge Manual">Inferred</span>
                    )}
                    {k === "service_id" ? (
                      <select name={k} defaultValue={item[k] || ""}>
                        <option value="">No linked service</option>
                        {data?.services.map((s: R) => (
                          <option key={s.id} value={s.id}>
                            {s.title}
                            {!s.active ? " · Paused" : ""}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input name={k} defaultValue={item[k] || ""} />
                    )}
                  </label>
                  {item.inferred.includes(k) && (
                    <label className="check">
                      <input type="checkbox" name="confirm" value={k} />
                      Confirm {label.toLowerCase()}
                    </label>
                  )}
                </div>
              ))}
              <small>
                Edits replace inferences. Client country is separate from the
                geography covered by the study.
              </small>
              {item.issue && <p role="alert">{item.issue}</p>}
              <div className="endRow">
                {item.state === "Failed" && (
                  <button
                    type="button"
                    onClick={() =>
                      run(async () => {
                        await api("projects/retry/" + item.id, {});
                        close();
                        refresh();
                      })
                    }
                  >
                    Retry enrichment
                  </button>
                )}
                <button className="primary" disabled={busy}>
                  Save project
                </button>
              </div>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
        </Modal>
      )}
    </div>
  );
}
