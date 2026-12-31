"use client";
import { FormEvent, useEffect, useState } from "react";
import {
  CalendarClock,
  MailCheck,
  RefreshCw,
  ShieldCheck,
  Inbox,
  Clock,
  ArrowRight,
} from "lucide-react";
type R = Record<string, any>;
type API = (path: string, body?: object) => Promise<any>;
type Props = { api: API; user: R; settings?: boolean };
const display = (s?: string) =>
  s
    ? new Date(s).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";
const openStates = ["Active", "Queued", "Waiting", "Review"];
const hh = (n: number) => String(n).padStart(2, "0") + ":00";
export default function Mail({ api, user, settings = false }: Props) {
  const [data, set] = useState<R>(),
    [busy, wait] = useState(false),
    [err, fail] = useState(""),
    [note, say] = useState(""),
    [tab, select] = useState("Schedule"),
    [provider, pick] = useState("Gmail"),
    [ready, choose] = useState(""),
    [search, filter] = useState(""),
    [expanded, show] = useState("");
  async function run(op = "", body?: object) {
    wait(true);
    fail("");
    say("");
    try {
      if (op) {
        const res = await api("mail/" + op, body || {});
        if (res.url) {
          location.assign(res.url);
          return;
        }
        say(res.message);
        if (op === "queue") {
          choose("");
          select("Activity");
        }
        if (op === "connect") pick("Gmail");
      }
      set(await api("mail"));
    } catch (e) {
      fail(e instanceof Error ? e.message : "Check your connection.");
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    run();
    const result = new URLSearchParams(location.search).get("mail");
    if (!settings && result) {
      select("Mailbox");
      say(
        result === "connected"
          ? "Mailbox connected"
          : "Connection failed. Check your OAuth permissions and mailbox settings.",
      );
      history.replaceState(null, "", location.pathname);
    }
  }, []);
  function submit(op: string, e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      d: R = Object.fromEntries(f);
    if (op === "policy") {
      d.version = data!.policy.version;
      d.enabled = f.has("enabled");
      d.days = d.days.split(",").map(Number);
    }
    if (op === "connect") {
      d.provider = provider;
      if (d.port) d.port = Number(d.port);
      d.signature = d.signature || null;
    }
    if (op === "queue")
      Object.assign(d, {
        signal_id: chosen.id,
        version: chosen.version,
        mailbox_version: box.version,
        policy_version: p.version,
      });
    if (
      op === "block" &&
      !confirm("Suppress this address or domain across every workspace?")
    )
      return;
    run(op, d);
  }
  if (!data)
    return (
      <div className="panel dr">
        <p>{err || "Loading mail settings…"}</p>
      </div>
    );
  const p = data.policy,
    box = data.mailbox,
    chosen = data.ready.find((x: R) => x.id === ready),
    demo = data.demo,
    admin = user.role === "Admin";
  const disabled =
    !p.enabled ||
    !box ||
    box.paused ||
    !Object.values(box.records).every(Boolean);
  const notice = (
    <>
      {err && (
        <p role="alert" className="drWarn">
          {err}
        </p>
      )}
      {note && (
        <p role="status" className="drNote">
          {note}
        </p>
      )}
    </>
  );
  const refresh = (
    <button type="button" className="drLink" onClick={() => run()}>
      <RefreshCw />
      Refresh
    </button>
  );
  const limits = (
    <div className="mqLimits">
      <span>
        <MailCheck />
        {box?.used || 0} of {p.daily} today
      </span>
      <span>
        <Clock />
        {p.gap} min gap
      </span>
      <span>
        <CalendarClock />
        {hh(p.start)}–{hh(p.end)} recipient time
      </span>
    </div>
  );
  if (settings)
    return (
      <section className="dr panel mq">
        <h2>Mail delivery</h2>
        <p>
          Limits apply separately to each mailbox. The daily counter resets at
          midnight in the workspace time zone.
        </p>
        <fieldset disabled={busy}>
          <form key={p.version} onSubmit={(e) => submit("policy", e)}>
            <div className="drPair">
              {[
                ["daily", "Daily limit", 1, 500],
                ["gap", "Minimum gap in minutes", 1, 1440],
                ["start", "Start hour", 0, 23],
                ["end", "End hour", 1, 24],
              ].map(([k, label, min, max]) => (
                <label key={k}>
                  {label}
                  <input
                    required
                    type="number"
                    name={String(k)}
                    min={min}
                    max={max}
                    defaultValue={p[k]}
                  />
                </label>
              ))}
            </div>
            <label>
              Follow-up days after first delivery
              <input name="days" required defaultValue={p.days.join(", ")} />
            </label>
            <label>
              Opt-out line
              <input
                name="footer"
                defaultValue={p.footer}
                required
                maxLength={250}
              />
            </label>
            <label className="drTick">
              <input
                type="checkbox"
                name="enabled"
                defaultChecked={p.enabled}
              />
              {demo
                ? "Enable simulated delivery"
                : "Enable live delivery for queued messages"}
            </label>
            <p>
              Changing the opt-out line holds existing queues for review. The
              full deliverability guard is still pending. Keep delivery at low
              volume.
            </p>
            <button className="primary">Save delivery settings</button>
          </form>
        </fieldset>
        {notice}
      </section>
    );
  const filtered = data.sequences.filter((s: R) =>
    [s.subject, s.recipient, s.state, s.owner]
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  function activity(s: R) {
    const active = openStates.includes(s.state),
      next = s.steps.find((v: R) => v.state === "Pending"),
      sent = s.steps.filter((v: R) => v.state === "Sent").length;
    return (
      <section key={s.id} className="panel">
        <div className="drRow">
          <h3>{s.subject}</h3>
          <span className={"drBadge " + (active ? "Draft" : "Approved")}>
            {s.state}
          </span>
        </div>
        <p>
          {s.owner} → {s.recipient} · {s.zone}
        </p>
        <div className="mqTrack">
          {s.steps.map((v: R) => (
            <span
              key={v.day}
              className={v.state}
              title={v.state + " · " + display(v.sent || v.due)}
            >
              D{v.day}
            </span>
          ))}
        </div>
        <p>
          {sent} of {s.steps.length} sent{" "}
          {active && next?.due && " · Next eligible " + display(next.due)}
        </p>
        {s.reason && <p className={active ? "drWarn" : "drNote"}>{s.reason}</p>}
        {s.replies?.map((r: R, i: number) => (
          <div key={i} className="drNote">
            <b>
              {r.kind} · {display(r.at)}
            </b>
            <div>{r.excerpt}</div>
          </div>
        ))}
        <div className="drRow">
          <button
            className="drLink"
            onClick={() => show(expanded === s.id ? "" : s.id)}
          >
            {expanded === s.id ? "Hide schedule" : "View schedule"}
          </button>
          {active && (
            <button
              className="secondary"
              onClick={() => {
                if (confirm("Stop all remaining steps for this recipient?"))
                  run("stop/" + s.id);
              }}
            >
              Stop sequence
            </button>
          )}
        </div>
        {expanded === s.id &&
          s.steps.map((v: R) => (
            <div key={v.day} className="drLog">
              <b>
                Day {v.day} · {v.state}
              </b>
              <small>
                {v.sent
                  ? "Sent " + display(v.sent)
                  : v.due
                    ? "Due " + display(v.due)
                    : "Relative to first send"}
              </small>
              {v.mid && <small>{v.mid}</small>}
            </div>
          ))}
        {active && demo && (
          <div className="drButtons">
            <small>Simulation</small>
            {["Next send", "Reply", "Bounce", "Opt out"].map((action) => (
              <button
                className="secondary"
                key={action}
                onClick={() => run("simulate", { id: s.id, action })}
              >
                {action}
              </button>
            ))}
          </div>
        )}
      </section>
    );
  }
  return (
    <div className="dr mq">
      <fieldset disabled={busy}>
        <div className="drRow">
          <div className="mqTabs">
            {[
              ...(admin ? [] : ["Schedule", "Activity", "Mailbox"]),
              ...(user.platform_admin ? ["Suppression"] : []),
            ].map((n) => (
              <button
                key={n}
                aria-pressed={n === tab}
                onClick={() => select(n)}
              >
                {n}
                {n === "Schedule" && " · " + data.ready.length}
              </button>
            ))}
          </div>
          {refresh}
        </div>
        {notice}
        {demo && (
          <p className="drNote">
            Offline simulation · No real connections or messages
          </p>
        )}
        {admin || tab === "Suppression" ? (
          <>
            {user.platform_admin && (
              <>
                <section className="panel">
                  <h3>
                    <ShieldCheck />
                    Platform suppression
                  </h3>
                  <p>
                    Addresses and domains on this list are blocked in every
                    workspace. Domains include their subdomains.
                  </p>
                  <form onSubmit={(e) => submit("block", e)}>
                    <div className="drPair">
                      <label>
                        Email or domain
                        <input
                          name="target"
                          placeholder="example.org"
                          required
                        />
                      </label>
                      <label>
                        Reason
                        <input name="reason" required maxLength={300} />
                      </label>
                    </div>
                    <button className="primary">Add to suppression list</button>
                  </form>
                </section>
                <section className="panel">
                  <h3>Blocked addresses and domains</h3>
                  {!data.blocks.length && <p>No suppression entries.</p>}
                  {data.blocks.map((s: R) => (
                    <div key={s.target} className="drLog">
                      <b>{s.target}</b>
                      <small>
                        {s.reason} · {display(s.recorded_at)}
                      </small>
                    </div>
                  ))}
                </section>
              </>
            )}
            {!user.platform_admin && (
              <p>
                Delivery settings are available under Settings. A Platform Admin
                manages suppression.
              </p>
            )}
          </>
        ) : (
          <>
            {limits}
            {!p.enabled && (
              <p className="drWarn">
                Delivery is disabled in workspace settings.
              </p>
            )}
            {box?.problem && <p className="drWarn">{box.problem}</p>}
            {tab === "Schedule" && (
              <>
                <section className="panel">
                  <div className="drRow">
                    <h3>
                      <Inbox />
                      Approved by you
                    </h3>
                    <button
                      className="drLink"
                      onClick={() => select("Mailbox")}
                    >
                      {box ? box.address : "Connect mailbox"}
                      <ArrowRight />
                    </button>
                  </div>
                  <p>
                    Choose a draft to review delivery. Approval alone does not
                    start a sequence.
                  </p>
                  {!data.ready.length && (
                    <p className="drNote">
                      No approved emails waiting. Approve your first email in
                      Drafts.
                    </p>
                  )}
                  {data.ready.map((r: R) => (
                    <button
                      key={r.id}
                      className="mqChoice"
                      aria-pressed={ready === r.id}
                      onClick={() => choose(r.id)}
                    >
                      <span>
                        <b>{r.subject}</b>
                        <small>
                          {r.company} · {r.recipient}
                        </small>
                      </span>
                      <span className="drLink">
                        Review <ArrowRight />
                      </span>
                    </button>
                  ))}
                </section>
                {chosen && (
                  <section className="panel">
                    <h3>{chosen.subject}</h3>
                    <p>
                      From · {box?.address || "No connected mailbox"}
                      <br />
                      To · {chosen.recipient}
                      <br />
                      Approval · {display(chosen.approved_at)}
                    </p>
                    <div className="drPaper">
                      <p>
                        {[chosen.body, box?.signature, p.footer]
                          .filter(Boolean)
                          .join("\n\n")}
                      </p>
                    </div>
                    <form key={chosen.id} onSubmit={(e) => submit("queue", e)}>
                      <label>
                        Recipient time zone
                        <select name="zone" required defaultValue="">
                          <option value="" disabled>
                            Select the recipient’s time zone
                          </option>
                          {data.zones.map((z: string) => (
                            <option key={z}>{z}</option>
                          ))}
                        </select>
                      </label>
                      <p>
                        {chosen.single?"One email at the next eligible time.":<>First email at the next eligible time. Follow-ups on days {p.days.slice(0,chosen.count).join(", ")}. Each step requires approval.</>}
                        Any reply, bounce or opt-out stops the sequence.
                      </p>
                      {disabled && (
                        <p className="drWarn">
                          Check delivery settings and mailbox health before
                          scheduling.
                        </p>
                      )}
                      <button disabled={disabled} className="primary">
                        <CalendarClock />
                        {demo ? "Queue simulation" : "Queue delivery"}
                      </button>
                    </form>
                    {notice}
                  </section>
                )}
              </>
            )}
            {tab === "Activity" && (
              <>
                <div className="drRow">
                  <h3>Delivery history</h3>
                  <input
                    className="mqSearch"
                    placeholder="Filter by contact or status"
                    aria-label="Filter sequences"
                    value={search}
                    onChange={(e) => filter(e.target.value)}
                  />
                </div>
                <small>
                  Times shown in your browser’s local zone. Working hours use
                  the recipient’s zone.
                </small>
                {filtered.length ? (
                  filtered.map(activity)
                ) : (
                  <section className="panel">No matching sequences.</section>
                )}
              </>
            )}
            {tab === "Mailbox" && (
              <section className="panel">
                <h3>
                  <MailCheck />
                  Your mailbox
                </h3>
                {box ? (
                  <>
                    <p>
                      {box.provider} · {box.address} ·{" "}
                      {box.paused ? "Paused" : "Connected"}
                    </p>
                    <p>
                      Last inbox check · {display(box.synced_at)}
                      <br />
                      DNS checked · {display(box.checked_at)}
                    </p>
                    {Object.keys(box.records).map((k) => (
                      <div key={k} className="drLog">
                        <b>
                          {k} ·{" "}
                          {box.records[k] ? "Record found" : "Check failed"}
                        </b>
                        {!box.records[k] && (
                          <p>
                            Check the {k} TXT record{" "}
                            {k === "DKIM"
                              ? "for selector " + box.selector
                              : "on your sending domain"}{" "}
                            with your mail administrator.
                          </p>
                        )}
                      </div>
                    ))}
                    <p>
                      Reply-to · {box.reply_to}
                      <br />
                      {box.signature}
                    </p>
                    <div className="drButtons">
                      <button
                        className="drLink"
                        onClick={() => {
                          if (
                            confirm(
                              "Disconnect this mailbox and stop all remaining messages?",
                            )
                          )
                            run("account/disconnect");
                        }}
                      >
                        Disconnect
                      </button>
                      <button
                        className="secondary"
                        onClick={() => run("account/check")}
                      >
                        Recheck DNS
                      </button>
                      <button
                        className="primary"
                        onClick={() =>
                          run("account/" + (box.paused ? "resume" : "pause"))
                        }
                      >
                        {box.paused ? "Resume" : "Pause"} mailbox
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <p>
                      Connect {user.email} to send your approved mail and
                      monitor replies. Credentials are stored encrypted. Use a
                      mailbox with IMAP and SMTP submission enabled.
                    </p>
                    <form onSubmit={(e) => submit("connect", e)}>
                      <label>
                        Mail provider
                        <select
                          value={provider}
                          onChange={(e) => pick(e.target.value)}
                        >
                          <option value="Gmail">Gmail · Google OAuth</option>
                          <option value="Microsoft">
                            Outlook / Microsoft 365 · Microsoft OAuth
                          </option>
                          <option value="SMTP">Other · SMTP and IMAP</option>
                        </select>
                      </label>
                      {provider === "SMTP" && !demo && (
                        <>
                          <div className="drPair">
                            <label>
                              SMTP server
                              <input
                                required
                                name="smtp"
                                placeholder="smtp.example.org"
                              />
                            </label>
                            <label>
                              SMTP encryption
                              <select name="port">
                                <option value="587">STARTTLS · 587</option>
                                <option value="465">TLS · 465</option>
                              </select>
                            </label>
                          </div>
                          <label>
                            IMAP server · TLS 993
                            <input
                              required
                              name="imap"
                              placeholder="imap.example.org"
                            />
                          </label>
                          <label>
                            App password
                            <input
                              type="password"
                              name="password"
                              autoComplete="new-password"
                              required
                            />
                          </label>
                        </>
                      )}
                      <div className="drPair">
                        <label>
                          DKIM selector
                          <input
                            name="selector"
                            required
                            placeholder="Ask your mail administrator"
                            defaultValue={demo ? "demo" : ""}
                          />
                        </label>
                        <label>
                          Reply-to · monitored inbox
                          <input name="reply_to" value={user.email} readOnly />
                        </label>
                      </div>
                      <label>
                        Signature details
                        <textarea
                          name="signature"
                          maxLength={500}
                          placeholder="Optional title or contact details below your name"
                        />
                      </label>
                      {provider !== "SMTP" && !data.providers[provider] && (
                        <p className="drWarn">
                          An administrator must configure this OAuth application
                          on the server.
                        </p>
                      )}
                      <button
                        disabled={
                          provider !== "SMTP" && !data.providers[provider]
                        }
                        className="primary"
                      >
                        Connect mailbox
                      </button>
                    </form>
                  </>
                )}
              </section>
            )}
          </>
        )}
      </fieldset>
    </div>
  );
}
