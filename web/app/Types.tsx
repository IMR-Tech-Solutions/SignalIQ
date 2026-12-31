"use client";
import { useEffect, useState, FormEvent, ReactNode } from "react";
import {
  Plus,
  X,
  Library,
  History,
  Search,
  RefreshCw,
  SlidersHorizontal,
  ChevronRight,
  Trash2,
} from "lucide-react";
type Row = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
const split = (s: string, sep = /[,\n]/) =>
  Array.from(
    new Set(
      s
        .split(sep)
        .map((x) => x.trim())
        .filter(Boolean),
    ),
  );
const stamp = (d: string) =>
  new Date(d).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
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
      ref={(el) => {
        if (el && !el.open) el.showModal();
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
export function Feedback({ id, api }: { id: string; api: API }) {
  const [message, set] = useState(""),
    [busy, wait] = useState(false);
  return (
    <details className="typeFeedback">
      <summary>Give feedback</summary>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.currentTarget));
          wait(true);
          try {
            set((await api("types/feedback/" + id, data)).message);
          } catch (e) {
            set((e as Error).message);
          } finally {
            wait(false);
          }
        }}
      >
        <label>
          Issue
          <select name="verdict">
            <option>Not a real signal</option>
            <option>Wrong type</option>
          </select>
        </label>
        <label>
          Reason
          <textarea
            required
            maxLength={1500}
            name="reason"
            placeholder="Explain what the classifier should exclude"
          />
        </label>
        <small>
          Use public facts only. This reason will be included in future
          classification prompts.
        </small>
        <button className="primary" disabled={busy}>
          Submit feedback
        </button>
        {message && <p role="status">{message}</p>}
      </form>
    </details>
  );
}
export function Classifier({ api }: { api: API }) {
  const [cfg, set] = useState<Row>(),
    [provider, choose] = useState("OpenAI"),
    [msg, tell] = useState(""),
    [error, fail] = useState("");
  function load() {
    api("types/settings")
      .then((x) => {
        set(x);
        choose(x.provider);
      })
      .catch((e) => fail(e.message));
  }
  useEffect(load, []);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const res = await api(
        "types/settings",
        {
          provider,
          enabled: !!d.enabled,
          model: d.model || null,
          input_rate: d.input_rate || null,
          output_rate: d.output_rate || null,
        },
        "PATCH",
      );
      tell(res.message);
      fail("");
      load();
    } catch (e) {
      fail((e as Error).message);
      tell("");
    }
  }
  return (
    <div className="master kc panel">
      <h2>Signal classification</h2>
      {cfg && (
        <>
          <p>
            {cfg.calls} calls this month · Estimated USD{" "}
            {Number(cfg.spend).toFixed(4)}{" "}
            {cfg.unpriced > 0 && " · " + cfg.unpriced + " unpriced"}
          </p>
          <form onSubmit={save}>
            <div className="formGrid">
              <label>
                Provider
                <select
                  onChange={(e) => choose(e.target.value)}
                  value={provider}
                >
                  <option value="OpenAI">OpenAI compatible</option>
                  <option>Claude</option>
                </select>
              </label>
              <label>
                Model ID
                <input
                  key={provider}
                  name="model"
                  defaultValue={
                    provider === cfg.provider ? cfg.model || "" : ""
                  }
                  placeholder="Exact provider model ID"
                />
              </label>
              {["input", "output"].map((k) => (
                <label key={k}>
                  USD per million {k} tokens
                  <input
                    type="number"
                    key={provider}
                    min={0}
                    step="any"
                    name={k + "_rate"}
                    defaultValue={
                      provider === cfg.provider ? (cfg[k + "_rate"] ?? "") : ""
                    }
                    placeholder="Optional"
                  />
                </label>
              ))}
            </div>
            <p>
              {cfg.available[provider]
                ? "Provider configured in server environment."
                : "Set " +
                  (provider === "Claude"
                    ? "ANTHROPIC_API_KEY"
                    : "OPENAI_API_KEY or a local OPENAI_BASE_URL") +
                  " on the server and restart."}
            </p>
            <label className="check">
              <input
                key={provider + "-" + cfg.enabled}
                type="checkbox"
                name="enabled"
                defaultChecked={provider === cfg.provider && cfg.enabled}
              />
              Enable classification and process waiting items
            </label>
            <p>
              Eligible public text, type definitions and feedback are shared
              with this provider. Usage may incur charges.
            </p>
            <button className="primary">Save classifier</button>
          </form>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      {msg && <p role="status">{msg}</p>}
    </div>
  );
}
const captions: Row = {
  definition: "Definition",
  include: "What counts",
  exclude: "What to exclude",
  keywords: "Keywords and synonyms · comma separated",
  positive: "Positive headlines · one per line",
  negative: "Negative headlines · one per line",
  roles: "Target roles · highest priority first, one per line",
  why: "Why it matters",
};
function Editor({
  r,
  save,
  busy,
}: {
  r: Row;
  save: (data: Row) => void;
  busy: boolean;
}) {
  const d = r.definition || {};
  const [fields, set] = useState<Row[]>(d.fields || []);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
    save({
      type_id: r.type_id || null,
      base: r.version || 0,
      definition: {
        ...data,
        fields,
        freshness: +data.freshness,
        keywords: split(data.keywords),
        positive: split(data.positive, /\n/),
        negative: split(data.negative, /\n/),
        roles: split(data.roles, /\n/),
      },
    });
  }
  return (
    <form onSubmit={submit}>
      <p>
        {r.version
          ? "A new draft keeps previous versions intact."
          : "Save a draft, then test it on stored items before publishing."}
      </p>
      <div className="formGrid">
        <label className="wide">
          Name
          <input
            name="name"
            defaultValue={d.name}
            required
            maxLength={140}
            readOnly={!!r.live}
          />
        </label>
        {Object.keys(captions).map((k) => (
          <label
            key={k}
            className={
              ["definition", "keywords", "why", "roles"].includes(k)
                ? "wide"
                : ""
            }
          >
            {captions[k]}
            <textarea
              name={k}
              required
              rows={2}
              maxLength={2000}
              defaultValue={
                Array.isArray(d[k])
                  ? d[k].join(k === "keywords" ? ", " : "\n")
                  : d[k] || ""
              }
            />
          </label>
        ))}
        <label>
          Freshness in days
          <input
            type="number"
            name="freshness"
            min={1}
            max={36500}
            required
            defaultValue={d.freshness || 90}
          />
        </label>
      </div>
      <div className="spread">
        <h3>Custom fields</h3>
        <button
          type="button"
          className="secondary"
          onClick={() =>
            set([...fields, { name: "", type: "Text", required: false }])
          }
        >
          <Plus />
          Add field
        </button>
      </div>
      {fields.map((f, i) => {
        function change(key: string, value: any) {
          set(fields.map((x, j) => (i === j ? { ...x, [key]: value } : x)));
        }
        return (
          <div key={i} className="typeField">
            <input
              aria-label="Field name"
              value={f.name}
              maxLength={80}
              required
              onChange={(e) => change("name", e.target.value)}
            />
            <select
              aria-label="Field type"
              value={f.type}
              onChange={(e) => change("type", e.target.value)}
            >
              {["Text", "Number", "Date", "Boolean"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            <label className="check">
              <input
                type="checkbox"
                checked={f.required}
                onChange={(e) => change("required", e.target.checked)}
              />
              Required
            </label>
            <button
              type="button"
              aria-label={"Remove field " + (i + 1)}
              onClick={() => set(fields.filter((_, j) => i !== j))}
            >
              <Trash2 size={16} />
            </button>
          </div>
        );
      })}
      <div className="endRow">
        <button className="primary" disabled={busy}>
          Save draft
        </button>
      </div>
    </form>
  );
}
export function Matches({ item }: { item: Row }) {
  return (
    <div className="typeMatches">
      {item.results?.map((m: Row, i: number) => (
        <div className="proof" key={i}>
          <b>
            {m.company} · {m.kind} v{m.type_version}
          </b>
          <p>{m.headline}</p>
          <small>
            {m.event_date} · {m.confidence} confidence{" "}
            {m.action && " · " + m.action}
          </small>
          {Object.entries(m.custom || {}).map(([k, v]) => (
            <small key={k}>
              {k} · {String(v)}
            </small>
          ))}
        </div>
      ))}
      <small>
        {item.state !== "Done"
          ? item.state + " "
          : !item.results?.length
            ? "No match "
            : ""}
        {item.note}
      </small>
    </div>
  );
}
export default function Types({
  api,
  notify,
}: {
  api: API;
  notify: (s: string) => void;
}) {
  const [lib, set] = useState<Row>(),
    [runs, log] = useState<Row[]>([]),
    [tab, go] = useState("Library"),
    [modal, show] = useState(""),
    [r, select] = useState<Row>({}),
    [items, rows] = useState<Row[]>([]),
    [offset, move] = useState(0),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [q, search] = useState(""),
    [filter, status] = useState("");
  function refresh() {
    api("types/library")
      .then(set)
      .catch((e) => fail(e.message));
    api("types/runs")
      .then(log)
      .catch((e) => fail(e.message));
  }
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 10000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (modal !== "Results") return;
    let live = true;
    function load() {
      api("types/run/" + r.id + "?offset=" + offset)
        .then((x) => {
          if (live) rows(x);
        })
        .catch((e) => fail(e.message));
    }
    load();
    const t = setInterval(load, 4000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [modal, r.id, offset]);
  const state = (x: Row) =>
    x.retired && x.published_at
      ? "Retired"
      : !x.published_at
        ? "Draft"
        : "Active";
  const filtered: Row[] = (lib?.types || []).filter(
    (x: Row) =>
      (!filter || state(x) === filter) &&
      [x.name, x.definition.definition, ...x.definition.keywords]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  function open(title: string, x: Row = {}) {
    fail("");
    select(x);
    show(title);
    rows([]);
    move(0);
  }
  function close() {
    open("");
  }
  async function doIt(fn: () => Promise<void>) {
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
  function action(x: Row, cmd: string, days?: number) {
    doIt(async () => {
      const res = await api("types/action/" + x.id, { action: cmd, days });
      refresh();
      if (res.run) {
        go("Runs");
        open("Results", { id: res.run, mode: cmd });
        return;
      }
      notify(res.message);
      if (cmd === "Publish" && x.enabled) open("Backfill", x);
      else close();
    });
  }
  const history = (x: Row) =>
    doIt(async () =>
      open("Version history", {
        ...x,
        ...(await api("types/history/" + x.type_id)),
      }),
    );
  const config = lib?.classifier;
  return (
    <div className="master kc types">
      <div className="tabs">
        <button aria-pressed={tab === "Library"} onClick={() => go("Library")}>
          <Library size={17} />
          Library
        </button>
        <button aria-pressed={tab === "Runs"} onClick={() => go("Runs")}>
          <History size={17} />
          Classification runs
        </button>
      </div>
      {lib && (
        <div className="spread typeInfo">
          <span>
            <SlidersHorizontal size={16} />
            {config.demo
              ? "Offline simulation"
              : config.enabled
                ? config.provider + " · " + config.model
                : "Classification off · Admins can enable it in Settings"}
          </span>
          <span>{lib.items} stored items</span>
        </div>
      )}
      {error && !modal && <p role="alert">{error}</p>}
      {tab === "Library" ? (
        <>
          <div className="tools">
            <span className="field">
              <Search />
              <input
                type="search"
                aria-label="Search types"
                value={q}
                onChange={(e) => search(e.target.value)}
                placeholder="Search names or keywords"
              />
            </span>
            <select
              aria-label="Filter by status"
              value={filter}
              onChange={(e) => status(e.target.value)}
            >
              <option value="">All statuses</option>
              {["Active", "Draft", "Retired"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            <button className="primary" onClick={() => open("New signal type")}>
              <Plus />
              New type
            </button>
          </div>
          {!lib ? (
            <p>Loading…</p>
          ) : !filtered.length ? (
            <p>No matching types.</p>
          ) : (
            <div className="typeList">
              {filtered.map((x) => (
                <section key={x.id}>
                  <div className="spread">
                    <button
                      className="typeTitle"
                      onClick={() => open("Edit signal type", x)}
                    >
                      {x.name}
                      <span>v{x.version}</span>
                    </button>
                    <span className={"kcBadge " + state(x)}>{state(x)}</span>
                  </div>
                  <p>{x.definition.definition}</p>
                  <small>
                    {x.definition.freshness} days ·{" "}
                    {x.definition.keywords.length} keywords ·{" "}
                    {x.definition.fields.length} custom fields · {x.feedback}{" "}
                    feedback{" "}
                    {x.live && !x.retired && x.live !== x.version
                      ? " · v" + x.live + " active"
                      : ""}
                  </small>
                  <div className="spread">
                    <div className="typeActions">
                      <button onClick={() => open("Edit signal type", x)}>
                        Edit
                      </button>
                      <button onClick={() => open("Test", x)}>Test</button>
                      {state(x) !== "Active" ? (
                        <button onClick={() => open("Publish", x)}>
                          Publish
                        </button>
                      ) : (
                        x.enabled && (
                          <button onClick={() => open("Backfill", x)}>
                            Backfill
                          </button>
                        )
                      )}
                      <button onClick={() => history(x)}>
                        History & feedback
                      </button>
                      {!x.retired && (
                        <button onClick={() => open("Retire", x)}>
                          Retire
                        </button>
                      )}
                    </div>
                    {!!x.live && !x.retired && (
                      <label className="check">
                        <input
                          aria-label={"Enable " + x.name}
                          type="checkbox"
                          checked={x.enabled}
                          disabled={busy}
                          onChange={() =>
                            action(x, x.enabled ? "Disable" : "Enable")
                          }
                        />
                        Enabled for IMR
                      </label>
                    )}
                  </div>
                </section>
              ))}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="spread tools">
            <b>Latest 75 runs</b>
            <button className="secondary" onClick={refresh}>
              <RefreshCw />
              Refresh
            </button>
          </div>
          {!runs.length ? (
            <div className="panel empty">
              No runs yet. Test a signal type or read a source to get started.
            </div>
          ) : (
            <div className="table">
              <table>
                <thead>
                  <tr>
                    {[
                      "Run",
                      "Started",
                      "Completed",
                      "Matches",
                      "Status",
                      "",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {runs.map((x) => (
                    <tr key={x.id}>
                      <td>
                        <button
                          className="kcName"
                          onClick={() => open("Results", x)}
                        >
                          {x.mode}
                        </button>
                        <small>
                          {x.versions.length > 1
                            ? x.versions.length + " types"
                            : x.name + " v" + x.version}
                        </small>
                      </td>
                      <td>{stamp(x.created_at)}</td>
                      <td>
                        {x.done} / {x.total}
                      </td>
                      <td>{x.matches}</td>
                      <td>
                        {x.failed
                          ? x.failed + " failed"
                          : x.waiting
                            ? x.waiting + " waiting"
                            : x.queued
                              ? x.queued + " queued"
                              : x.done === x.total
                                ? "Complete"
                                : "Expired"}
                      </td>
                      <td>
                        <button
                          aria-label="View results"
                          onClick={() => open("Results", x)}
                        >
                          <ChevronRight size={18} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      {modal && (
        <Modal title={modal} close={close}>
          {modal.endsWith("signal type") && (
            <Editor
              r={r}
              busy={busy}
              save={(data) =>
                doIt(async () => {
                  const saved = await api("types/draft", data);
                  refresh();
                  go("Library");
                  status("");
                  search("");
                  open("Test", {
                    ...saved,
                    name: saved.definition.name,
                    enabled: r.enabled ?? true,
                  });
                  notify("Draft saved");
                })
              }
            />
          )}
          {["Test", "Publish", "Backfill", "Retire"].includes(modal) && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                action(
                  r,
                  modal,
                  modal === "Backfill"
                    ? Number(new FormData(e.currentTarget).get("days"))
                    : undefined,
                );
              }}
            >
              <h3>
                {r.name} · v{r.version}
              </h3>
              {modal === "Test" && (
                <p>
                  Check the most recent {Math.min(200, lib?.items || 0)} stored
                  items. Test results stay separate from the Signal Repository.
                </p>
              )}
              {modal === "Publish" && (
                <p>
                  Use this version for future reads in enabled workspaces. You
                  can choose whether to rescan older items after publishing.
                </p>
              )}
              {modal === "Backfill" && (
                <>
                  <p>
                    Scan stored items from eligible sources and save fresh
                    matches through duplicate review.
                  </p>
                  <label>
                    Days to look back
                    <input
                      type="number"
                      min={1}
                      max={3650}
                      name="days"
                      required
                      defaultValue={Math.min(3650, r.definition.freshness)}
                    />
                  </label>
                </>
              )}
              {modal === "Retire" && (
                <p>
                  Stop this type across all workspaces. Existing signals and
                  previous versions will remain available.
                </p>
              )}
              {["Backfill", "Test"].includes(modal) && (
                <small>
                  {!config.enabled
                    ? "Eligible items will wait for an admin to enable the classifier."
                    : config.demo
                      ? "Demo uses fictional sample matches."
                      : "Uncached matches may incur provider charges."}
                </small>
              )}
              <div className="endRow">
                <button type="button" onClick={close}>
                  {modal === "Backfill" ? "Skip" : "Cancel"}
                </button>
                <button className="primary" disabled={busy}>
                  {modal === "Test"
                    ? "Run test"
                    : modal === "Backfill"
                      ? "Start backfill"
                      : modal}
                </button>
              </div>
            </form>
          )}
          {modal === "Version history" && (
            <>
              <h3>{r.name}</h3>
              {r.versions.map((x: Row) => (
                <details key={x.id}>
                  <summary>
                    Version {x.version} ·{" "}
                    {x.published_at ? "Published" : "Draft"} ·{" "}
                    {stamp(x.created_at)}
                  </summary>
                  {Object.keys(captions).map((k) => (
                    <p key={k}>
                      <b>{captions[k]}</b>
                      <br />
                      {[].concat(x.definition[k]).join(" · ")}
                    </p>
                  ))}
                  <p>{x.definition.freshness} days</p>
                  {x.definition.fields.map((f: Row) => (
                    <small key={f.name}>
                      {f.name} · {f.type}
                      {f.required ? " · Required" : ""}
                    </small>
                  ))}
                </details>
              ))}
              <h3>Feedback examples</h3>
              {!r.feedback.length && <p>No feedback yet.</p>}
              {r.feedback.map((x: Row) => (
                <div className="proof" key={x.id}>
                  <b>{x.verdict}</b>
                  <p>{x.headline}</p>
                  <small>{x.reason}</small>
                </div>
              ))}
            </>
          )}
          {modal === "Results" && (
            <>
              <p>
                {r.mode} · {items[0]?.total || 0} items
              </p>
              {items.length === 0 && <p>No items in this run.</p>}
              {items.map((x) => (
                <details key={x.id}>
                  <summary>
                    {x.title || x.url} ·{" "}
                    {x.results.length
                      ? x.results.length + " matches"
                      : x.state === "Done"
                        ? "No match"
                        : x.state}
                  </summary>
                  <small>{x.url}</small>
                  <Matches item={x} />
                </details>
              ))}
              <div className="endRow">
                {offset > 0 && (
                  <button onClick={() => move(offset - 200)}>Previous</button>
                )}
                {offset + items.length < items[0]?.total && (
                  <button onClick={() => move(offset + 200)}>Next</button>
                )}
                {items.some((x) => ["Failed", "Waiting"].includes(x.state)) && (
                  <button
                    onClick={() =>
                      doIt(async () => {
                        await api("types/retry/" + r.id, {});
                        refresh();
                        close();
                      })
                    }
                  >
                    Retry
                  </button>
                )}
                <button className="primary" onClick={close}>
                  Done
                </button>
              </div>
            </>
          )}
          {error && <p role="alert">{error}</p>}
        </Modal>
      )}
    </div>
  );
}
