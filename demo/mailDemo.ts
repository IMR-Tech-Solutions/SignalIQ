// All messages, accounts and timestamps here are local simulations.
import { records, offlineDrafts } from "./draftsDemo";
import { contacts } from "./masterDemo";
type R = Record<string, any>;
const now = () => new Date().toISOString();
const offsets = [0, 3, 7, 12, 18, 25, 33, 42, 52];
let policy: R = {
  daily: 50,
  gap: 3,
  start: 9,
  end: 17,
  days: offsets.slice(1),
  version: 0,
  enabled: true,
  footer: "To opt out of future emails, reply with “unsubscribe”.",
};
const boxes = new Map<string, R>(),
  sequences: R[] = [],
  blocks: R[] = [];
function connect(id: string, email: string, d: R = {}) {
  boxes.set(id, {
    address: email,
    provider: d.provider || "Gmail",
    signature: d.signature || "",
    selector: d.selector || "demo",
    reply_to: email,
    records: { SPF: true, DKIM: true, DMARC: true },
    checked_at: now(),
    synced_at: now(),
    version: 1,
    paused: false,
    used: 0,
  });
}
connect("2", "manager@example.com");
const active = (s: R) => ["Active", "Waiting", "Queued"].includes(s.state);
function halt(s: R, state: string, reason: string) {
  s.state = state;
  s.reason = reason;
  for (const step of s.steps)
    if (step.state === "Pending") step.state = "Cancelled";
}
function block(target: string, reason: string) {
  if (!blocks.some((b) => b.target === target))
    blocks.unshift({ target, reason, recorded_at: now() });
  for (const s of sequences)
    if (
      active(s) &&
      (s.recipient === target ||
        s.recipient.endsWith("@" + target) ||
        s.recipient.endsWith("." + target))
    )
      halt(s, "Suppressed", reason);
}
function ready(u: R) {
  return [...records].flatMap(([id, r]) => {
    if (
      !r.approved.length ||
      r.approver !== u.id ||
      sequences.some((s) => s.signal_id === id && s.version === r.initial)
    )
      return [];
    const x = offlineDrafts("drafts/" + id, undefined, u);
    if (!x.content || x.stale) return [];
    const c = x.content,
      p = x.reference,
      v = x.services.find((v: R) => v.id === c.service_id);
    const client =
      p.permission === "Anonymise"
        ? p.label
            .replace("A company in ", "a company in ")
            .replace("in United Kingdom", "in the United Kingdom")
        : p.label;
    const body = [
      "Hello " + x.contact.full_name + ",",
      x.signal.kind==="Partner pitch"?"I’m writing to explore "+x.partner.model.toLowerCase()+" for "+x.partner.offering+".":
      "I’m writing about “" +
        x.signal.headline +
        "” (" +
        x.signal.event_date +
        ").",
      c.question +
        " " +
        v.title +
        " — " +
        v.wording +
        " We completed “" +
        p.title +
        "” for " +
        client +
        ".",
      c.ask,
      x.sender,
    ].join("\n\n");
    return [
      {
        id,
        version: r.initial,
        single: !c.steps.length,
        recipient: x.contact.email,
        body,
        subject: c.subject,
        company: x.signal.company,
        approved_at: r.approved_at,
      },
    ];
  });
}
export function offlineMail(path: string, d: R = {}, u: R) {
  const [, op, key] = path.split("/");
  const mailbox = boxes.get(u.id);
  const seq = sequences.find((s) => s.id === (key || d.id));
  if (!op)
    return structuredClone({
      demo: true,
      policy,
      mailbox,
      ready: ready(u),
      sequences: sequences.filter(
        (s) => u.role === "Manager" || s.sender === u.id,
      ),
      blocks: u.platform_admin ? blocks : [],
      providers: { Gmail: true, Microsoft: true },
      zones: ["UTC", ...Intl.supportedValuesOf("timeZone")],
    });
  if (op === "policy" && u.role === "Admin") {
    if (
      d.days.length !== 8 ||
      d.days.some(
        (n: number, i: number) =>
          !Number.isInteger(n) ||
          n < 1 ||
          n > 365 ||
          (i > 0 && n <= d.days[i - 1]),
      ) ||
      Number(d.start) >= Number(d.end) ||
      !/unsubscribe|opt[ -]?out/i.test(d.footer)
    )
      throw Error("Check hours, eight increasing offsets and opt-out text.");
    policy = {
      ...d,
      daily: +d.daily,
      gap: +d.gap,
      start: +d.start,
      end: +d.end,
      version: policy.version + 1,
    };
  } else if (op === "block" && u.platform_admin)
    block(d.target.toLowerCase().trim(), d.reason);
  else if (op === "connect") connect(u.id, u.email, d);
  else if (op === "account" && mailbox) {
    if (key === "disconnect") {
      boxes.delete(u.id);
      sequences
        .filter((s) => active(s) && s.sender === u.id)
        .forEach((s) => halt(s, "Stopped", "Disconnected"));
    }
    if (key === "pause" || key === "resume") mailbox.paused = key === "pause";
    if (key === "check") mailbox.checked_at = now();
  } else if (op === "queue") {
    const a = ready(u).find((x) => x.id === d.signal_id);
    if (!a || !policy.enabled || !mailbox || mailbox.paused)
      throw Error("Check approval and mailbox.");
    if (
      blocks.some(
        (b) =>
          a.recipient === b.target ||
          a.recipient.endsWith("@" + b.target) ||
          a.recipient.endsWith("." + b.target),
      )
    )
      throw Error("Recipient suppressed.");
    const start = Date.now();
    const steps = (a.single?[0]:[0, ...policy.days]).map((day, i) => ({
      day,
      state: i ? "Pending" : "Sent",
      due: new Date(start + day * 86400000).toISOString(),
      sent: i ? null : now(),
      mid: i ? null : "<demo-first@example.com>",
    }));
    sequences.unshift({
      ...a,
      signal_id: a.id,
      id: String(sequences.length + 1),
      zone: d.zone,
      state: a.single?"Completed":"Active",
      owner: u.name,
      sender: u.id,
      steps,
    });
    mailbox.used++;
    return {
      message:
        "First delivery simulated. Use Next send to advance the timeline.",
    };
  } else if (op === "stop" && seq) halt(seq, "Stopped", "Stopped by " + u.name);
  else if (op === "simulate" && seq && active(seq)) {
    if (d.action === "Next send") {
      const draft = records.get(seq.signal_id)!;
      const i = seq.steps.findIndex((v: R) => v.state === "Pending");
      const box = boxes.get(seq.sender);
      if (!box || box.paused || !policy.enabled)
        throw Error("Resume delivery first.");
      if (!draft.approved.includes(-1) && !draft.approved.includes(offsets[i]))
        throw Error("Approve this follow-up in Drafts first.");
      const step = seq.steps[i];
      step.sent = step.due;
      step.state = "Sent";
      step.mid = "<demo-" + i + "@example.com>";
      if (i === 8) seq.state = "Completed";
    } else {
      const kind =
        d.action === "Reply"
          ? "Replied"
          : d.action === "Bounce"
            ? "Bounced"
            : "Opted out";
      halt(seq, kind, "Simulated inbox event");
      seq.replies = [
        {
          kind,
          at: now(),
          excerpt:
            kind === "Replied"
              ? "Thanks for reaching out. Could we discuss the scope this week?"
              : kind === "Bounced"
                ? "Permanent delivery failure"
                : "Please unsubscribe me.",
        },
      ];
      if (kind !== "Replied") {
        block(seq.recipient, kind);
        const c = contacts.find((c) => c.email === seq.recipient);
        if (c) c.status = kind;
      }
    }
  } else throw Error("Action unavailable.");
  return { message: "Simulation updated" };
}
