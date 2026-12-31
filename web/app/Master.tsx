"use client";
import { Feedback } from "./Types";
import { useEffect, useState, ReactNode, FormEvent } from "react";
import {
  ArrowRight,
  ArrowLeft,
  Download,
  SlidersHorizontal,
  Plus,
  X,
  Search,
  Bookmark,
  Building2,
  Users,
  Activity,
  CopyCheck,
  Settings2,
  ExternalLink,
  Database,
} from "lucide-react";

type Row = Record<string, any>;
type Filters = Record<string, string>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
type Tab = "companies" | "contacts" | "signals" | "reviews" | "rules";
type Meta = {
  companies: Row[];
  kinds: Row[];
  providers: Row[];
  policy: Row;
  pending: number;
  segments: Row[];
};
type Action = (path: string, data: Row, method?: string) => Promise<void>;
const names = {
  companies: "Companies",
  contacts: "Contacts",
  signals: "Signals",
  reviews: "Review",
  rules: "Rules",
};
const single = {
  companies: "company",
  contacts: "contact",
  signals: "signal",
  reviews: "review",
  rules: "rule",
};
const icons = {
  companies: Building2,
  contacts: Users,
  signals: Activity,
  reviews: CopyCheck,
  rules: Settings2,
};
const labels: Filters = {
  region: "State or province",
  linkedin: "LinkedIn URL",
  legal_name: "Legal name",
  size_band: "Size band",
  company_id: "Company",
  parent_id: "Parent company",
  source: "Source or record reference",
  kind: "Signal type",
  provider_confidence: "Provider confidence (%)",
  found: "Date found",
  verified: "Date checked",
  status: "Verification status",
  verifier: "Verifier or evidence source",
  sources: "Source URL",
  start: "From",
  end: "Through",
  freshness: "Freshness (days)",
  phone: "Phone (+country code)",
  aliases: "Aliases, comma separated",
  custom: "Custom fields",
  days: "Event window (days)",
  merge_at: "Auto-merge (%)",
  review_at: "Review from (%)",
  verify_days: "Re-verify after (days)",
  reuse: "Allow email reuse across workspaces",
  q: "Search",
};
const label = (key: string) =>
  labels[key] || key.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
const formFields = {
  companies:
    "legal_name* common_name aliases domain country* region city industry sub_industry size_band parent_id linkedin source*",
  contacts:
    "company_id* full_name* first_name last_name title role seniority department country phone linkedin last_contacted email provider found provider_confidence status verified verifier source*",
  signals:
    "company_id* kind* headline* event_date* confidence* freshness* summary* source*",
  reviews: "",
  rules: "",
};
const filters = {
  companies: "industry country city domain",
  contacts:
    "company industry country role seniority status provider next_step start end",
  signals: "kind industry country city confidence lifecycle sources start end",
  reviews: "",
  rules: "",
};
const choices: Record<string, string[]> = {
  status: ["Unverified", "Valid", "Risky", "Invalid", "Bounced", "Opted out"],
  confidence: ["Low", "Medium", "High"],
  lifecycle: ["New", "Active", "Stale", "Archived"],
  next_step: [
    "Reusable",
    "Verify",
    "Review",
    "Re-verify",
    "Blocked",
    "No email",
  ],
  reuse: ["Unchecked", "Yes", "No"],
};
const columns = {
  companies: ["Company", "Industry", "Location", "Signals", "Contacts"],
  contacts: ["Contact", "Company", "Email", "Status", "Next step"],
  signals: ["Event", "Company", "Date", "Confidence", "Lifecycle"],
  reviews: [],
  rules: [],
};
function text(v: any) {
  return v == null || v === ""
    ? "Unknown"
    : typeof v === "object"
      ? JSON.stringify(v)
      : String(v);
}
function links(urls: string) {
  return urls?.split(" ").map((u, i) => (
    <a key={u} href={u} target="_blank" rel="noreferrer">
      {new URL(u).hostname} <ExternalLink size={13} />
    </a>
  ));
}
function csv(data: Row[], tab: Tab) {
  const quote = (v: any) => {
    const s = v == null ? "" : text(v);
    return (
      '"' + (/^[\s]*[=+@-]/.test(s) ? "'" : "") + s.replaceAll('"', '""') + '"'
    );
  };
  const keys = Object.keys(data[0]);
  const rows = [keys, ...data.map((r) => keys.map((k) => r[k]))];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\ufeff", rows.map((r) => r.map(quote).join(",")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  a.download = "SignalIQ-" + tab + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function FormGrid({
  children,
  title,
  close,
  onSave,
  submit = "Save",
}: {
  children: ReactNode;
  title: string;
  close: () => void;
  onSave: (fields: Filters) => Promise<void>;
  submit?: string;
}) {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    set(true);
    fail("");
    try {
      await onSave(
        Object.fromEntries(
          Array.from(new FormData(e.currentTarget)).filter(([, v]) => v !== ""),
        ) as Filters,
      );
    } catch (err) {
      fail((err as Error).message);
    } finally {
      set(false);
    }
  }
  return (
    <dialog
      className="masterModal"
      aria-label={title}
      ref={(node) => {
        if (node && !node.open) node.showModal();
      }}
      onCancel={close}
    >
      <div className="spread">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <form onSubmit={send}>
        <div className="formGrid">{children}</div>
        {error && <p role="alert">{error}</p>}
        <div className="endRow">
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button className="primary" disabled={busy}>
            {busy ? "Saving…" : submit}
          </button>
        </div>
      </form>
    </dialog>
  );
}
function Field({
  field,
  meta,
  value,
  filter = false,
  tab,
  change,
  locked = false,
  needed = false,
}: {
  field: string;
  meta: Meta;
  value?: string;
  filter?: boolean;
  tab: Tab;
  change?: (v: string) => void;
  locked?: boolean;
  needed?: boolean;
}) {
  const k = field.replace("*", "");
  const title =
    k === "source" && tab === "signals"
      ? "Source URL"
      : k === "start" || k === "end"
        ? (tab === "contacts" ? "Last contacted · " : "Event date · ") +
          label(k)
        : label(k);
  const options =
    k === "company_id" || k === "parent_id"
      ? meta.companies.map((c) => [c.id, c.legal_name + " · " + c.country])
      : (k === "provider" && filter
          ? meta.providers.map((p) => p.name)
          : choices[k]
        )?.map((s: string) => [s, s]);
  const type = [
    "found",
    "verified",
    "event_date",
    "last_contacted",
    "start",
    "end",
  ].includes(k)
    ? "date"
    : k === "email"
      ? "email"
      : k === "linkedin" || (k === "source" && tab === "signals")
        ? "url"
        : [
              "freshness",
              "provider_confidence",
              "merge_at",
              "review_at",
              "days",
              "verify_days",
            ].includes(k)
          ? "number"
          : "text";
  const input = {
    name: k,
    required: needed || field.endsWith("*"),
    defaultValue: value ?? "",
    onChange: (
      e: React.ChangeEvent<
        HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
      >,
    ) => change?.(e.target.value),
  };
  return (
    <label
      className={["summary", "headline", "source"].includes(k) ? "wide" : ""}
    >
      {title}
      {input.required ? " *" : ""}
      {options ? (
        <select {...input}>
          <option value="">{filter ? "Any" : "Select…"}</option>
          {options.map(([v, t]: string[]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      ) : k === "summary" ? (
        <textarea {...input} />
      ) : (
        <input
          {...input}
          type={type}
          readOnly={locked}
          min={
            type === "number"
              ? ["provider_confidence", "days"].includes(k)
                ? 0
                : 1
              : undefined
          }
          max={
            type === "number"
              ? (
                  {
                    merge_at: 101,
                    review_at: 100,
                    provider_confidence: 100,
                    freshness: 36500,
                    days: 365,
                    verify_days: 3650,
                  } as Row
                )[k]
              : undefined
          }
          list={k === "kind" || k === "provider" ? k : undefined}
          placeholder={
            type === "url" ? "https://…" : k === "phone" ? "+…" : undefined
          }
        />
      )}
    </label>
  );
}
function Entry({
  tab,
  meta,
  close,
  save,
  initial,
}: {
  tab: Tab;
  meta: Meta;
  close: () => void;
  save: Action;
  initial: Filters;
}) {
  const [kind, set] = useState(""),
    [email, setEmail] = useState(""),
    [status, choose] = useState("Unverified");
  const known = meta.kinds.find(
    (r) => r.kind.toLowerCase() === kind.trim().toLowerCase(),
  );
  const defaults: Row = {
    provider: "Manual",
    status: "Unverified",
    company_id: initial.company_id,
    freshness: known?.freshness,
  };
  const handlers: Row = { kind: set, email: setEmail, status: choose };
  return (
    <FormGrid
      title={"Add " + single[tab]}
      close={close}
      submit="Save record"
      onSave={async (data) => {
        if (
          tab === "contacts" &&
          !data.email &&
          (data.verified || data.found || data.status !== "Unverified")
        )
          throw Error("Enter the email these details belong to.");
        await save(tab, data);
      }}
    >
      <small className="wide">
        * Required.{" "}
        {tab === "signals"
          ? "Enter a type or choose an existing one. The first entry sets its freshness window."
          : tab === "contacts"
            ? "Use international phone format. For a checked email, include the date and verifier."
            : "Matching records are combined by domain, then by name and country."}
      </small>
      {formFields[tab].split(" ").map((f) => (
        <Field
          field={f}
          tab={tab}
          key={f === "freshness*" ? String(known?.freshness) : f}
          meta={meta}
          value={defaults[f.replace("*", "")]}
          change={handlers[f.replace("*", "")]}
          locked={f === "freshness*" && !!known}
          needed={
            (!!email && f === "found") ||
            (status !== "Unverified" && ["verified", "verifier"].includes(f))
          }
        />
      ))}
      <datalist id="kind">
        {meta.kinds.map((x) => (
          <option key={x.kind}>{x.kind}</option>
        ))}
      </datalist>
      <datalist id="provider">
        {meta.providers.map((x) => (
          <option key={x.name}>{x.name}</option>
        ))}
      </datalist>
    </FormGrid>
  );
}
function RulesPanel({ meta, save }: { meta: Meta; save: Action }) {
  const [err, error] = useState("");
  return (
    <div className="rules">
      <form
        className="panel"
        onSubmit={async (e) => {
          e.preventDefault();
          error("");
          try {
            await save(
              "policy",
              Object.fromEntries(new FormData(e.currentTarget)),
              "PATCH",
            );
          } catch (x) {
            error((x as Error).message);
          }
        }}
      >
        <h2>Matching and freshness</h2>
        <p>
          Exact matches run first. Events of the same type at the same company
          merge within the event window. All other events at that company are
          compared by wording.
        </p>
        <div className="formGrid">
          {Object.keys(meta.policy).map((k) => (
            <Field
              key={k}
              tab="rules"
              meta={meta}
              field={k + "*"}
              value={meta.policy[k]}
            />
          ))}
        </div>
        <small>
          Set auto-merge to 101 to review every similarity match. Exact and date
          rules still apply.
        </small>
        {err && <p role="alert">{err}</p>}
        <button className="primary">Save rules</button>
      </form>
      <div className="panel">
        <h2>Email reuse</h2>
        <p>
          Only “Yes” allows another workspace to reuse addresses. Confirm each
          provider’s terms first.
        </p>
        {meta.providers.map((p) => (
          <label key={p.name}>
            {p.name}
            <select
              value={p.reuse}
              onChange={(e) =>
                save(
                  "providers",
                  { name: p.name, reuse: e.target.value },
                  "PATCH",
                ).catch((x) => error(x.message))
              }
            >
              {choices.reuse.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
    </div>
  );
}
function Details({
  row,
  tab,
  close,
  open,
  api,
  save,
  admin,
}: {
  row: Row;
  tab: Tab;
  close: () => void;
  open: (tab: Tab, filters: Filters) => void;
  api: API;
  save: Action;
  admin: boolean;
}) {
  const [items, list] = useState<Row[]>([]),
    [err, fail] = useState("");
  useEffect(() => {
    if (tab !== "companies")
      api("master/" + tab + "/" + row.id)
        .then(list)
        .catch((e) => fail(e.message));
  }, [row, tab]);
  const company_id = tab === "companies" ? row.id : row.company_id;
  return (
    <dialog
      className="masterModal"
      ref={(node) => {
        if (node && !node.open) node.showModal();
      }}
      onCancel={close}
    >
      <div className="spread">
        <h2>{row.headline || row.full_name || row.legal_name}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <div className="tools">
        <button
          className="secondary"
          onClick={() => open("signals", { company_id })}
        >
          Company timeline
        </button>
        <button
          className="secondary"
          onClick={() => open("contacts", { company_id })}
        >
          View contacts
        </button>
        {tab === "signals" && admin && (
          <button
            className="secondary"
            onClick={() =>
              save(
                "signals/" + row.id,
                {
                  state:
                    row.lifecycle === "Archived"
                      ? "Active"
                      : row.lifecycle === "New"
                        ? "Active"
                        : "Archived",
                },
                "PATCH",
              ).catch((e) => fail(e.message))
            }
          >
            {row.lifecycle === "Archived"
              ? "Restore"
              : row.lifecycle === "New"
                ? "Activate"
                : "Archive"}
          </button>
        )}
      </div>
      {err && <p role="alert">{err}</p>}
      {tab === "signals" && <Feedback id={row.id} api={api} />}
      <dl>
        {Object.entries(row)
          .filter(
            ([k, v]) =>
              ![
                "company_id",
                "id",
                "parent_id",
                "external_id",
                "last_synced_at",
              ].includes(k) && v != null,
          )
          .map(([k, v]) => (
            <div key={k}>
              <dt>{label(k)}</dt>
              <dd>{k === "sources" ? links(v) : text(v)}</dd>
            </div>
          ))}
      </dl>
      {items.length > 0 && (
        <>
          <h3>{tab === "contacts" ? "Email history" : "Source history"}</h3>
          {items.map((x, i) => (
            <div className="proof" key={i}>
              {x.email ? (
                <>
                  <b>
                    {x.email} · {x.status}
                  </b>
                  <p>
                    {x.provider} · Found {x.found} · Confidence{" "}
                    {x.provider_confidence == null
                      ? "unknown"
                      : x.provider_confidence + "%"}
                  </p>
                  <p>
                    Checked {text(x.verified)} · {text(x.verifier)}
                  </p>
                  <small>{x.source}</small>
                </>
              ) : (
                <>
                  {links(x.url)}
                  <p>
                    {x.observation.event_date} · {x.observation.headline}
                  </p>
                  <small>{x.observation.summary}</small>
                </>
              )}
            </div>
          ))}
        </>
      )}
    </dialog>
  );
}
function Cells({ row: r, tab }: { row: Row; tab: Tab }) {
  const tag = (s: string) => (
    <span
      className={
        ["High", "Valid", "Active", "Reusable"].includes(s)
          ? "badge"
          : "inactive"
      }
    >
      {text(s)}
    </span>
  );
  if (tab === "companies")
    return (
      <>
        <td>
          <b>{r.legal_name}</b>
          {r.already_client && (
            <small className="prClient">
              Already a client · No cold outreach
            </small>
          )}
          <small>{text(r.domain)}</small>
        </td>
        <td>{text(r.industry)}</td>
        <td>{[r.city, r.country].filter(Boolean).join(", ")}</td>
        <td>{r.signals}</td>
        <td>{r.contacts}</td>
      </>
    );
  if (tab === "contacts")
    return (
      <>
        <td>
          <b>{r.full_name}</b>
          <small>{text(r.title || r.role)}</small>
        </td>
        <td>
          {r.company}
          {r.already_client && (
            <small className="prClient">
              Already a client · No cold outreach
            </small>
          )}
        </td>
        <td>
          {text(r.email)}
          <small>{r.provider}</small>
        </td>
        <td>{tag(r.status)}</td>
        <td>{r.next_step}</td>
      </>
    );
  return (
    <>
      <td>
        <b>{r.headline}</b>
        <small>
          {r.kind} · {r.sources.split(" ").length} source(s)
        </small>
      </td>
      <td>
        {r.company}
        {r.already_client && (
          <small className="prClient">
            Already a client · No cold outreach
          </small>
        )}
      </td>
      <td>{r.event_date}</td>
      <td>{tag(r.confidence)}</td>
      <td>{tag(r.lifecycle)}</td>
    </>
  );
}
export default function Master({
  admin,
  api,
  notify,
}: {
  admin: boolean;
  api: API;
  notify: (s: string) => void;
}) {
  const [tab, setTab] = useState<Tab>("companies"),
    [meta, setMeta] = useState<Meta>(),
    [filter, set] = useState<Filters>({}),
    [offset, page] = useState(0),
    [modal, show] = useState(""),
    [record, view] = useState<Row>(),
    [err, fail] = useState(""),
    [revision, reload] = useState(0),
    [result, update] = useState<{ total: number; rows: Row[] }>(),
    [busy, work] = useState(false);
  const review = tab === "reviews";
  function open(t: Tab, f: Filters = {}) {
    setTab(t);
    page(0);
    set(f);
    show("");
    view(undefined);
    fail("");
    update(undefined);
  }
  function close() {
    show("");
    view(undefined);
  }
  const query = (start: number, limit: number) =>
    "master/" +
    tab +
    "?" +
    new URLSearchParams({
      ...filter,
      offset: String(start),
      limit: String(limit),
    });
  useEffect(() => {
    let live = true;
    api("master/meta")
      .then((m) => {
        if (live) setMeta(m);
      })
      .catch((e) => fail(e.message));
    return () => {
      live = false;
    };
  }, [revision]);
  useEffect(() => {
    if (tab === "rules") return;
    let live = true;
    update(undefined);
    const timer = setTimeout(
      () =>
        api(query(offset, 25))
          .then((r) => {
            if (live) update(r);
          })
          .catch((e) => {
            if (live) fail(e.message);
          }),
      160,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [tab, filter, offset, revision]);
  const save: Action = async (path, data, method = "POST") => {
    const res = await api("master/" + path, data, method);
    close();
    fail("");
    notify(
      res.action === "Pending review"
        ? "Possible match sent to Review"
        : res.action
          ? res.action + " successfully"
          : "Changes saved",
    );
    page(0);
    reload((v) => v + 1);
  };
  async function decide(id: string, same: boolean) {
    work(true);
    try {
      await save("reviews/" + id, { same });
    } catch (e) {
      fail((e as Error).message);
    } finally {
      work(false);
    }
  }
  async function download() {
    work(true);
    try {
      const all: Row[] = [];
      for (;;) {
        const r = await api(query(all.length, 500));
        all.push(...r.rows);
        if (!r.rows.length || all.length >= r.total) break;
      }
      if (all.length) csv(all, tab);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      work(false);
    }
  }
  if (!meta) return <p>{err || "Loading master database…"}</p>;
  const company = meta.companies.find((c) => c.id === filter.company_id);
  const needCompany = tab !== "companies" && !meta.companies.length;
  const activeFilters = Object.keys(filter).filter(
    (k) => k !== "q" && filter[k],
  );
  const rows = result?.rows || [];
  return (
    <div className="master">
      <div className="tabs">
        {(Object.keys(names) as Tab[])
          .filter((t) => admin || !["reviews", "rules"].includes(t))
          .map((t) => {
            const Icon = icons[t];
            return (
              <button key={t} aria-pressed={t === tab} onClick={() => open(t)}>
                <Icon size={17} />
                {names[t]}
                {t === "reviews" && meta.pending > 0 && (
                  <span>{meta.pending}</span>
                )}
              </button>
            );
          })}
      </div>
      {err && <p role="alert">{err}</p>}
      {tab === "rules" ? (
        <RulesPanel meta={meta} save={save} />
      ) : (
        <>
          {company && (
            <h2>
              {company.legal_name} ·{" "}
              {tab === "signals" ? "Timeline" : "Contacts"}
            </h2>
          )}
          {!review && (
            <>
              <div className="tools">
                <span className="field">
                  <Search />
                  <input
                    type="search"
                    placeholder={"Search " + names[tab].toLowerCase()}
                    aria-label="Search database"
                    value={filter.q || ""}
                    onChange={(e) => {
                      set({ ...filter, q: e.target.value });
                      page(0);
                    }}
                  />
                </span>
                <button className="secondary" onClick={() => show("filter")}>
                  <SlidersHorizontal />
                  Filters
                  {activeFilters.length
                    ? " (" + activeFilters.length + ")"
                    : ""}
                </button>
                <button
                  className="secondary"
                  onClick={download}
                  disabled={!rows.length || busy}
                >
                  <Download />
                  Export CSV
                </button>
                {admin && (
                  <button
                    className="primary"
                    disabled={needCompany}
                    onClick={() => show("add")}
                  >
                    <Plus />
                    Add {single[tab]}
                  </button>
                )}
              </div>
              {tab === "contacts" && (
                <div className="tools">
                  <select
                    aria-label="Saved segments"
                    value=""
                    onChange={(e) => {
                      if (e.target.value)
                        open(
                          tab,
                          meta.segments.find((s) => s.name === e.target.value)!
                            .filters,
                        );
                    }}
                  >
                    <option value="">
                      Saved segments ({meta.segments.length})
                    </option>
                    {meta.segments.map((s) => (
                      <option key={s.name}>{s.name}</option>
                    ))}
                  </select>
                  <button
                    onClick={() => show("segment")}
                    disabled={!filter.q && !activeFilters.length}
                  >
                    <Bookmark size={15} />
                    Save segment
                  </button>
                </div>
              )}
              {(filter.q || activeFilters.length > 0) && (
                <div className="tools">
                  {activeFilters.map((k) => (
                    <button
                      className="chip"
                      key={k}
                      onClick={() =>
                        open(
                          tab,
                          Object.fromEntries(
                            Object.entries(filter).filter(([key]) => key !== k),
                          ),
                        )
                      }
                    >
                      {label(k)} ·{" "}
                      {k === "company_id" ? company?.legal_name : filter[k]}{" "}
                      <X size={14} />
                    </button>
                  ))}
                  <button onClick={() => open(tab)}>Clear all</button>
                </div>
              )}
            </>
          )}
          {!result ? (
            <p>Loading…</p>
          ) : !rows.length ? (
            <div className="panel empty">
              <Database size={32} />
              <h2>
                {review
                  ? "Review queue is clear"
                  : "No matching " + names[tab].toLowerCase()}
              </h2>
              <p>
                {review
                  ? "Uncertain matches will appear here before a second signal is created."
                  : needCompany
                    ? "Add a company first to link records to it."
                    : filter.q || activeFilters.length
                      ? "Try a different search or clear the filters."
                      : admin
                        ? "Add a sourced record to get started."
                        : "Ask a Platform Admin to add records."}
              </p>
              {needCompany && !review && (
                <button className="secondary" onClick={() => open("companies")}>
                  Go to Companies
                </button>
              )}
            </div>
          ) : review ? (
            rows.map((r) => (
              <div key={r.id} className="panel review">
                <div className="spread">
                  <h2>Same event?</h2>
                  <span className="badge">
                    {Math.round(r.similarity * 100)}% similar
                  </span>
                </div>
                <p>{r.company}</p>
                <div className="pair">
                  {[r, r.incoming].map((x, i) => (
                    <section key={i}>
                      <small>
                        {i ? "Incoming" : "Existing"} · {x.event_date} ·{" "}
                        {x.kind}
                      </small>
                      <h3>{x.headline}</h3>
                      <p>{x.summary}</p>
                      {links(x.sources || x.source)}
                    </section>
                  ))}
                </div>
                <div className="endRow">
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => decide(r.id, false)}
                  >
                    No, keep separate
                  </button>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => decide(r.id, true)}
                  >
                    Yes, merge
                  </button>
                </div>
              </div>
            ))
          ) : (
            <div className="table">
              <table>
                <thead>
                  <tr>
                    {columns[tab].map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id + (r.email || "")} onClick={() => view(r)}>
                      <Cells row={r} tab={tab} />
                      <td>
                        <button
                          aria-label={
                            "Open " +
                            (r.legal_name || r.headline || r.full_name)
                          }
                        >
                          <ArrowRight size={17} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {result && result.total > 0 && (
            <div className="spread pager">
              <small>
                {offset + 1}–{offset + rows.length} of {result.total}
                {tab === "contacts" ? " · One row per email" : ""}
              </small>
              <div className="endRow">
                <button
                  aria-label="Previous page"
                  disabled={!offset}
                  onClick={() => page(offset - 25)}
                >
                  <ArrowLeft />
                </button>
                <button
                  aria-label="Next page"
                  disabled={offset + 25 >= result.total}
                  onClick={() => page(offset + 25)}
                >
                  <ArrowRight />
                </button>
              </div>
            </div>
          )}
        </>
      )}
      {modal === "add" && (
        <Entry
          tab={tab}
          meta={meta}
          save={save}
          close={close}
          initial={filter}
        />
      )}
      {modal === "filter" && (
        <FormGrid
          title={"Filter " + tab}
          close={close}
          submit="Apply filters"
          onSave={async (f) =>
            open(tab, {
              ...(filter.q && { q: filter.q }),
              ...(filter.company_id && { company_id: filter.company_id }),
              ...f,
            })
          }
        >
          {filters[tab].split(" ").map((k) => (
            <Field
              key={k}
              tab={tab}
              filter
              meta={meta}
              field={k}
              value={filter[k]}
            />
          ))}
        </FormGrid>
      )}
      {modal === "segment" && (
        <FormGrid
          title="Save contact segment"
          close={close}
          onSave={async (data) =>
            save("segments", {
              name: data.name,
              filters: Object.fromEntries(
                Object.entries(filter).filter(([, v]) => v),
              ),
            })
          }
        >
          <label className="wide">
            Segment name
            <input name="name" required />
          </label>
          <small className="wide">
            Using an existing name replaces your saved filters.
          </small>
        </FormGrid>
      )}
      {record && (
        <Details
          row={record}
          tab={tab}
          open={open}
          close={close}
          admin={admin}
          api={api}
          save={save}
        />
      )}
    </div>
  );
}
