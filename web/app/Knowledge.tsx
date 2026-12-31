"use client";
import { Matches } from "./Types";
import { useEffect, useState, FormEvent, ReactNode } from "react";
import {
  Rss,
  Inbox,
  Files,
  History,
  ClipboardCheck,
  ArrowRight,
  ArrowLeft,
  RefreshCw,
  X,
  Search,
  Upload,
  Link2,
  Plus,
  BookOpen,
  Settings2,
  AlertTriangle,
} from "lucide-react";
type Row = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
type Tab = "sources" | "queue" | "raw" | "log" | "manual";
const tabs = {
  sources: "Sources",
  queue: "Add queue",
  raw: "Raw items",
  log: "Fetch log",
  manual: "Manual checklist",
};
const icons = {
  sources: Rss,
  queue: Inbox,
  raw: Files,
  log: History,
  manual: ClipboardCheck,
};
const columns = {
  sources: ["Source", "Status", "Schedule", "Last success", "Items", ""],
  queue: ["URL", "Action", "Status", "Found", ""],
  raw: ["Item", "Published", "Fetched", "Language", ""],
  log: ["Source", "Fetched", "Method", "HTTP", "Found / New", ""],
  manual: ["Source", "Last checked", "Next check", ""],
};
const cadence: Record<string, string> = {
  "1": "Hourly",
  "6": "Every 6 hours",
  "24": "Daily",
  "168": "Weekly",
};
const states = ["Active", "Failing", "Paused", "Manual only"];
function dateText(v: string) {
  return v
    ? new Date(v).toLocaleString("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
}
function csvURLs(text: string) {
  const lines = text
    .replace(/^\uFEFF/, "")
    .split(/\r?\n/)
    .filter((s) => s.trim());
  const split = (s: string) =>
    (s.match(/(?:"(?:[^"]|"")*"|[^,]*)(?:,|$)/g) || []).map((v) =>
      v.replace(/,$/, "").trim().replace(/^"|"$/g, "").replaceAll('""', '"'),
    );
  const col = split(lines[0] || "").findIndex((v) =>
    /^(url|source url|link)$/i.test(v),
  );
  return lines
    .slice(col >= 0 ? 1 : 0)
    .map((s) => split(s)[Math.max(col, 0)])
    .filter(Boolean)
    .join("\n");
}
const list = (s: string) =>
  Array.from(
    new Set(
      (s || "")
        .split(",")
        .map((v) => v.trim())
        .filter(Boolean),
    ),
  );
function Badge({ value }: { value: string }) {
  return <span className={"kcBadge " + value.split(" ")[0]}>{value}</span>;
}
function Frequency({ hours = 24 }: { hours?: number }) {
  return (
    <label>
      Frequency
      <select name="hours" defaultValue={hours}>
        {Object.entries(cadence).map(([v, label]) => (
          <option value={v} key={v}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}
function Config({
  r,
  groups,
  types,
}: {
  r: Row;
  groups: string[];
  types: string[];
}) {
  return (
    <div className="formGrid">
      <label className="wide">
        Source name
        <input
          required
          name="name"
          maxLength={160}
          defaultValue={r.name || new URL(r.url).hostname}
        />
      </label>
      <Frequency hours={r.hours} />
      <label>
        Priority
        <select name="priority" defaultValue={r.priority || 3}>
          {[5, 4, 3, 2, 1].map((n) => (
            <option key={n} value={n}>
              {n === 5 ? "5 · Highest" : n === 1 ? "1 · Lowest" : n}
            </option>
          ))}
        </select>
      </label>
      <label>
        Group
        <input
          name="group_name"
          defaultValue={r.group_name || ""}
          list="kc-groups"
          placeholder="Choose or create"
        />
      </label>
      <datalist id="kc-groups">
        {groups.map((s) => (
          <option key={s}>{s}</option>
        ))}
      </datalist>
      {["tags", "industries", "geographies"].map((k) => (
        <label key={k}>
          {k[0].toUpperCase() + k.slice(1)}
          <input
            name={k}
            defaultValue={r[k]?.join(", ")}
            placeholder="Comma separated"
          />
        </label>
      ))}
      <details className="wide">
        <summary>
          Signal types ·{" "}
          {r.signal_types?.length ? "Selected types" : "All active by default"}
        </summary>
        <small>
          Leave all boxes clear to include all current and future active types.
        </small>
        {Array.from(new Set<string>([...types, ...(r.signal_types || [])])).map(
          (name) => (
            <label key={name} className="check">
              <input
                type="checkbox"
                name="signal_types"
                value={name}
                defaultChecked={r.signal_types?.includes(name)}
              />
              {name}
              {!types.includes(name) && " (inactive)"}
            </label>
          ),
        )}
      </details>
      <label className="check wide">
        <input name="partner" type="checkbox" defaultChecked={r.partner} />
        Use for partner discovery
      </label>
    </div>
  );
}
function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  return (
    <dialog
      className="masterModal"
      aria-label={title}
      ref={(n) => {
        if (n && !n.open) n.showModal();
      }}
      onCancel={close}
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
function Alerts({ api }: { api: API }) {
  const [notices, set] = useState<Row[]>([]);
  useEffect(() => {
    let live = true;
    const load = () =>
      api("knowledge/notices")
        .then((r) => {
          if (live) set(r);
        })
        .catch(() => {});
    load();
    const timer = setInterval(load, 60000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);
  return (
    <>
      {notices.map((n) => (
        <div className="kcAlert" key={n.id}>
          <AlertTriangle size={18} />
          {n.message}
          <button
            aria-label="Dismiss alert"
            onClick={() =>
              api("knowledge/notices/" + n.id, {}).then(() =>
                set(notices.filter((x) => x.id !== n.id)),
              )
            }
          >
            <X size={18} />
          </button>
        </div>
      ))}
    </>
  );
}
export { Alerts };
export default function Knowledge({
  api,
  notify,
}: {
  api: API;
  notify: (s: string) => void;
}) {
  const [tab, tabTo] = useState<Tab>("sources"),
    [q, search] = useState(""),
    [status, filter] = useState(""),
    [offset, move] = useState(0),
    [stats, setStats] = useState<Row>({}),
    [result, set] = useState<Row>(),
    [selected, pick] = useState<string[]>([]),
    [modal, show] = useState(""),
    [r, record] = useState<Row>({}),
    [url, write] = useState(""),
    [batch, paste] = useState(""),
    [issues, reject] = useState<Row[]>([]),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [version, tick] = useState(0);
  const refresh = () => tick((x) => x + 1);
  const rows: Row[] = result?.rows || [];
  const call: API = (path, data, method) =>
    api("knowledge/" + path, data, method);
  useEffect(() => {
    let live = true;
    const params = new URLSearchParams({ q, status, offset: String(offset) });
    const load = async () => {
      try {
        const [info, page] = await Promise.all([
          call("summary"),
          call("list/" + tab + "?" + params),
        ]);
        if (live) {
          setStats(info);
          set(page);
        }
      } catch (e) {
        if (live) fail((e as Error).message);
      }
    };
    const timeout = setTimeout(load, 180),
      timer = setInterval(load, stats.pending ? 3500 : 30000);
    return () => {
      live = false;
      clearTimeout(timeout);
      clearInterval(timer);
    };
  }, [tab, q, status, offset, version, !!stats.pending]);
  function go(t: Tab, s = "") {
    tabTo(t);
    filter(s);
    search("");
    move(0);
    pick([]);
    set(undefined);
    fail("");
    refresh();
  }
  function close() {
    show("");
    record({});
    fail("");
  }
  function open(name: string, row: Row = {}) {
    fail("");
    record(row);
    show(name);
  }
  async function perform(fn: () => Promise<void>) {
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
  async function add(input: string, once = false) {
    const urls = input
      .trim()
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (!urls.length || urls.length > 500)
      throw Error("Enter between 1 and 500 URLs.");
    const { results } = await call("intake", { urls, once });
    const bad = results.filter((x: Row) => x.error);
    reject(bad);
    close();
    paste("");
    write("");
    go("queue");
    notify(
      results.length - bad.length + " queued · " + bad.length + " skipped",
    );
  }
  async function inspect(name: string, row: Row, path: string) {
    await perform(async () =>
      open(name, { ...row, ...(await call(path + "/" + row.id)) }),
    );
  }
  async function update(
    path: string,
    data: Row,
    method = "POST",
    target?: Tab,
  ) {
    const answer = await call(path, data, method);
    close();
    pick([]);
    notify(answer.message || "Saved");
    if (target) go(target);
    else refresh();
  }
  const bulk = (action: string, ids: string[] = selected, options: Row = {}) =>
    update("bulk", { action, ids, ...options });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const chosen = new FormData(e.currentTarget).getAll("signal_types");
    const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
    perform(async () => {
      if (modal === "Bulk add") return add(batch);
      if (modal === "Read once") return add(data.url, true);
      if (modal === "Raw item retention")
        return update("retention", { days: +data.days }, "PATCH");
      if (modal === "Retag")
        return bulk("Retag", selected, { tags: list(data.tags) });
      if (modal === "Frequency")
        return bulk("Frequency", selected, { hours: +data.hours });
      if (modal === "Paste text")
        return update(
          "manual/" + r.id,
          Object.fromEntries(Object.entries(data).filter(([, v]) => v)),
        );
      const config = {
        ...data,
        tags: list(data.tags),
        geographies: list(data.geographies),
        industries: list(data.industries),
        signal_types: chosen,
        partner: !!data.partner,
        group_name: data.group_name || null,
        hours: +data.hours,
        priority: +data.priority,
      };
      if (modal === "Review source")
        return update("confirm/" + r.id, config, "POST", "sources");
      return update("source/" + r.id, config, "PATCH");
    });
  }
  const actions: Record<string, string> = {
    "Read once": "Read page",
    "Bulk add": "Test URLs",
    "Review source": "Confirm source",
    "Edit source": "Save changes",
    "Paste text": "Store item",
    Retag: "Replace tags",
    Frequency: "Apply frequency",
    "Raw item retention": "Save retention",
  };
  const empty = {
    sources: "No sources found. Test a URL above to add one.",
    queue: "No matching reads. Paste a URL to start a test fetch.",
    manual: "No sources require manual reading.",
    raw: "No raw items match this search.",
    log: "No fetches match this search.",
  };
  function cells(x: Row) {
    if (tab === "sources")
      return (
        <>
          <td>
            <button className="kcName" onClick={() => open("Edit source", x)}>
              {x.name}
            </button>
            <small>
              {x.kind} · {x.group_name || new URL(x.url).hostname}
            </small>
            {x.tags.length > 0 && <small>{x.tags.join(" · ")}</small>}
          </td>
          <td>
            <Badge value={x.status} />
            {x.failures > 0 && <small>{x.failures} failed</small>}
          </td>
          <td>
            {x.status === "Manual only" ? "Manual" : cadence[x.hours]}
            <small>Priority {x.priority}</small>
          </td>
          <td>{dateText(x.last_success)}</td>
          <td>{x.item_count}</td>
          <td>
            {x.status === "Manual only" ? (
              <button onClick={() => open("Paste text", x)}>Paste text</button>
            ) : (
              <button
                disabled={busy}
                onClick={() => perform(() => bulk("Fetch now", [x.id]))}
              >
                Fetch now
              </button>
            )}
          </td>
        </>
      );
    if (tab === "queue")
      return (
        <>
          <td>
            <b>{x.url}</b>
            <small>{x.problem || x.kind || dateText(x.created_at)}</small>
          </td>
          <td>{x.purpose}</td>
          <td>
            <Badge value={x.status} />
          </td>
          <td>{x.found ?? "—"}</td>
          <td>
            {["Ready", "Manual only"].includes(x.status) &&
            x.purpose === "Preview" ? (
              <button onClick={() => inspect("Review source", x, "preview")}>
                Review
              </button>
            ) : x.status === "Failed" ? (
              <button
                onClick={() => perform(() => add(x.url, x.purpose === "Once"))}
              >
                Retry
              </button>
            ) : x.status === "Complete" ? (
              <button onClick={() => go("raw")}>View items</button>
            ) : null}
          </td>
        </>
      );
    if (tab === "manual")
      return (
        <>
          <td>
            <b>{x.name}</b>
            <small>{x.last_error || x.url}</small>
          </td>
          <td>{dateText(x.last_manual)}</td>
          <td>
            <Badge value={x.due ? "Due" : "Checked"} />
          </td>
          <td>
            <button onClick={() => open("Paste text", x)}>Paste text</button>
          </td>
        </>
      );
    if (tab === "raw")
      return (
        <>
          <td>
            <button
              className="kcName"
              onClick={() => inspect("Raw item", x, "raw")}
            >
              {x.title || "Untitled item"}
            </button>
            <small>{x.excerpt}</small>
          </td>
          <td>{x.published || "Unknown"}</td>
          <td>{dateText(x.fetched_at)}</td>
          <td>{x.language || "Unknown"}</td>
          <td>
            <button onClick={() => inspect("Raw item", x, "raw")}>Read</button>
          </td>
        </>
      );
    return (
      <>
        <td>
          <b>{x.url}</b>
          <small>{x.error || x.purpose}</small>
        </td>
        <td>{dateText(x.at)}</td>
        <td>{x.method}</td>
        <td>{x.http_status || "—"}</td>
        <td>
          {x.found} / {x.added}
        </td>
        <td>
          <button onClick={() => inspect("Fetch details", x, "log")}>
            Details
          </button>
        </td>
      </>
    );
  }
  return (
    <div className="master kc">
      <div className="kcSummary">
        {["Active", "Failing", "Paused", "Manual only", "Items today"].map(
          (s, i) => (
            <button
              key={s}
              onClick={() => (i === 4 ? go("raw") : go("sources", s))}
            >
              <span>{s}</span>
              <b>
                {stats[["active", "failing", "paused", "manual", "today"][i]] ??
                  "—"}
              </b>
            </button>
          ),
        )}
      </div>
      {!!(stats.signals_today?.length || stats.merges_today) && (
        <div className="typeInfo">
          Today ·{" "}
          {stats.signals_today
            ?.map((x: Row) => x.kind + " " + x.count)
            .join(" · ")}{" "}
          · {stats.merges_today} merged
        </div>
      )}
      <form
        className="tools kcAdd"
        onSubmit={(e) => {
          e.preventDefault();
          perform(() => add(url));
        }}
      >
        <span className="field">
          <Link2 size={18} />
          <input
            aria-label="Source URL"
            type="url"
            required
            placeholder="Paste a public source URL"
            value={url}
            onChange={(e) => write(e.target.value)}
          />
        </span>
        <button className="primary" disabled={busy}>
          <Plus />
          Test URL
        </button>
        <button
          className="secondary"
          type="button"
          onClick={() => open("Bulk add")}
        >
          <Upload />
          Bulk add
        </button>
        <button
          className="secondary"
          type="button"
          onClick={() => open("Read once")}
        >
          <BookOpen />
          Read once
        </button>
      </form>
      <div className="tabs">
        {(Object.keys(tabs) as Tab[]).map((t) => {
          const Icon = icons[t];
          const n =
            t === "queue"
              ? stats.ready + stats.pending
              : t === "manual"
                ? stats.due
                : 0;
          return (
            <button key={t} aria-pressed={tab === t} onClick={() => go(t)}>
              <Icon size={16} />
              {tabs[t]}
              {!!n && <span>{n}</span>}
            </button>
          );
        })}
      </div>
      {tab === "queue" && (
        <>
          <p>
            Test results are held for 24 hours. Review a source to start its
            schedule.
          </p>
          {!!issues.length && (
            <details className="kcAlert">
              <summary>{issues.length} skipped URLs</summary>
              {issues.map((x, i) => (
                <p key={i}>
                  {x.url} · {x.error}
                </p>
              ))}
            </details>
          )}
        </>
      )}
      {tab === "manual" && (
        <p>
          Check these sources weekly. Paste only material you have permission to
          use.
        </p>
      )}
      {tab === "raw" && (
        <p>
          Stored for {stats.retention} days. Classification results appear under
          Signal types.
        </p>
      )}
      <div className="tools">
        <span className="field">
          <Search />
          <input
            type="search"
            aria-label="Search Knowledge Centre"
            placeholder={
              tab === "sources"
                ? "Search name, URL, group or tag"
                : "Search " + tabs[tab].toLowerCase()
            }
            value={q}
            onChange={(e) => {
              search(e.target.value);
              move(0);
              pick([]);
            }}
          />
        </span>
        {["sources", "queue"].includes(tab) && (
          <select
            aria-label="Status"
            value={status}
            onChange={(e) => {
              filter(e.target.value);
              move(0);
              pick([]);
            }}
          >
            <option value="">All statuses</option>
            {(tab === "sources"
              ? states
              : [
                  "Ready",
                  "Queued",
                  "Reading",
                  "Failed",
                  "Manual only",
                  "Saved",
                  "Complete",
                  "Expired",
                  "Cancelled",
                ]
            ).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        )}
        {tab === "raw" && (
          <button
            className="secondary"
            onClick={() => open("Raw item retention")}
          >
            <Settings2 />
            Retention
          </button>
        )}
        <button aria-label="Refresh" className="secondary" onClick={refresh}>
          <RefreshCw />
        </button>
      </div>
      {tab === "sources" && !!selected.length && (
        <div className="tools kcBulk">
          <b>{selected.length} selected</b>
          {["Pause", "Resume", "Retag", "Frequency", "Fetch now"].map((a) => (
            <button
              key={a}
              disabled={busy}
              onClick={() =>
                ["Frequency", "Retag"].includes(a)
                  ? open(a)
                  : perform(() => bulk(a))
              }
            >
              {a}
            </button>
          ))}
        </div>
      )}
      {error && !modal && <p role="alert">{error}</p>}
      {!result ? (
        <p>Loading…</p>
      ) : !rows.length ? (
        <div className="panel empty">
          <Rss size={32} />
          <p>{empty[tab]}</p>
        </div>
      ) : (
        <>
          <div className="table">
            <table>
              <thead>
                <tr>
                  {tab === "sources" && (
                    <th>
                      <input
                        aria-label="Select page"
                        type="checkbox"
                        checked={rows.every((x) => selected.includes(x.id))}
                        onChange={(e) =>
                          pick(e.target.checked ? rows.map((x) => x.id) : [])
                        }
                      />
                    </th>
                  )}
                  {columns[tab].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((x) => (
                  <tr key={x.id}>
                    {tab === "sources" && (
                      <td>
                        <input
                          type="checkbox"
                          aria-label={"Select " + x.name}
                          checked={selected.includes(x.id)}
                          onChange={(e) =>
                            pick(
                              e.target.checked
                                ? [...selected, x.id]
                                : selected.filter((v) => v !== x.id),
                            )
                          }
                        />
                      </td>
                    )}
                    {cells(x)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="spread pager">
            <small>
              {offset + 1}–{offset + rows.length} of {result.total}
            </small>
            <div className="endRow">
              <button
                aria-label="Previous"
                disabled={!offset}
                onClick={() => {
                  move(offset - 30);
                  pick([]);
                }}
              >
                <ArrowLeft />
              </button>
              <button
                aria-label="Next"
                disabled={offset + 30 >= result.total}
                onClick={() => {
                  move(offset + 30);
                  pick([]);
                }}
              >
                <ArrowRight />
              </button>
            </div>
          </div>
        </>
      )}
      {modal && (
        <Modal title={modal} close={close}>
          <form onSubmit={submit}>
            {r.url && modal !== "Raw item" && <p>{r.url}</p>}
            {modal === "Bulk add" && (
              <>
                <label>
                  CSV with a URL column
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (file) paste(csvURLs(await file.text()));
                    }}
                  />
                </label>
                <label>
                  URLs · one per line
                  <textarea
                    required
                    rows={8}
                    value={batch}
                    onChange={(e) => paste(e.target.value)}
                  />
                </label>
                <small>Up to 500 URLs per batch.</small>
              </>
            )}
            {modal === "Read once" && (
              <>
                <p>
                  Store the public items once without adding a recurring source.
                </p>
                <label>
                  URL
                  <input type="url" name="url" required defaultValue={url} />
                </label>
              </>
            )}
            {modal === "Retag" && (
              <label>
                Replacement tags, separated by commas
                <input name="tags" placeholder="Leave blank to clear tags" />
              </label>
            )}
            {modal === "Frequency" && <Frequency />}
            {modal === "Raw item retention" && (
              <>
                <p>
                  Shortening this period removes older raw items at the next
                  hourly cleanup.
                </p>
                <label>
                  Days to keep
                  <input
                    type="number"
                    required
                    name="days"
                    min={1}
                    max={3650}
                    defaultValue={stats.retention}
                  />
                </label>
              </>
            )}
            {modal === "Review source" && (
              <>
                <div className="spread">
                  <Badge value={r.status} />
                  <b>
                    {r.kind} · {r.found} items
                  </b>
                </div>
                {r.problem && <p className="kcAlert">{r.problem}</p>}
                {(r.offers || []).length > 0 && (
                  <details>
                    <summary>Suggested sources</summary>
                    {r.offers.map((s: string) => (
                      <button
                        type="button"
                        key={s}
                        className="kcSuggestion"
                        onClick={() => perform(() => add(s))}
                      >
                        Test {s}
                      </button>
                    ))}
                  </details>
                )}
                {r.items?.length > 0 && (
                  <>
                    <h3>Newest items</h3>
                    {r.items.map((x: Row, i: number) => (
                      <details key={i}>
                        <summary>{x.title || x.url}</summary>
                        <small>
                          {x.url} · {x.published || "Date unknown"}
                        </small>
                        <p>{x.body}</p>
                        {r.signals?.[i] && <Matches item={r.signals[i]} />}
                      </details>
                    ))}
                    <small>
                      Preview uses all active types. Reopen to refresh pending
                      matches.
                    </small>
                  </>
                )}
                {r.status === "Manual only" && (
                  <small>
                    Confirm to include this source on the weekly checklist. It
                    will not be fetched automatically.
                  </small>
                )}
              </>
            )}
            {modal === "Edit source" && (
              <>
                <Badge value={r.status} />
                <small>
                  Next scheduled fetch ·{" "}
                  {["Active", "Failing"].includes(r.status)
                    ? dateText(r.next_fetch)
                    : "None"}
                </small>
                {r.last_error && <p className="kcAlert">{r.last_error}</p>}
              </>
            )}
            {["Edit source", "Review source"].includes(modal) && (
              <Config
                r={r}
                groups={stats.groups || []}
                types={stats.types || []}
              />
            )}
            {modal === "Paste text" && (
              <div className="formGrid">
                <label className="wide">
                  Item title
                  <input name="title" required />
                </label>
                <label>
                  Publication date
                  <input type="date" name="published" />
                </label>
                <label>
                  Language
                  <input name="language" />
                </label>
                <label className="wide">
                  Public text
                  <textarea name="body" rows={10} required />
                </label>
              </div>
            )}
            {modal === "Raw item" && (
              <>
                <h3>{r.title}</h3>
                {r.origins.map((s: Row, i: number) => (
                  <a key={i} href={s.url} target="_blank" rel="noreferrer">
                    {s.name || "One-off"} · {s.url}
                  </a>
                ))}
                <small>
                  Published {r.published || "Unknown"} · Fetched{" "}
                  {dateText(r.fetched_at)} · {r.language || "Language unknown"}
                </small>
                <p className="kcText">{r.body}</p>
                <small>SHA-256 · {r.content_hash}</small>
              </>
            )}
            {modal === "Fetch details" && (
              <>
                <p>
                  {dateText(r.at)} · {r.method} · {r.found} found · {r.added}{" "}
                  new
                </p>
                {r.error && <p role="alert">{r.error}</p>}
                {r.requests.map((x: Row, i: number) => (
                  <p key={i}>
                    {x.status || x.error || "No response"} · {x.url}
                  </p>
                ))}
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <div className="endRow">
              {modal === "Review source" && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => perform(() => update("discard/" + r.id, {}))}
                >
                  Discard
                </button>
              )}
              <button type="button" onClick={close}>
                {actions[modal] ? "Cancel" : "Close"}
              </button>
              {actions[modal] && (
                <button className="primary" disabled={busy}>
                  {actions[modal]}
                </button>
              )}
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
