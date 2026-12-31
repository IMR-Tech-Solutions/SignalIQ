const seed: any = {
  theme: {
    Proposal: [
      "Executive Summary",
      "Understanding of Client Requirement",
      "Research Objectives",
      "Scope",
      "Methodology",
      "Evaluation Framework",
      "Survey Design and Sampling Plan",
      "Key Deliverables",
      "Project Execution Plan",
      "Quality Assurance and Ethics",
      "Commercials and Payment Terms",
      "Why IMR",
      "Assumptions, Exclusions and Limitations",
      "Next Steps and Acceptance",
      "Contact Information",
    ],
    Plan: [
      "Understanding",
      "Proposed approach",
      "Deliverables",
      "Timeline",
      "Next step",
    ],
    navy: "#1F3152",
    blue: "#1C6495",
    accent: "#2084BC",
    tint: "#EEF3F8",
    header: "IMR   /   RESEARCH & CONSULTING",
    footer: "Confidential",
    signatory: "Akshay Patil, CEO",
    prepared: "Introspective Market Research",
    format: "IMR/PROP/{year}/{client}/{study}-{number}",
    guidance: {},
    validity: 30,
  },
  segments: [
    {
      id: "0",
      name: "Real estate developers",
      roles: "Owner, Promoter, MD",
      offer: "Location and project feasibility",
      match: "Real estate developer",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "1",
      name: "Manufacturing companies",
      roles: "CEO, MD, Strategy Head",
      offer: "Market and capacity expansion",
      match: "Manufacturing",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "2",
      name: "Hospital chains",
      roles: "CEO, COO, Expansion Head",
      offer: "Location and demand feasibility",
      match: "Hospital chain",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "3",
      name: "Retail chains",
      roles: "Founder, Expansion Director",
      offer: "Location and expansion strategy",
      match: "Retail chain",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "4",
      name: "Private equity firms",
      roles: "Investment Director, Partner",
      offer: "Commercial due diligence",
      match: "Private equity",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "5",
      name: "International consulting firms",
      roles: "Managing Partner, Director",
      offer: "Research outsourcing / consulting",
      match: "International consulting",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "6",
      name: "Funded startups",
      roles: "Founder, CEO, Strategy Head",
      offer: "Market validation and growth",
      match: "Funded startup",
      excluded: false,
      geo: "",
      service: "",
    },
    {
      id: "7",
      name: "Hospitality",
      roles: "",
      offer: "",
      match: "Hospitality",
      excluded: true,
      geo: "",
      service: "",
    },
  ],
  focus: {
    Feasibility: 50,
    "Commercial due diligence": 30,
    "Primary research": 20,
  },
  fields: [
    "client",
    "contact",
    "decision",
    "request",
    "objectives",
    "geography",
    "audience",
    "deadline",
    "budget",
    "approval",
    "constraints",
    "questions",
  ],
};
import { entries } from "./profileDemo";
import { companies, insert } from "./masterDemo";
type R = Record<string, any>;
const day = (i = 0) =>
    new Date(Date.now() + i * 86400000).toISOString().slice(0, 10),
  today = day(),
  services = entries.filter((s) => s.section === "Services"),
  svc = services[0];
const rows: R[] = [],
  events: R = {},
  docs: R = {},
  ledger: R[] = [],
  audit: R[] = [];
const library: R = {
  theme: seed.theme,
  model: "Simulated Claude",
  methods: {
    [svc.id]: [
      {
        phases: "Map catchments, interview buyers, compare options",
        sampling: "Buyer interviews",
        timeline: "4 weeks",
        quality: "Supervisor review",
        deliverables: "Site scorecard",
        credentials: "Sample delivery team",
        assumptions: "Access to sites",
      },
    ],
  },
  rates: {},
  history: [],
};
const a: R = {
  schedule: "50,15,15,20",
  segments: seed.segments,
  focus: seed.focus,
  lines: { [svc.id]: "Feasibility", [services[1].id]: "Primary research" },
  partners: [
    {
      campaign: "India",
      pitched: "1 / 25",
      meetings: "0 / 2",
      active: "1 / 5",
    },
    {
      campaign: "International",
      pitched: "0 / unset",
      meetings: "0 / unset",
      active: "0 / unset",
    },
  ],
  actual: [
    { service: svc.id, n: 2 },
    { service: services[1].id, n: 1 },
  ],
};
const sample = [
  "Compare two sites before committing to a lease.",
  "Assess demand and access at two proposed locations.",
  "Deliver a ranked shortlist linked to demand and access.",
  "Two retail catchments in Pune.",
  "Map access, interview buyers and compare locations.",
  "Score each option on access, demand and proximity.",
  "Interview prospective buyers across both locations.",
  "Site scorecard and executive workshop.",
  "Four weeks with a review after fieldwork.",
  "Obtain consent and review completed interviews.",
  "Assessment of two sites including the final workshop.",
  "The sample delivery team combines field research and analysis.",
  "Site access will be provided by the client.",
  "Confirm the study area and nominate a project contact.",
  "Demo Manager · manager@example.com",
];
for (const [i, name] of [
  "Birch Markets",
  "Orbit Works",
  "Arc Retail",
  "Vale Health",
].entries()) {
  insert("companies", {
    legal_name: "Demo " + name,
    country: "India",
    source: "Fictional example",
    domain: "demo" + i + ".example.org",
  });
  const c = companies.at(-1)!,
    id = String(i + 1);
  const stage = ["Nurture", "Discovery and scope", "Methodology", "Signed"][i];
  const data: R = {
    decision: [
      "Review an acquisition",
      "Assess a new facility",
      "Choose a retail site",
      "Plan new capacity",
    ][i],
    action: [
      "Review reply",
      "Confirm geography",
      "Review proposal",
      "Raise advance invoice",
    ][i],
    due: day(i - 2),
    value: "350000",
    schedule: a.schedule,
    objective: "Assess demand",
  };
  if (i === 2) {
    data.confirmed = true;
    data.brief = {
      decision: data.decision,
      client: c.legal_name,
      contact: "Ana Demo",
      request: "Compare two locations [meeting]",
      objectives: "Rank sites in a scorecard",
      geography: "Pune",
      questions: "Confirm fieldwork dates.",
    };
  }
  rows.push({
    id,
    company_id: c.id,
    company: c.legal_name,
    country: "India",
    channel: i ? "Inbound" : "Signal reply",
    stage,
    owner: "Demo Manager",
    owner_id: "2",
    data,
    contact: "Ana Demo",
    email: "ana@example.com",
    role: "Director",
    service_id: svc.id,
    version: 1,
  });
  events[id] = [];
  docs[id] = [];
  if (i === 2)
    docs[id] = [
      {
        id: "d1",
        kind: "Proposal",
        version: 1,
        ref: "IMR/PROP/2026/ARC/SITE-01",
        content: {
          theme: seed.theme,
          sections: Object.fromEntries(
            seed.theme.Proposal.map((k: string, j: number) => [k, sample[j]]),
          ),
          title: "Retail site feasibility",
          summary: "First draft for review",
          timeline: "Catchment mapping|1|2\nInterviews|2|3\nWorkshop|4|4",
          figures: "Locations | 2",
          fee: "350000",
          gst: "18",
          scope: sample[10],
          letter:
            "Dear Ana, thank you for inviting us to compare your proposed sites.",
          schedule: a.schedule,
          questions: data.brief.questions,
          options: [],
        },
      },
    ];
  if (i === 3) {
    data.signed = today;
    data.advance = "175000";
    ledger.push({
      deal_id: id,
      kind: "Booking",
      day: today,
      amount: data.value,
      ref: "W-01",
      milestone: "Signature",
    });
  }
}
export function offlineSales(
  path: string,
  d: R | undefined,
  u: R,
  members: R[],
) {
  const [mod, uid] = path.split("/"),
    id = uid || d?.id,
    p = rows.find((r) => r.id === id),
    op = d?.op;
  if (!d) {
    if (path === "sales")
      return {
        ...a,
        rows,
        ledger,
        companies: companies.map((c) => ({ name: c.legal_name, id: c.id })),
        accounts: companies.map((c) => ({ name: c.legal_name, ...c })),
        members: members.slice(1),
        services,
        audit,
        spend: [],
        credits: [],
        daily: 50,
        replies: 1,
        pipeline: [
          { status: "Replied", n: 1 },
          { status: "Opened", n: 3 },
        ],
        sends: [{ name: "Demo Manager", n: 3 }],
        sources: [
          {
            name: "Sample journal",
            status: "Active",
            items: 8,
            signals: 3,
            opened: 2,
            replies: 1,
          },
        ],
      };
    if (path === "sales/matches")
      return [
        {
          headline: "Demo store launch",
          event_date: today,
          services: [svc.title],
          projects: ["Sample site study"],
        },
      ];
    if (mod === "sales")
      return {
        deal: p,
        events: events[id],
        ...(id === "1"
          ? {
              thread: [
                {
                  at: today,
                  subject: "Acquisition",
                  body: "Which markets are you considering?",
                },
                {
                  at: today,
                  subject: "Reply",
                  body: "Please share your proposed approach.",
                },
              ],
              evidence: {
                signal: { headline: p.data.decision },
                service: svc.title,
              },
            }
          : {}),
      };
    if (!id) return library;
    return {
      demo: true,
      service: svc,
      method: library.methods[svc.id][0],
      theme: seed.theme,
      brief: p.data.brief || {},
      fields: seed.fields,
      projects: [
        {
          id: "1",
          title: "Sample location study",
          label: "A company in India",
        },
      ],
      docs: docs[id],
      costs: [],
      dispatch: [],
      pricing: { suggested: null, past: [] },
    };
  }
  audit.unshift({
    actor: u.name,
    action: op,
    entity: mod,
    occurred_at: today,
    reason: "Offline simulation",
  });
  if (op === "new") {
    const key = String(rows.length + 1),
      c = companies.find((c) => c.id === d.company)!;
    rows.unshift({
      ...d,
      id: key,
      company: c.legal_name,
      country: c.country,
      company_id: c.id,
      owner: u.name,
      owner_id: u.id,
      stage: "Nurture",
      data: {},
      version: 1,
    });
    events[key] = [];
    docs[key] = [];
    return { id: key };
  }
  if (op === "targets") {
    if (d.focus) Object.assign(a, d);
    else if (d.company)
      Object.assign(
        companies.find((c) => c.id === d.company)!,
        { owner_id: d.owner, segment: d.segment },
      );
    else
      Object.assign(
        a.segments.find((r: R) => r.id === d.segment),
        d,
      );
    return {};
  }
  if (op === "schedule") {
    a.schedule = d.schedule;
    return {};
  }
  if (!id) {
    if (["rates", "methods"].includes(op))
      (library[op][d.service] ??= []).push(d);
    else if (op === "model" || op === "theme") library[op] = d[op];
    else
      throw Error(
        "Use the installed app for file imports and signature settings.",
      );
    return {};
  }
  if (op === "extract")
    return {
      output: {
        request: d.notes || "Compare locations [meeting]",
        objectives: "Site comparison",
        questions: "Confirm timing and budget.",
      },
    };
  if (op === "generate")
    return {
      output: {
        text:
          sample[seed.theme.Proposal.indexOf(d.section)] ||
          "Discuss site comparison and deliverables.",
      },
    };
  if (op === "file" || op === "send")
    throw Error(
      "External delivery and file processing are disabled in this demo.",
    );
  if (op === "qualify" && d.capacity !== "Unknown" && !d.evidence)
    throw Error("Include purchasing evidence.");
  if (op === "qualify" || op === "progress" || op === "review") {
    Object.assign(p.data, d);
    p.stage = op === "qualify" ? "Qualified" : d.stage || p.stage;
  }
  if (op === "lost") {
    p.stage = "Closed lost";
    p.data.loss = d;
  }
  if (op === "ledger") ledger.push({ ...d, deal_id: id });
  if (op === "brief")
    Object.assign(p.data, { confirmed: true, brief: d.brief });
  const r = docs[id].find((r: R) => r.kind === d.kind);
  if (op === "version") {
    if (r) r.revoked = true;
    docs[id].unshift({
      id: String(Date.now()),
      version: d.version + 1,
      kind: d.kind,
      ref: r?.ref || "IMR/PROP/DEMO",
      content: { ...d, theme: seed.theme, schedule: p.data.schedule },
    });
  }
  if (op === "approve") {
    if (d.signature || Object.values(r.content.sections).some((v) => !v))
      throw Error(
        "Complete all sections and leave the simulated proposal unsigned.",
      );
    r.approved_at = today;
  }
  if (op === "share") {
    r.shared_at = today;
    r.followups = [];
    r.age = 0;
    if (r.kind === "Proposal") p.stage = "Proposal sent";
    return { token: "simulation" };
  }
  if (op === "revoke") r.revoked = true;
  if (op === "accept" || op === "signed") {
    if (p.data.signed) throw Error("Already signed");
    p.stage = "Signed";
    p.data.signed = today;
    ledger.push({
      deal_id: id,
      kind: "Booking",
      ref: d.ref || r.ref,
      day: today,
      amount: d.amount || r.content.fee,
      milestone: "Signature",
    });
  }
  events[id].unshift({
    id: String(Date.now()),
    kind: op,
    at: today,
    detail: d,
  });
  p.version++;
  return { id };
}
