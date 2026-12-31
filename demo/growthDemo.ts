type R = Record<string, any>;
const day = new Date().toISOString().slice(0, 10);
const company = {
  id: "c1",
  name: "Demo Arc Retail",
  legal_name: "Demo Arc Retail",
};
const settings: R = {
  light: false,
  ai: false,
  external: false,
  client: 30,
  active: 45,
  other: 180,
  provider: "Claude",
  model: "",
  fetches: 5,
  monthly: 100,
  spend: 0,
  monthlySpend: 0,
  input_rate: 0,
  output_rate: 0,
};
const fields: R = {
  "Identity / Legal name": { weight: 2, days: 365 },
  "Identity / Brands": { weight: 2, days: 365 },
  "Identity / Domain": { weight: 2, days: 365 },
  "Identity / Registration": { weight: 2, days: 365 },
  "Identity / Founded": { weight: 2, days: 365 },
  "Identity / Company type": { weight: 2, days: 365 },
  "Identity / Group": { weight: 2, days: 365 },
  "Identity / Notes": { weight: 2, days: 365 },
  "Business / Products": { weight: 2, days: 365 },
  "Business / Services": { weight: 2, days: 365 },
  "Business / Business model": { weight: 2, days: 365 },
  "Business / Customers": { weight: 2, days: 365 },
  "Business / Industries": { weight: 2, days: 365 },
  "Business / Markets": { weight: 2, days: 365 },
  "Business / Notes": { weight: 2, days: 365 },
  "Footprint / Head office": { weight: 2, days: 365 },
  "Footprint / Locations": { weight: 2, days: 365 },
  "Footprint / Plants and capacity": { weight: 2, days: 365 },
  "Footprint / Countries": { weight: 2, days: 365 },
  "Footprint / Exports": { weight: 2, days: 365 },
  "Footprint / Notes": { weight: 2, days: 365 },
  "Scale / Revenue": { weight: 2, days: 365 },
  "Scale / Employees": { weight: 2, days: 365 },
  "Scale / Funding": { weight: 2, days: 365 },
  "Scale / Listed figures": { weight: 2, days: 365 },
  "Scale / Notes": { weight: 2, days: 365 },
  "Ownership and leadership / Owners": { weight: 2, days: 90 },
  "Ownership and leadership / Board": { weight: 2, days: 90 },
  "Ownership and leadership / Leadership": { weight: 2, days: 90 },
  "Ownership and leadership / Changes": { weight: 2, days: 90 },
  "Ownership and leadership / Notes": { weight: 2, days: 90 },
  "Decision-makers / Business contact": { weight: 1, days: 90 },
  "Decision-makers / Reporting line": { weight: 1, days: 90 },
  "Decision-makers / Notes": { weight: 1, days: 90 },
  "Plans and priorities / Expansion": { weight: 1, days: 90 },
  "Plans and priorities / Launches": { weight: 1, days: 90 },
  "Plans and priorities / New markets": { weight: 1, days: 90 },
  "Plans and priorities / Capital spending": { weight: 1, days: 90 },
  "Plans and priorities / Acquisitions": { weight: 1, days: 90 },
  "Plans and priorities / Partnerships": { weight: 1, days: 90 },
  "Plans and priorities / Notes": { weight: 1, days: 90 },
  "Timeline / Event": { weight: 1, days: 90 },
  "Timeline / Notes": { weight: 1, days: 90 },
  "Market context / Sector": { weight: 1, days: 365 },
  "Market context / Competitors": { weight: 1, days: 365 },
  "Market context / Position": { weight: 1, days: 365 },
  "Market context / Regulations": { weight: 1, days: 365 },
  "Market context / Notes": { weight: 1, days: 365 },
  "Buying indicators / Tenders": { weight: 1, days: 365 },
  "Buying indicators / Consultants": { weight: 1, days: 365 },
  "Buying indicators / Hiring": { weight: 1, days: 365 },
  "Buying indicators / Notes": { weight: 1, days: 365 },
  "Operations / Certifications": { weight: 1, days: 365 },
  "Operations / Technology": { weight: 1, days: 365 },
  "Operations / Suppliers": { weight: 1, days: 365 },
  "Operations / Clients": { weight: 1, days: 365 },
  "Operations / Notes": { weight: 1, days: 365 },
  "Risks and sensitivities / Public reports": { weight: 1, days: 365 },
  "Risks and sensitivities / Notes": { weight: 1, days: 365 },
  "Relationship / History": { weight: 1, days: 365 },
  "Relationship / Projects": { weight: 1, days: 365 },
  "Relationship / Proposals": { weight: 1, days: 365 },
  "Relationship / Emails": { weight: 1, days: 365 },
  "Relationship / Meetings": { weight: 1, days: 365 },
  "Relationship / Owner": { weight: 1, days: 365 },
  "Relationship / Partner": { weight: 1, days: 365 },
  "Relationship / Notes": { weight: 1, days: 365 },
  "Analysis / Needs": { weight: 1, days: 365 },
  "Analysis / Services and angle": { weight: 1, days: 365 },
  "Analysis / Questions": { weight: 1, days: 365 },
  "Analysis / Notes": { weight: 1, days: 365 },
};
const facts: R[] = [
  {
    id: 1,
    field: "Footprint / Locations",
    source: "Fictional brochure · p. 3",
    at: day,
    confidence: "High",
    val: "Pune",
    excerpt: "Our regional office is in Pune.",
    status: "Confirmed",
  },
];
const warm: R[] = [
  {
    id: 1,
    company: company.name,
    company_id: "c1",
    contact: "Sam Rivera",
    segment: "Previous client",
    history: "Retail demand study",
    email: "sam@example.com",
    owner: "Demo Manager",
    owner_id: "2",
    service: "Feasibility",
    strength: "Strong",
    priority: 6,
    discussed: "2025-03-12",
  },
];
let issues: R[] = [],
  question =
    "Are you planning an investment, expansion, acquisition or customer research project where IMR can help?";
const reviews: R[] = [
  {
    id: 1,
    kind: "Proposal",
    at: day,
    ref: "Sample proposal",
    checks: [
      {
        ok: false,
        text: "We are the largest provider.",
        source: "Unsupported",
      },
    ],
  },
];
const safety: R = {
  initial: 5,
  weekly: 5,
  threshold: 3,
  minimum: 20,
  window: 7,
  domain: 3,
  company: 2,
};
const replies = [
  {
    id: "r",
    sequence_id: "s",
    uid: "1",
    recipient: "sam@example.com",
    kind: "Not now",
    excerpt: "Please check again next quarter.",
    data: {},
  },
];
const goals: R = {
  "Signal prospects": 250,
  "New partners": 25,
  "Reactivation touches": 25,
  "Association contacts": 5,
  "Partner meetings": 2,
  Qualified: 4,
  Proposals: 2,
  Videos: 3,
};
const plan: R = {
  bookings: 1000000,
  budget: 25000,
  india: 25,
  international: 25,
  partners: 5,
  fx: 0,
  minute: 0,
  credit: 0,
};
const entries: R[] = [],
  baseline: R = { Signal: [200, 2] },
  owners: R = {};
export async function offlineGrowth(
  path: string,
  d: R | undefined,
  u: R,
  members: R[],
) {
  const p = new URL(path, "https://example.invalid"),
    q = p.searchParams.get("q") || "";
  if (d) {
    if (d.op === "read") {
      if (!d.file.includes("csv"))
        throw Error(
          "Use CSV in the offline demo. Excel is available in the app.",
        );
      const rows = atob(d.file.split(",")[1])
        .trim()
        .split(/\r?\n/)
        .map((v) => v.split(","));
      return { sheets: ["CSV"], headers: rows.shift(), rows };
    }
    if (d.op === "import")
      for (const row of d.rows) {
        issues = issues.filter((i) => i.id !== row.issue);
        if (!row.company || (!row.email && !row.phone)) {
          issues.push({
            id: Math.random(),
            fields: row,
            problem: "Check company, work email or phone",
          });
          continue;
        }
        const r = warm.find((t) => t.email === row.email && row.email);
        if (r) Object.assign(r, row);
        else
          warm.push({
            ...row,
            id: Math.random(),
            discussed: row.date,
            company_id: "c1",
            priority: 1,
          });
      }
    if (d.op === "question") question = d.question;
    if (d.op === "prepare" || d.op === "research" || d.op === "cost")
      throw Error("This action requires the connected app.");
    if (d.op === "fact")
      facts.unshift({ ...d, status: "Confirmed", at: day, id: Math.random() });
    if (d.op === "field") fields[d.field] = { weight: d.weight, days: d.days };
    if (d.op === "resolve")
      for (const r of facts)
        if (r.field === facts.find((f) => f.id === d.id)?.field)
          r.status = r.id === d.id ? "Confirmed" : "Superseded";
    if (d.op === "brief") {
      const f = facts.find((r) => r.val === d.text);
      const checks = [
        { text: d.text, ok: !!f, source: f?.source || "Unsupported" },
      ];
      reviews.unshift({
        id: Math.random(),
        kind: "Call brief",
        at: day,
        ref: company.name,
        checks,
      });
      return { checks };
    }
    if (d.op === "activity") entries.unshift(d);
    if (d.op === "correct")
      Object.assign(replies[0], { kind: d.kind, data: d });
    if (d.op === "baseline") baseline[d.channel] = [+d.sent, +d.positive];
    if (d.op === "goals")
      for (const k of Object.keys(goals)) owners[k] = d["owner" + k];
    for (const o of d.op === "goals"
      ? [goals, plan]
      : d.op === "settings"
        ? [settings]
        : d.op === "safety"
          ? [safety]
          : [])
      for (const k of Object.keys(o))
        if (k in d) o[k] = typeof o[k] === "number" ? +d[k] : d[k];
    return { message: "Offline simulation · Changes reset on reload" };
  }
  const common = {
    offline: true,
    companies: [company],
    members,
    services: [{ id: "s", name: "Feasibility" }],
  };
  if (path.includes("relationships"))
    return {
      ...common,
      rows: warm,
      issues,
      question,
      segments: [
        "Previous client",
        "Inactive international client",
        "Old enquiry",
        "Lost proposal",
        "Business contact",
        "Referral source",
      ],
      fields:
        "company contact email phone country domain title segment history date service strength value reason timing owner".split(
          " ",
        ),
    };
  if (path.includes("health"))
    return {
      ...common,
      settings: safety,
      boxes: [
        {
          address: "demo@example.com",
          records: { SPF: true, DKIM: true, DMARC: true },
          sent: 10,
          bounced: 0,
          limit: safety.initial,
        },
      ],
      history: [],
      replies,
      kinds: [
        "Interested",
        "Plan or proposal",
        "Information",
        "Not now",
        "Referral",
        "Out of office",
        "Wrong person",
        "Not interested",
        "Unsubscribe",
      ],
    };
  if (path.includes("claims")) return { ...common, rows: reviews };
  if (path.includes("dossiers")) {
    const gaps = Object.keys(fields).filter(
      (k) => !facts.some((f) => f.field === k),
    );
    return {
      ...common,
      company,
      settings,
      fields,
      alerts: [],
      rows: facts.map((r) => ({
        ...r,
        conflict:
          r.status !== "Superseded" &&
          facts.some(
            (f) =>
              f.field === r.field &&
              f.val !== r.val &&
              f.status !== "Superseded",
          ),
      })),
      answers: facts.filter((r) =>
        r.val.toLowerCase().includes(q.toLowerCase()),
      ),
      gaps,
      complete: Math.round(
        100 * (1 - gaps.length / Object.keys(fields).length),
      ),
      fresh: 100,
      refresh: 30,
      contacts: [],
      timeline: [{ day, title: "Sample meeting", source: "Workspace" }],
      sources: [],
      projects: [],
    };
  }
  const expense = entries.reduce(
    (n, v) => n + (v.kind === "Expense" ? +v.n : 0),
    1800,
  );
  return {
    ...common,
    plan,
    goals,
    owners,
    today: day,
    week: new Date(Date.now() - ((new Date().getDay() + 6) % 7) * 86400000)
      .toISOString()
      .slice(0, 10),
    money: {
      Booking: 350000,
      Payment: 175000,
      priced: expense,
      Expense: expense,
    },
    daily: { india: 14, international: 10, partners: 2 },
    weekly: Object.keys(goals).map((metric, i) => {
      const actual =
        [145, 18, 20, 3, 2, 3, 1, 2][i] +
        entries
          .filter((r) => r.kind === metric)
          .reduce((n, v) => n + Number(v.n), 0);
      return {
        metric,
        actual,
        target: goals[metric],
        gap: Math.max(0, goals[metric] - actual),
        trend: [10, -2, 4, 1, 1, 0, 1, -1][i],
        owner: owners[metric],
      };
    }),
    entries,
    baseline,
    channels: {
      Signal: {
        prospects: 145,
        touches: 150,
        replies: 4,
        positive: 2,
        pipeline: 350000,
        qualified: 1,
      },
      Partner: {
        prospects: 18,
        replies: 5,
        proposed: 1,
        wins: 1,
        value: 350000,
      },
    },
    pipeline: [
      {
        company: company.name,
        stage: "Qualified",
        owner: u.name,
        value: 350000,
        action: "Discuss scope",
        due: day,
      },
    ],
    deals: [],
  };
}
