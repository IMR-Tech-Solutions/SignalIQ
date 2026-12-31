import seed from "../backend/partner_seed.json";
import { entries } from "./profileDemo";
import { companies, contacts, signals, insert } from "./masterDemo";
import { copies } from "./engineDemo";
import { matches } from "./projectsDemo";
type R = Record<string, any>;
const day = (n = 0) =>
  new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
const today = day(),
  rows: R[] = [];
let plan: R = structuredClone(seed),
  version = 1;
const services = () =>
  entries.filter((e) => e.active && e.section === "Services");
const category = (p: R) => plan.categories.find((c: R) => c.id === p.category);
function add(v: R, stage = "Identify") {
  const domain = new URL(
    "https://" + v.domain.replace(/^https?:\/\//, ""),
  ).hostname.replace(/^www\./, "");
  if (!domain.includes(".") || rows.some((p) => p.domain === domain)) return;
  const found = companies.find((c) => c.domain === domain);
  if (found?.already_client) return;
  if (!found)
    insert("companies", {
      legal_name: v.name,
      country: v.country,
      domain,
      source: v.source,
    });
  const company_id = (found || companies.at(-1))!.id;
  if (rows.some((p) => p.company_id === company_id)) return;
  const p: R = {
    ...v,
    id: String(rows.length + 1),
    domain,
    company_id,
    stage,
    owner_id: v.owner || "2",
    created_at: today,
    due: day(1),
    details: { agreement: "None" },
    version: 1,
    events: [],
    next_action: "Review website and client overlap",
  };
  rows.push(p);
  return p;
}
plan.categories[1].service = services()[0].id;
[
  "Meridian Advisory",
  "Birch Planning",
  "Arc Studio",
  "Summit Partners",
  "Fieldworks",
  "Brightline",
].forEach((name, i) => {
  const stage = [
    "Identify",
    "Qualify",
    "Pitch",
    "Activate",
    "Keep in touch",
    "Identify",
  ][i];
  const p = add(
    {
      name: "Demo " + name,
      domain: "firm" + i + ".example.org",
      category: ["8", "3", "2", "7", "16", "6"][i],
      city: plan.campaigns[0].places.split(", ")[i],
      campaign: "India",
      country: "India",
      source: "Fictional directory",
    },
    stage,
  )!;
  const c = category(p);
  if (i === 0) p.due = day(-2);
  if (i < 2 || i > 4) return;
  c.service = services()[0].id;
  p.details = {
    agreement: "None",
    relation: "Partner",
    model: "Joint consulting",
    checks: c.check.split(", "),
    description:
      "Advises growing retailers on site selection and market entry.",
  };
  p.next_action = "Review the partnership pitch";
  insert("contacts", {
    company_id: p.company_id,
    full_name: "Sam Example",
    title: c.roles.split(",")[0],
    email: "partner" + i + "@example.com",
    source: "Demo",
    provider: "Manual",
    found: today,
    verified: today,
    status: "Valid",
    verifier: "Demo",
  });
  if (i > 2) {
    p.events.push({
      id: "1",
      kind: "Pitch",
      occurred_at: today,
      status: "Completed",
      note: "Demo pitch",
      value: 0,
    });
    p.last_contact = today;
    p.next_action = "Discuss a joint project";
    p.touch_due = day(45);
  }
  if (i === 4) {
    p.last_contact = day(-30);
    p.events[0].occurred_at = day(-35);
    p.touch_due = today;
    p.active_since = day(-30);
    p.reason = { kind: "Service", title: services()[0].title };
    p.events.unshift({
      kind: "Opportunity",
      id: "2",
      occurred_at: p.active_since,
      note: "Retail market assessment",
      status: "Open",
      value: 12000,
    });
  }
});
export function offlinePartners(path: string, d: R = {}, u: R, members: R[]) {
  const [, id, op] = path.split("/");
  const team = members.filter((m) => m.active && m.role !== "Admin");
  if (!id)
    return structuredClone({
      today,
      plan,
      version,
      members: team,
      services: services(),
      sources: [{ id: "demo", name: "Demo association directory" }],
      rows: rows
        .filter((p) => u.role !== "Executive" || p.owner_id === u.id)
        .map((p) => ({
          ...p,
          owner: team.find((m) => m.id === p.owner_id)?.name,
          contacts: contacts.filter((c) => c.company_id === p.company_id),
        })),
    });
  if (id === "plan") {
    if (u.role !== "Manager") throw Error("Manager required");
    plan = structuredClone(d);
    version++;
    return {};
  }
  if (id === "import") {
    if (op === "preview") {
      const [keys, ...lines] = d.text?.trim().split(/\r?\n/) || [];
      const items = d.source
        ? [{ name: "Demo Civic Design", domain: "civic.example.org" }]
        : lines.map((line: string) =>
            Object.fromEntries(
              line
                .split(",")
                .map((v, i) => [keys.split(",")[i].trim(), v.trim()]),
            ),
          );
      return {
        rows: items
          .filter(
            (r: R) =>
              r.name && r.domain && !rows.some((p) => p.domain === r.domain),
          )
          .map((r: R) => ({
            campaign: d.campaign,
            city: d.city,
            country: "India",
            source: d.source || "CSV",
            ...r,
            category:
              plan.categories.find(
                (c: R) => c.name === r.category || c.id === r.category,
              )?.id || d.category,
          })),
      };
    }
    const before = rows.length;
    for (const v of d.rows)
      add({ ...v, owner: v.owner || (u.role === "Admin" ? "2" : u.id) });
    return { message: rows.length - before + " added" };
  }
  const p = rows.find((r) => r.id === id)!,
    c = category(p),
    lane = plan.lanes.find((l: R) => l.id === c.lane);
  if (op === "note")
    return {
      note: "Simulated review • Advises companies on project planning. Confirm shared clients and referral potential.",
    };
  if (op === "save") {
    if (d.relation && d.relation !== "Direct client prospect") {
      if (
        !d.model ||
        !d.description ||
        !c.check.split(/, */).every((s: string) => d.checks.includes(s))
      )
        throw Error("Confirm checks, model and description.");
      if (
        !d.introduces &&
        (c.id === "1" || (c.id === "10" && d.model === "Referrals"))
      )
        throw Error("Confirm the firm can originate other work.");
    }
    p.stage = !d.relation
      ? "Qualify"
      : d.relation === "Direct client prospect"
        ? "Sales prospects"
        : p.active_since
          ? "Keep in touch"
          : p.last_contact
            ? "Activate"
            : "Pitch";
    Object.assign(p, {
      owner_id: d.owner,
      details: d,
      next_action: d.action,
      due: d.due,
      version: p.version + 1,
    });
    return {};
  }
  if (op === "event") {
    if (d.id)
      Object.assign(
        p.events.find((e: R) => e.id === d.id),
        { status: d.status, value: +d.value },
      );
    else {
      p.events.unshift({
        ...d,
        value: +d.value,
        id: String(p.events.length + 1),
        occurred_at: today,
      });
      if (
        ["Opportunity", "Introduction", "Recurring work"].includes(d.kind) &&
        d.status !== "Lost"
      ) {
        p.active_since ||= today;
        p.stage = "Keep in touch";
      }
      if (p.last_contact && d.kind !== "Next step") {
        p.last_contact = today;
        p.touch_due = day(
          +(p.details.cadence || (p.active_since ? lane.active : lane.other)),
        );
        p.reason = null;
      }
    }
    return {};
  }
  if (!c.service || p.stage === "Sales prospects")
    throw Error("Check qualification and service link.");
  const sid = "partner-" + id + "-" + op;
  if (!copies.has(sid)) {
    signals.push({
      id: sid,
      company_id: p.company_id,
      headline: p.reason?.title || c.offer + " partnership",
      summary: p.details.description,
      event_date: today,
      kind: op === "pitch" ? "Partner pitch" : "Partner touch",
      sources: "https://" + p.domain,
      partner: {
        model: p.details.model,
        offering: c.offer,
        private: p.details.agreement === "None",
      },
      partnerRoles: c.roles.split(/, */),
    });
    copies.set(sid, {
      work: {
        owner_id: u.id,
        owner: u.name,
        service_id: c.service,
        pitch: c.offer,
        version: 1,
        recommendation: "Pursue",
        status: "Assessed",
      },
      fit: { result: [] },
      ids: matches(c.offer)
        .slice(0, 3)
        .map((r) => r.id),
    });
  }
  p.review = sid;
  return { review: sid };
}
