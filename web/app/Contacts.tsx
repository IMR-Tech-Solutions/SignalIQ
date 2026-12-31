"use client";
import { useEffect, useState, FormEvent } from "react";
import {
  UsersRound,
  ChevronDown,
  ShieldCheck,
  RefreshCw,
  Plus,
  Search,
  Settings2,
  X,
} from "lucide-react";
type R = Record<string, any>;
type API = (path: string, data?: object, method?: string) => Promise<any>;
function useRecords(api: API, path: string) {
  const [data, set] = useState<R>(),
    [message, say] = useState(""),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    let active = true;
    api(path)
      .then((r) => {
        if (active) set(r);
      })
      .catch((e) => {
        if (active) fail(e.message);
      });
    return () => {
      active = false;
    };
  }, [path, api]);
  async function request(op: string, d?: R) {
    wait(true);
    fail("");
    say("");
    try {
      const r = await api(path + op, d);
      set(r.message && path === "providers" ? await api(path) : r);
      say(r.message || "");
      return r;
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return {
    data,
    request,
    busy,
    status: (
      <>
        {error && <p role="alert">{error}</p>}
        {message && (
          <p className="dcNote" role="status">
            {message}
          </p>
        )}
        {busy && <small role="status">Checking records…</small>}
      </>
    ),
  };
}
function label(state: string) {
  return (
    <span
      className={
        "dcTag " +
        (["Reusable", "Selected"].includes(state)
          ? "good"
          : ["Risk accepted", "Review risk", "Re-verify"].includes(state)
            ? "warn"
            : "")
      }
    >
      {state}
    </span>
  );
}
export function SignalContacts({ sid, api }: { sid: string; api: API }) {
  const { data, request, busy, status } = useRecords(api, "discovery/" + sid);
  const [expanded, expand] = useState(false),
    [manual, add] = useState(false),
    [role, pick] = useState(""),
    [name, enter] = useState(""),
    [risk, ask] = useState("");
  const rows: R[] = data?.rows || [],
    roles: string[] = data?.roles || [];
  const selected = rows.find((r) =>
    ["Selected", "Risk accepted"].includes(r.next),
  );
  const action = async (r: R, choice: string) => {
    ask("");
    await request("/decision", {
      email: r.email,
      observation: r.observation,
      action: choice,
    });
  };
  function search(offset = 0) {
    return request("/find", {
      role: role || null,
      name: name.trim() || null,
      offset,
    });
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.currentTarget));
    if (await request("/manual", { ...d, role: d.role || null })) {
      add(false);
      enter("");
    }
  }
  return (
    <section className="panel dc">
      <div className="dcHead">
        <div>
          <h2>
            <UsersRound />
            Contacts {data && <small>· {rows.length}</small>}
          </h2>
          <small>
            {selected
              ? selected.full_name + " · " + selected.next
              : data
                ? roles.join(" · ") || "No target roles configured"
                : "Looking up company contacts…"}
          </small>
        </div>
        <button
          className="secondary"
          aria-expanded={expanded}
          onClick={() => expand(!expanded)}
        >
          {expanded ? "Close contacts" : "Find email"}
          <ChevronDown size={16} />
        </button>
      </div>
      {status}
      {expanded && data && (
        <>
          <div className="dcBar">
            <b>Contact Database</b>
            <div>
              <button
                aria-label="Reload contacts"
                disabled={busy}
                onClick={() => request("")}
              >
                <RefreshCw size={15} />
              </button>
              <button disabled={busy} onClick={() => add(!manual)}>
                {manual ? <X size={16} /> : <Plus size={16} />}
                {manual ? "Cancel" : "Add contact"}
              </button>
            </div>
          </div>
          {manual && (
            <form onSubmit={save} className="dcForm">
              <label>
                Full name
                <input name="full_name" maxLength={180} required />
              </label>
              <label>
                Job title
                <input name="title" maxLength={180} required />
              </label>
              <label>
                Work email
                <input type="email" name="email" required />
              </label>
              <label>
                Target role
                <select name="role">
                  <option value="">Use job title</option>
                  {roles.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </label>
              <label className="wide">
                Source
                <input
                  name="source"
                  placeholder="Business source or introduction"
                  required
                  maxLength={2000}
                />
              </label>
              <button className="primary" disabled={busy}>
                Save contact
              </button>
            </form>
          )}
          <p>
            Reuse checks from the last {data.days} days. Verify older addresses
            before selecting them.
          </p>
          {rows.length === 0 && (
            <div className="dcEmpty">No saved contacts for this company.</div>
          )}
          {rows.map((r: R) => (
            <article key={r.id + (r.email || "")}>
              <div className="dcHead">
                <div>
                  <b>{r.full_name}</b> {r.target && <small>· Role match</small>}
                  <p>
                    {[r.title || r.role, r.email].filter(Boolean).join(" · ")}
                  </p>
                </div>
                {label(r.next)}
              </div>
              <small>
                {r.email
                  ? [
                      r.provider,
                      "Found " + r.found,
                      r.provider_confidence != null
                        ? r.provider_confidence + "% confidence"
                        : "",
                      r.status,
                      r.verified && r.verified + " via " + r.verifier,
                    ]
                      .filter(Boolean)
                      .join(" · ")
                  : "No saved work email"}
              </small>
              <small className="dcSource">
                Source · {r.source || r.person_source}
              </small>
              <div className="dcControls">
                {r.next === "Missing email" && (
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => {
                      enter(r.full_name);
                      pick(roles.includes(r.role) ? r.role : "");
                    }}
                  >
                    Use name below
                  </button>
                )}
                {["Verify", "Re-verify"].includes(r.next) && (
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => action(r, "verify")}
                  >
                    <ShieldCheck />
                    {r.next}
                  </button>
                )}
                {r.next === "Reusable" && (
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => action(r, "select")}
                  >
                    Select email
                  </button>
                )}
                {r.next === "Review risk" && risk !== r.email && (
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => ask(r.email)}
                  >
                    Review risk
                  </button>
                )}
                {["Selected", "Risk accepted", "Skipped"].includes(r.next) && (
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => action(r, "restore")}
                  >
                    Clear decision
                  </button>
                )}
                {["Reusable", "Review risk", "Verify", "Re-verify"].includes(
                  r.next,
                ) && (
                  <button disabled={busy} onClick={() => action(r, "skip")}>
                    Skip contact
                  </button>
                )}
              </div>
              {risk === r.email && r.next === "Review risk" && (
                <div className="dcRisk">
                  <p>
                    Delivery is uncertain. Accept-all servers may accept mail
                    for nonexistent inboxes. Accepting this risk applies only to
                    this signal.
                  </p>
                  <div className="dcControls">
                    <button
                      className="secondary"
                      disabled={busy}
                      onClick={() => action(r, "accept")}
                    >
                      Accept risk
                    </button>
                    <button onClick={() => ask("")}>Cancel</button>
                  </div>
                </div>
              )}
            </article>
          ))}
          <div className="dcBar">
            <b>Search for a work email</b>
            <small>{data.domain || "No company domain"}</small>
          </div>
          <form
            className="dcForm"
            onSubmit={(e) => {
              e.preventDefault();
              search();
            }}
          >
            <label>
              Target role
              <select value={role} onChange={(e) => pick(e.target.value)}>
                <option value="">All target roles</option>
                {roles.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
            <label>
              Known name (optional)
              <input
                value={name}
                onChange={(e) => enter(e.target.value)}
                maxLength={180}
                placeholder="First and last name"
              />
            </label>
            <div className="dcControls wide">
              <button className="primary" disabled={busy}>
                <Search size={15} />
                Find contacts
              </button>
              {!!data.next_offset && !name && (
                <button
                  className="secondary"
                  type="button"
                  disabled={busy}
                  onClick={() => search(data.next_offset)}
                >
                  Next results
                </button>
              )}
            </div>
          </form>
          <small>
            We check saved contacts first. Provider searches and verification
            may use credits. Selecting an address never sends an email.
          </small>
        </>
      )}
    </section>
  );
}

export function ContactProviders({ api }: { api: API }) {
  const { data, request, status, busy } = useRecords(api, "providers");
  const [editing, edit] = useState(""),
    [log, show] = useState(false);
  async function save(e: FormEvent<HTMLFormElement>, r: R) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.currentTarget));
    if (
      await request("", {
        name: r.name,
        version: r.version,
        enabled: !!d.enabled,
        can_find: !!d.can_find,
        can_verify: !!d.can_verify,
        key: d.key || null,
        clear: !!d.clear,
        priority: Number(d.priority),
        credit_cap: d.credit_cap,
        reuse: d.reuse,
      })
    )
      edit("");
  }
  return (
    <section className="panel dc master">
      <div className="dcHead">
        <h2>Contact providers</h2>
        <button
          className="secondary"
          onClick={() => {
            if (!log) request("");
            show(!log);
          }}
        >
          {log ? "Show providers" : "Call log"}
        </button>
      </div>
      {status}
      {log ? (
        <>
          <p>
            Latest 100 calls · Unknown charges count against the monthly cap
            until reconciled.
          </p>
          {data?.calls.length === 0 && <p>No provider calls recorded.</p>}
          {data?.calls.map((x: R, i: number) => (
            <article key={i}>
              <div className="dcHead">
                <b>
                  {x.provider} · {x.operation}
                </b>
                {label(
                  x.credits != null
                    ? x.credits + " " + (x.unit || "units")
                    : x.reserved + " reserved",
                )}
              </div>
              <p>
                {x.outcome} {x.http_status ? "· HTTP " + x.http_status : ""}
              </p>
              <small>
                {x.actor} · {new Date(x.started_at).toLocaleString()}
              </small>
            </article>
          ))}
        </>
      ) : (
        <>
          <p>
            Lower priority numbers run first. Each provider has a monthly credit
            cap. Zero blocks all calls.
          </p>
          {data?.providers.map((r: R) => (
            <article key={r.name}>
              <div className="dcHead">
                <div>
                  <b>
                    {r.priority} · {r.name}
                  </b>{" "}
                  {label(
                    !r.connected
                      ? "Not connected"
                      : r.enabled
                        ? "Enabled"
                        : "Disabled",
                  )}
                </div>
                <button
                  className="secondary"
                  onClick={() => edit(editing === r.name ? "" : r.name)}
                  aria-label={"Configure " + r.name}
                >
                  <Settings2 />
                  Configure
                </button>
              </div>
              <p>
                {[
                  r.can_find ? "Find" : "",
                  r.can_verify ? "Verify" : "",
                  r.configured ? "Key saved" : "No key",
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              <small>
                {Number(r.used)} used · {Number(r.pending)} reserved ·{" "}
                {Number(r.credit_cap)} monthly cap
              </small>
              {editing === r.name && (
                <form onSubmit={(e) => save(e, r)} className="dcForm">
                  <label>
                    Priority
                    <input
                      type="number"
                      min={1}
                      max={999}
                      required
                      name="priority"
                      defaultValue={r.priority}
                    />
                  </label>
                  <label>
                    Monthly credit cap
                    <input
                      type="number"
                      step="0.01"
                      min={0}
                      required
                      max={10000000}
                      name="credit_cap"
                      defaultValue={r.credit_cap}
                    />
                  </label>
                  <label className="wide">
                    Reuse across workspaces
                    <select name="reuse" defaultValue={r.reuse}>
                      <option>Unchecked</option>
                      <option>No</option>
                      <option>Yes</option>
                    </select>
                  </label>
                  <label className="wide">
                    API key
                    <input
                      type="password"
                      name="key"
                      maxLength={512}
                      autoComplete="new-password"
                      placeholder={
                        data.demo
                          ? "Demo only · use a fake key"
                          : r.configured
                            ? "Leave blank to keep current key"
                            : "Enter API key"
                      }
                    />
                  </label>
                  <div className="dcControls wide">
                    {["can_find", "can_verify", "enabled", "clear"].map(
                      (k, i) =>
                        (k !== "clear" || r.configured) && (
                          <label className="seCheck" key={k}>
                            <input
                              type="checkbox"
                              name={k}
                              defaultChecked={!!r[k]}
                              disabled={k === "enabled" && !r.connected}
                            />
                            {["Find", "Verify", "Enable", "Remove key"][i]}
                          </label>
                        ),
                    )}
                  </div>
                  <small className="wide">
                    {data.demo
                      ? "Simulated settings only. Never enter real credentials here."
                      : "Keys are encrypted on the server. Only enable reuse where the provider’s terms allow it."}
                  </small>
                  <div className="dcControls wide">
                    <button className="primary" disabled={busy}>
                      Save provider
                    </button>
                    <button type="button" onClick={() => edit("")}>
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </article>
          ))}
        </>
      )}
    </section>
  );
}
