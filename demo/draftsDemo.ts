import { offlineEngine, copies } from "./engineDemo";
import { signals, companies, insert } from "./masterDemo";
import { offlineContacts } from "./contactsDemo";
import { projects, ref } from "./projectsDemo";
type R = Record<string, any>;
const days = [3, 7, 12, 18, 25, 33, 42, 52];
export const records = new Map<string, R>();
let perStep = false,
  version = 0;
const today = new Date().toISOString().slice(0, 10);
const manager = { id: "2", name: "Demo Manager", role: "Manager" };
const source = "Fictional demo record";
insert("companies", {
  legal_name: "Demo Juniper",
  industry: "Healthcare",
  city: "Manchester",
  country: "United Kingdom",
  source,
});
const company_id = companies[companies.length - 1].id;
insert("contacts", {
  company_id,
  full_name: "Mira Shah",
  title: "Head of product",
  role: "Product",
  source,
  found: today,
  verified: today,
  verifier: "Demo",
  provider: "Manual",
  status: "Valid",
  email: "mira@example.com",
});
insert("signals", {
  company_id,
  kind: "New product launch",
  headline: "Portable monitor launch",
  event_date: today,
  source: "https://example.com/monitor",
  summary:
    "UK clinics evaluate portable patient monitors and hospital purchasing criteria.",
  confidence: "High",
  freshness: 90,
});
const sid = signals.find((x) => x.company_id === company_id)!.id;
offlineEngine("engine/" + sid + "/assess", {}, manager);
offlineEngine(
  "engine/" + sid + "/override",
  { recommendation: "Pursue", reason: "Other" },
  manager,
);
const link = "discovery/" + sid;
const contact = offlineContacts(link, undefined, manager) as R;
offlineContacts(
  link + "/decision",
  {
    action: "select",
    email: contact.rows[0].email,
    observation: contact.rows[0].observation,
  },
  manager,
);
const angles = [
  "Which clinical teams would you prioritise?",
  "How are you comparing buying criteria across sites?",
  "Would distributor interviews help test your assumptions?",
  "Which adoption barriers are worth investigating?",
  "Is procurement timing a factor for your team?",
  "How would you compare pilot locations?",
  "Would a short discussion of research scope help?",
  "Should I close the loop for now?",
];
function question(s: string, ask = false) {
  if (ask && !/20-minute call/i.test(s)) return false;
  return (
    /^[^\d.?!:;%\n]+\?$/.test(ask ? s.replace(/20-minute call/i, "call") : s) &&
    !/(guarantee|doubled|increased|generated|achieved|completed|tripled)/i.test(
      s,
    )
  );
}
export function offlineDrafts(path: string, d: R | undefined, u: R): R {
  const [route, query] = path.split("?"),
    [, id, op] = route.split("/");
  if (id === "settings") {
    if (u.role !== "Admin") throw Error("Admin required.");
    if (d) {
      perStep = d.per_step;
      version++;
    }
    return { demo: true, per_step: perStep, version };
  }
  if (!id)
    return {
      rows: [...copies]
        .filter(([, v]) => u.role !== "Executive" || v.work.owner_id === u.id)
        .map(([key, v]) => {
          const s = signals.find((x) => x.id === key)!;
          const r = records.get(key);
          return {
            id: key,
            headline: s.headline,
            company: companies.find((a) => a.id === s.company_id)?.legal_name,
            owner: v.work.owner,
            state: r?.state || "Not started",
            version: r?.version,
          };
        }),
    };
  const detail = offlineEngine("engine/" + id + "/open", {}, u) as R;
  const privatePitch=detail.signal.partner?.private;
  const all = projects.map(p=>ref(privatePitch&&p.permission!=="Do not reference"?{...p,permission:"Anonymise"}:p)).filter(Boolean) as R[];
  if(privatePitch)detail.projects=all.filter(p=>detail.projects.some((r:R)=>r.id===p.id));
  if (op === "projects") {
    const q = (new URLSearchParams(query).get("q") || "").toLowerCase();
    return {
      rows: all.filter((p) =>
        (p.title + " " + p.label).toLowerCase().includes(q),
      ),
    };
  }
  const { signal, work } = detail;
  const people = offlineContacts("discovery/" + id, undefined, u) as R;
  const contact = people.rows.find((r: R) =>
    ["Selected", "Risk accepted"].includes(r.next),
  );
  const ids = [
    ...new Set([
      work.service_id,
      ...(detail.fit?.result || []).map((r: R) => r.id),
    ]),
  ];
  const services = ids.flatMap((k) =>
    detail.services
      .filter((r: R) => r.id === k)
      .map((r: R) => ({
        id: r.id,
        title: r.title,
        pitch:
          r.id === work.service_id
            ? work.pitch
            : detail.fit.result.find((a: R) => a.id === r.id).pitch,
        wording: r.data["One-line description"] || r.data["Full description"],
      })),
  );
  const blockers = [];
  if (detail.decision !== "Pursue")
    blockers.push(
      signal.already_client
        ? "Cold outreach blocked for existing clients."
        : "Choose Pursue in Signal Engine.",
    );
  if (!contact) blockers.push("Select a verified contact first.");
  if (!services.length || !detail.projects.length)
    blockers.push("Assess fit and select a service with a permitted project.");
  const r = records.get(id) || {
    history: [],
    approved: [],
    version: 0,
    state: blockers.length ? "Pending" : "Ready",
  };
  const fingerprint = JSON.stringify([
    signal.headline,
    signal.event_date,
    work.version,
    contact?.observation,
    services,
  ]);
  const stale =
    r.content &&
    (blockers.length > 0 ||
      r.key !== fingerprint ||
      JSON.stringify(all.find((p) => p.id === r.content.project_id)) !==
        JSON.stringify(r.reference));
  let message = "";
  if (d) {
    if (d.version !== r.version) throw Error("Reopen the latest version.");
    if (op === "approve" && u.role === "Admin")
      throw Error("Manager or Executive required.");
    if (op === "discard") {
      if (!d.reason) throw Error("Add a reason.");
      Object.assign(r, {
        content: null,
        reference: null,
        approved: [],
        state: "Discarded",
        checks: [],
      });
    } else {
      if (blockers.length) throw Error(blockers[0]);
      if (op === "generate") {
        const content = {
          subject: signal.headline.split(" ").slice(0, 7).join(" "),
          question: signal.partner ? "Which upcoming project could we assess together?" : "Which buyer needs should guide the launch?",
          ask: "Would you have time for a 20-minute call next week?",
          steps: (signal.kind==="Partner touch"?[]:days).map((day, i) => ({
            day,
            channel: "Email",
            body: angles[i],
          })),
          service_id: services[0].id,
          project_id: detail.projects[0].id,
        };
        Object.assign(r, {
          key: fingerprint,
          per_step: signal.kind==="Partner touch"?false:perStep,
          content,
          approved: [],
          sender: u.name,
          state: "Draft",
        });
      } else {
        if (stale || r.state === "Approved")
          throw Error("Reopen the latest draft.");
        r.content = structuredClone(d.content);
      }
      const c = r.content;
      r.reference = all.find((p) => p.id === c.project_id);
      const test = (ok: boolean, text: string) => ({ ok, text });
      const ok =
        c.subject.trim().length &&
        c.subject.split(/\s+/).length < 8 &&
        c.subject
          .toLowerCase()
          .split(/\s+/)
          .every((w: string) => signal.headline.toLowerCase().includes(w));
      const valid =
        question(c.question) &&
        question(c.ask, true) &&
        !/(\bAI\b|SignalIQ|tools)/i.test(JSON.stringify(c));
      const steps =
        c.steps.every(
          (s: R) =>
            question(s.body) &&
            s.body.split(/\s+/).length < 80 &&
            s.channel === "Email",
        ) && new Set(c.steps.map((s: R) => s.body)).size === (signal.kind==="Partner touch"?0:8);
      r.checks = [
        test(
          !!ok,
          ok
            ? "Event · " + signal.event_date
            : "Use up to seven words from the event headline.",
        ),
        test(
          true,
          "Catalogue · " + services.find((s) => s.id === c.service_id)?.title,
        ),
        test(!!r.reference, "Completed study · " + r.reference?.label),
        test(
          valid,
          valid
            ? "Decision question and call request"
            : "Use a question without claims or figures and a 20-minute call request.",
        ),
        test(
          steps,
          steps
            ? (c.steps.length?"Eight follow-up questions":"Single touch")
            : "Check the eight follow-up questions.",
        ),
      ];
      if (!r.checks.every((a: R) => a.ok))
        message = "Saved for correction. Approval blocked by evidence checks.";
      else if (op === "approve") {
        if (!r.approved.length) {
          r.sender = u.name;
          r.approver = u.id;
          r.initial = r.version + 1;
          r.approved_at = new Date().toISOString();
        } else if (r.approver !== u.id)
          throw Error("The first approver must review this step.");
        r.approved.push(d.day);
        r.state =
          d.day === -1 || r.approved.length === 9 ? "Approved" : "In review";
        message = "Approval recorded · No email sent";
      } else message = "Draft saved";
    }
    r.version++;
    r.history.unshift({
      version: r.version,
      at: new Date().toISOString(),
      actor: u.name,
      action: message.startsWith("Approval")
        ? d.day === -1
          ? "Sequence approved"
          : d.day
            ? "Approved day " + d.day
            : "First email approved"
        : r.state,
      reason: d.reason,
    });
    records.set(id, r);
  }
  const hidden = stale && op !== "generate" && op !== "discard";
  return structuredClone({
    signal,partner:signal.partner,
    contact,
    services,
    projects: detail.projects,
    blockers,
    enabled: true,
    callable: false,
    signoff: "",
    model: "Offline simulation",
    per_step: signal.kind==="Partner touch"?false:perStep,
    ...r,
    stale: hidden,
    content: hidden ? null : r.content,
    sender: r.approved.length ? r.sender : u.name,
    message,
  });
}
