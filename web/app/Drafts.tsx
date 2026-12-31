"use client";
import { useState, useEffect, FormEvent } from "react";
import {
  ArrowLeft,
  BookOpen,
  Check,
  ChevronRight,
  History,
  Mail,
  Search,
  ShieldCheck,
  Sparkles,
  FilePenLine,
} from "lucide-react";
type R = Record<string, any>;
type API = (path: string, data?: object) => Promise<any>;
const count = (s: string) => s.trim().split(/\s+/).filter(Boolean).length;
const stamp = (s: string) =>
  new Date(s).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
const error = (e: unknown) =>
  e instanceof Error ? e.message : "Please retry.";
export function DraftSettings({ api }: { api: API }) {
  const [cfg, set] = useState<R>(),
    [note, say] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    api("drafts/settings")
      .then(set)
      .catch((e) => say(error(e)));
  }, [api]);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      raw = Object.fromEntries(f);
    wait(true);
    say("");
    try {
      set(
        await api("drafts/settings", {
          ...raw,
          version: cfg?.version,
          enabled: f.has("enabled"),
          per_step: f.get("mode") === "each",
          mode: undefined,
          clear: f.has("clear"),
          model: raw.model || null,
          key: raw.key || null,
          input_rate: raw.input_rate || null,
          output_rate: raw.output_rate || null,
        }),
      );
      say("Draft settings saved");
    } catch (e) {
      say(error(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className="panel dr">
      <h2>Email drafting</h2>
      <p>Approval records stay in SignalIQ. No messages or calls are sent.</p>
      {cfg && (
        <form key={cfg.version} onSubmit={save}>
          <label>
            Approve follow-ups
            <select name="mode" defaultValue={cfg.per_step ? "each" : "once"}>
              <option value="once">Once with the first email</option>
              <option value="each">One step at a time</option>
            </select>
          </label>
          <p>Applies to newly generated sequences.</p>
          {!cfg.demo && (
            <>
              <div className="drPair">
                <label>
                  Provider
                  <select name="provider" defaultValue={cfg.provider}>
                    <option>OpenAI</option>
                    <option>Claude</option>
                  </select>
                </label>
                <label>
                  Model ID
                  <input name="model" defaultValue={cfg.model || ""} />
                </label>
              </div>
              <label>
                Drafting API key
                <input
                  type="password"
                  name="key"
                  autoComplete="new-password"
                  placeholder={
                    cfg.configured
                      ? "Encrypted key saved"
                      : "Use server credentials if blank"
                  }
                />
              </label>
              {cfg.configured && (
                <label className="drTick">
                  <input type="checkbox" name="clear" />
                  Remove stored key
                </label>
              )}
              <div className="drPair">
                {["input", "output"].map((t) => (
                  <label key={t}>
                    USD per 1M {t} tokens
                    <input
                      name={t + "_rate"}
                      type="number"
                      min="0"
                      step="any"
                      defaultValue={cfg[t + "_rate"] ?? ""}
                    />
                  </label>
                ))}
              </div>
              <label className="drTick">
                <input
                  type="checkbox"
                  name="enabled"
                  defaultChecked={cfg.enabled}
                />
                Enable live drafting
              </label>
              <p>
                Generation shares selected evidence, contact name, title and
                sender name with this provider. This month · {cfg.calls} calls ·
                ${Number(cfg.cost || 0).toFixed(4)} · {cfg.unpriced} unpriced
              </p>
            </>
          )}
          {cfg.demo && <p>Offline simulation · No credentials required</p>}
          <button className="primary" disabled={busy}>
            Save draft settings
          </button>
        </form>
      )}
      {note && <p role="status">{note}</p>}
    </div>
  );
}
export default function Drafts({
  api,
  user,
  initial,
  clear,
  schedule,
}: {
  api: API;
  user: R;
  initial: string;
  clear: () => void;
  schedule:()=>void;
}) {
  const [sid, open] = useState(initial),
    [list, set] = useState<R[]>([]),
    [query, filter] = useState(""),
    [err, fail] = useState(""),
    [loading, load] = useState(true);
  useEffect(() => {
    if (!sid) {
      load(true);
      api("drafts")
        .then((x) => set(x.rows))
        .catch((e) => fail(error(e)))
        .finally(() => load(false));
    }
  }, [sid, api]);
  if (sid)
    return (
      <Editor
        schedule={schedule}
        sid={sid}
        user={user}
        api={api}
        back={() => {
          clear();
          open("");
        }}
      />
    );
  const rows = list.filter((r) =>
    [r.company, r.headline, r.owner, r.state]
      .join(" ")
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <div className="dr">
      <div className="drRow">
        <p>
          Open a signal to prepare its first email and review the follow-ups.
        </p>
        <div className="drSearch">
          <Search />
          <input
            aria-label="Search drafts"
            placeholder="Search drafts"
            value={query}
            onChange={(e) => filter(e.target.value)}
          />
        </div>
      </div>
      <section className="panel drList">
        {err ? (
          <p role="alert">{err}</p>
        ) : loading ? (
          <p>Loading drafts…</p>
        ) : rows.length === 0 ? (
          <p>
            {list.length
              ? "No matching drafts."
              : "Open a signal in Signal Engine to start."}
          </p>
        ) : (
          rows.map((r) => (
            <button key={r.id} onClick={() => open(r.id)}>
              <span className="drIcon">
                <Mail />
              </span>
              <span>
                <b>{r.headline}</b>
                <small>
                  {r.company} · {r.owner}
                  {r.version ? " · v" + r.version : ""}
                </small>
              </span>
              <span className={"drBadge " + r.state}>{r.state}</span>
              <ChevronRight />
            </button>
          ))
        )}
      </section>
    </div>
  );
}
function Editor({
  sid,
  user,
  api,
  back,
  schedule,
}: {
  sid: string;
  user: R;
  api: API;
  back: () => void;
  schedule:()=>void;
}) {
  const url = "drafts/" + sid;
  const [x, set] = useState<R>(),
    [c, edit] = useState<R>(),
    [ref, choose] = useState<R>(),
    [q, search] = useState(""),
    [hits, show] = useState<R[]>(),
    [err, fail] = useState(""),
    [msg, say] = useState(""),
    [busy, wait] = useState(false),
    [reason, explain] = useState(""),
    [discard, drop] = useState(false),
    [preview, view] = useState(false);
  function accept(v: R) {
    set(v);
    edit(v.content);
    choose(v.reference);
    say(v.message || "");
    explain("");
    drop(false);
  }
  useEffect(() => {
    api(url)
      .then(accept)
      .catch((e) => fail(error(e)));
  }, [api, url]);
  const dirty = JSON.stringify(c) !== JSON.stringify(x?.content);
  useEffect(() => {
    function prevent(e: BeforeUnloadEvent) {
      if (dirty) e.preventDefault();
    }
    window.addEventListener("beforeunload", prevent);
    return () => window.removeEventListener("beforeunload", prevent);
  }, [dirty]);
  async function run(op: string, day?: number) {
    wait(true);
    fail("");
    say("");
    try {
      if (op === "search") {
        show((await api(url + "/projects?q=" + encodeURIComponent(q))).rows);
        return;
      }
      const response = await api(url + "/" + op, {
        version: x?.version,
        reason: reason.trim() || undefined,
        day,
        reviewed_project:
          op === "approve" && ref
            ? { title: ref.title, label: ref.label, permission: ref.permission }
            : undefined,
        content: ["generate", "discard"].includes(op) ? undefined : c,
      });
      if (response.error) fail(response.error);
      else {
        accept(response);
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    } catch (e) {
      fail(error(e));
    } finally {
      wait(false);
    }
  }
  function update(p: R) {
    edit({ ...c, ...p });
    fail("");
    say("");
  }
  const top = (
    <div className="drRow">
      <button
        className="drLink"
        onClick={() => {
          if (!dirty || confirm("Leave without saving edits?")) back();
        }}
      >
        <ArrowLeft />
        All drafts
      </button>
      {x && (
        <span className={"drBadge " + x.state}>
          {x.state}
          {x.version ? " · v" + x.version : ""}
        </span>
      )}
    </div>
  );
  if (!x)
    return (
      <div className="dr">
        {top}
        <p>{err || "Loading evidence…"}</p>
      </div>
    );
  const s = x.signal,
    locked = ["Approved", "Discarded"].includes(x.state),
    started = x.state === "In review",
    read = locked || started,
    service =
      x.services.find((v: R) => v.id === c?.service_id) || x.services[0],
    project = ref || x.projects[0],
    ok = !x.blockers.length && !x.stale,
    canApprove = ["Manager", "Executive"].includes(user.role),
    needsReason = c && c.service_id !== x.content?.service_id,
    greeting = x.contact ? "Hello " + x.contact.full_name + "," : "",
    intro = x.referrer?x.referrer+" suggested I contact you.":s.kind==="Reactivation" ? "I’m following up on “"+s.headline+"” ("+s.event_date+")." : s.kind==="Partner pitch" ? "I’m writing to explore "+x.partner.model.toLowerCase()+" for "+x.partner.offering+"." : "I’m writing about “" + s.headline + "” (" + s.event_date + ").",
    clientLabel =
      project?.permission === "Anonymise"
        ? project.label
            .replace(/^A company in /, "a company in ")
            .replace(
              /in (United Kingdom|United States|USA|UK|Netherlands|Philippines|UAE|United Arab Emirates)$/i,
              "in the $1",
            )
        : project?.label,
    pitch = service ? service.title + " — " + service.wording : "",
    citation = s.kind==="Reactivation"?"":project
      ? "We completed “" + project.title + "” for " + clientLabel + "."
      : "",
    parts = c ? [intro, [c.question, pitch, citation].join(" "), c.ask] : [],
    words = count([greeting, ...parts, x.signoff, x.sender].join(" ")),
    bad =
      !!c &&
      (words >= 150 ||
        count(c.subject) >= 8 ||
        !c.subject.trim() ||
        c.steps.some((v: R) => count(v.body) >= 80 || !v.body.trim())),
    checks = dirty ? [] : x.checks || [];
  function tile(p: R) {
    const selected = project?.id === p.id;
    return (
      <div key={p.id} className={"drProject" + (selected ? " chosen" : "")}>
        <div className="drRow">
          <small>
            {p.score != null
              ? Number(p.score).toFixed(1) + "% match"
              : s.kind==="Reactivation"?"Relationship history":"Project Database"}
          </small>
          <button
            disabled={!c || read || selected || !ok}
            onClick={() => {
              choose(p);
              update({ project_id: p.id });
            }}
            className="drLink"
          >
            {selected ? (
              <>
                <Check />
                Selected
              </>
            ) : (
              "Use this"
            )}
          </button>
        </div>
        <b>{p.title}</b>
        <small>
          {p.label} · {p.permission}
        </small>
      </div>
    );
  }
  const step = (v: R, i: number) => {
    const approved = x.approved.includes(v.day) || x.approved.includes(-1),
      fixed = locked || approved;
    return (
      <details className="drStep" key={v.day}>
        <summary>
          Day {v.day}{" "}
          <span>
            {v.channel} {approved ? "· Approved" : ""}
          </span>
        </summary>
        <label>
          Channel
          <select
            disabled={fixed}
            value={v.channel}
            onChange={(e) =>
              update({
                steps: c!.steps.map((a: R, j: number) =>
                  i === j ? { ...v, channel: e.target.value } : a,
                ),
              })
            }
          >
            <option>Email</option>
            <option disabled={!x.callable}>AI call</option><option>Manual task</option>
          </select>
        </label>
        {!x.callable && (
          <small>
            Calls require country clearance. Review non-email steps in Operations after scheduling.
          </small>
        )}
        <label>
          Follow-up · {count(v.body)}/79 words
          <textarea
            rows={3}
            value={v.body}
            readOnly={fixed}
            onChange={(e) =>
              update({
                steps: c!.steps.map((a: R, j: number) =>
                  i === j ? { ...v, body: e.target.value } : a,
                ),
              })
            }
          />
        </label>
        {started && !approved && canApprove && (
          <button
            className="secondary"
            disabled={bad || busy || !ok}
            onClick={() => run("approve", v.day)}
          >
            Approve day {v.day}
          </button>
        )}
      </details>
    );
  };
  const feedback = (
    <>
      {err && (
        <p className="drWarn" role="alert">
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
  return (
    <div className="dr">
      {top}
      <div className="drRow">
        <div>
          <h2>{s.headline}</h2>
          <p>
            {s.company} · {s.event_date} ·{" "}
            <a href={s.links[0]} target="_blank" rel="noreferrer">
              {x.partner?"Source":"Signal source"} ↗
            </a>
          </p>
        </div>
      </div>
      {feedback}
      {x.approved.length>0 && !x.stale && <div className="drRow"><p>The first approver can schedule delivery from their own mailbox.</p><button className="secondary" onClick={schedule}>Open sequences</button></div>}
      {x.blockers.map((b: string) => (
        <p key={b} className="drWarn">
          {b}
        </p>
      ))}
      {x.stale && (
        <p className="drWarn">
          The evidence changed. Generate a fresh draft before approval.
        </p>
      )}
      <fieldset disabled={busy}>
        <div className="drGrid">
          <div>
            <section className="panel">
              <div className="drRow">
                <h3>
                  <FilePenLine />
                  First email
                </h3>
                {c && (
                  <button className="drLink" onClick={() => view(!preview)}>
                    {preview ? "Edit fields" : "Preview email"}
                  </button>
                )}
              </div>
              <p>
                From · {x.sender}
                {x.contact && (
                  <>
                    <br />
                    To · {x.contact.full_name} &lt;{x.contact.email}&gt; ·{" "}
                    {x.contact.title}
                  </>
                )}
              </p>
              {!c ? (
                <>
                  <p>
                    {x.enabled
                      ? s.kind==="Reactivation"?"Draft a personal email and two follow-ups using this conversation.":"Generate a first email and eight short follow-ups from the evidence shown here."
                      : "An Admin can enable generation under Settings → Email drafting."}
                  </p>
                </>
              ) : (
                <>
                  <label>
                    Subject · {count(c.subject)}/7 words
                    <input
                      aria-label="Subject"
                      value={c.subject}
                      readOnly={read || preview}
                      onChange={(e) => update({ subject: e.target.value })}
                    />
                  </label>
                  <div className="drPaper">
                    <p>{greeting}</p>
                    {preview || read ? (
                      <>
                        {parts.map((p, i) => (
                          <p key={i}>{p}</p>
                        ))}
                      </>
                    ) : (
                      <>
                        <p>{intro}</p>
                        <label>
                          Decision question
                          <textarea
                            aria-label="Decision question"
                            rows={2}
                            value={c.question}
                            onChange={(e) =>
                              update({ question: e.target.value })
                            }
                          />
                        </label>
                        <p>{pitch}</p>
                        <p className="drCitation">{citation}</p>
                        <label>
                          20-minute call request
                          <textarea
                            rows={2}
                            value={c.ask}
                            onChange={(e) => update({ ask: e.target.value })}
                          />
                        </label>
                      </>
                    )}
                    <p>
                      {x.signoff && (
                        <>
                          {x.signoff}
                          <br />
                        </>
                      )}
                      {x.sender}
                    </p>
                  </div>
                  <small>
                    {words}/149 words with signature · {x.model} ·{" "}
                    {dirty ? "Unsaved changes" : "Saved"}
                  </small>
                </>
              )}
              {!c || x.stale || x.state === "Discarded" ? (
                <button
                  className="primary"
                  disabled={!x.enabled || !!x.blockers.length}
                  onClick={() => run("generate")}
                >
                  <Sparkles />
                  {busy ? "Generating…" : "Generate draft"}
                </button>
              ) : null}
            </section>
            {c && (
              <>
                {c.steps.length>0 && (<section className="panel">
                  <h3>
                    <Mail />
                    Follow-up sequence
                  </h3>
                  <p>
                    {x.per_step
                      ? "Approve each email separately."
                      : "One approval covers all "+(1+c.steps.length)+" emails."}{" "}
                    Same thread, only while there is no reply.
                  </p>
                  {c.steps.map(step)}
                </section>)}
                {!locked && (
                  <section className="panel">
                    <h3>Review decision</h3>
                    <p>
                      No email will be sent. Approval records your name and the
                      time.
                    </p>
                    {bad && (
                      <p role="alert">
                        Check subject, body and follow-up lengths.
                      </p>
                    )}
                    {!canApprove && (
                      <p>Only Executives and Managers can approve.</p>
                    )}
                    {(discard || needsReason) && (
                      <label>
                        {discard
                          ? "Reason for discarding"
                          : "Reason for changing service"}
                        <input
                          maxLength={500}
                          value={reason}
                          onChange={(e) => explain(e.target.value)}
                        />
                      </label>
                    )}
                    <div className="drButtons">
                      {discard ? (
                        <>
                          <button
                            className="secondary"
                            onClick={() => drop(false)}
                          >
                            Cancel
                          </button>
                          <button
                            className="primary"
                            disabled={!reason.trim()}
                            onClick={() => run("discard")}
                          >
                            Confirm discard
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            className="drLink"
                            onClick={() => {
                              drop(true);
                              explain("");
                            }}
                          >
                            Discard
                          </button>
                          <button
                            className="secondary"
                            disabled={!ok || (needsReason && !reason.trim())}
                            onClick={() => run("save")}
                          >
                            Save & check
                          </button>
                          {!started && canApprove && (
                            <button
                              className="primary"
                              disabled={
                                bad || !ok || (needsReason && !reason.trim())
                              }
                              onClick={() =>
                                run("approve", x.per_step ? 0 : -1)
                              }
                            >
                              <Check />
                              {x.per_step
                                ? "Approve first email"
                                : c.steps.length?"Approve sequence":"Approve touch"}
                            </button>
                          )}
                        </>
                      )}
                    </div>
                    {feedback}
                  </section>
                )}
              </>
            )}
          </div>
          <div>
            <section className="panel">
              <h3>
                <BookOpen />
                Live references
              </h3>
              {service && (
                <>
                  <label>
                    Catalogue service
                    <select
                      value={service.id}
                      disabled={read || !ok || !c}
                      onChange={(e) => update({ service_id: e.target.value })}
                    >
                      {x.services.map((v: R) => (
                        <option key={v.id} value={v.id}>
                          {v.title}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p>{service.pitch}</p>
                </>
              )}
              <h4>{s.kind==="Reactivation"?"Previous discussion":"Matched projects"}</h4>
              {project &&
                !x.projects.some((p: R) => p.id === project.id) &&
                tile(project)}
              {x.projects.map(tile)}
              {c && s.kind!=="Reactivation" && !read && (
                <>
                  <form
                    className="drSearch"
                    onSubmit={(e) => {
                      e.preventDefault();
                      run("search");
                    }}
                  >
                    <input
                      value={q}
                      onChange={(e) => search(e.target.value)}
                      placeholder="Search all projects"
                      aria-label="Search all projects"
                    />
                    <button aria-label="Search projects">
                      <Search />
                    </button>
                  </form>
                  {hits && (
                    <>
                      <button
                        className="drLink"
                        onClick={() => show(undefined)}
                      >
                        Clear results
                      </button>
                      {hits.length ? (
                        hits.map(tile)
                      ) : (
                        <p>No permitted matches.</p>
                      )}
                    </>
                  )}
                </>
              )}
            </section>
            {c && (
              <section className="panel">
                <h3>
                  <ShieldCheck />
                  Evidence checks
                </h3>
                {dirty && <p>Save or approve to check your changes.</p>}
                {checks.map((a: R, i: number) => (
                  <p className={a.ok ? "drPass" : "drWarn"} key={i}>
                    {a.ok ? "✓ " : ""}
                    {a.text}
                  </p>
                ))}
                <small>
                  Checks cover linked records, wording and format. Review
                  meaning before approving.
                </small>
              </section>
            )}
            {!!x.history.length && (
              <section className="panel">
                <h3>
                  <History />
                  Activity
                </h3>
                {x.history.map((a: R) => (
                  <div className="drLog" key={a.version}>
                    <b>
                      v{a.version} · {a.action}
                    </b>
                    <small>
                      {a.actor} · {stamp(a.at)}
                    </small>
                    {a.reason && <p>{a.reason}</p>}
                  </div>
                ))}
              </section>
            )}
          </div>
        </div>
      </fieldset>
    </div>
  );
}
