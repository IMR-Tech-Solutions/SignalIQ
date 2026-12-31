// Disposable browser-only data. The server enforces permissions on real records.
import { companies, signals } from "./masterDemo";
import { entries } from "./profileDemo";
type Row = Record<string, any>;
const projects: Row[] = [];
const settings: Row = { provider: "OpenAI", days: 30, enabled: false };
const permissions = ["Name the client", "Anonymise", "Do not reference"];
const norm = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
const key = (s: string) =>
  norm(s).replace(/( (pvt|ltd|limited|llc|inc|corp|private))+$/, "");
const services = () => entries.filter((x) => x.section === "Services");
function update() {
  for (const c of companies)
    c.already_client = projects.some(
      (p) => key(p.client) === key(c.legal_name),
    );
  for (const s of services())
    s.linked_projects = projects.filter((p) => p.service_id === s.id).length;
}
function ref(p: Row) {
  if (p.permission === permissions[2]) return null;
  const anon = p.permission === permissions[1];
  const title =
    anon && norm(p.title).includes(key(p.client))
      ? "Completed research study"
      : p.title;
  return {
    id: p.id,
    title,
    year: p.year,
    permission: p.permission,
    label: anon ? "A company in " + p.country : p.client,
  };
}
function matches(text: string) {
  const words = (s: string) => new Set(norm(s).split(" ").filter(Boolean)),
    q = words(text);
  return projects
    .filter((p) => ref(p))
    .map((p) => {
      const r = ref(p)!;
      const f = words([r.title, p.industry, p.keywords, p.geography].join(" "));
      const overlap = [...q].filter((w) => f.has(w)).length;
      return {
        ...r,
        score:
          Math.round(
            (1000 * overlap) / Math.sqrt(Math.max(1, f.size * q.size)),
          ) / 10,
      };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, 5);
}
function parse(text: string) {
  const first = text.split(/\r?\n/).find((l) => l.trim()) || "";
  const delimiter =
    ["\t", "|", ";", ","].find((v) => first.split(v).length >= 3) || ",";
  const lines: string[][] = [];
  let cells: string[] = [],
    value = "",
    quoted = false;
  for (let i = 0; i <= text.length; i++) {
    const c = text[i] ?? "\n";
    if (c === '"') {
      if (quoted && text[i + 1] === '"') {
        value += '"';
        i++;
      } else quoted = !quoted;
    } else if (!quoted && (c === delimiter || c === "\n")) {
      cells.push(value.trim());
      value = "";
      if (c === "\n") {
        if (cells.some(Boolean)) lines.push(cells);
        cells = [];
      }
    } else value += c;
  }
  if (quoted) throw Error("Check the quotation marks.");
  return lines;
}
function ingest(d: Row) {
  if (d.content && !d.filename.toLowerCase().endsWith(".csv"))
    throw Error(
      "Use CSV or paste in the offline demo. Excel upload is available on the server.",
    );
  const lines = parse(
    d.content
      ? new TextDecoder().decode(
          Uint8Array.from(atob(d.content), (c) => c.charCodeAt(0)),
        )
      : d.text,
  );
  const aliases: Record<string, string> = {
    "project title": "title",
    "client name": "client",
    "client country": "country",
    "service type": "service_type",
    "service id": "service_id",
    "naming permission": "permission",
  };
  const header = (lines[0] || []).map((v) => aliases[norm(v)] || norm(v));
  const hasHeader = ["title", "client", "country"].every((k) =>
    header.includes(k),
  );
  const cols = hasHeader
    ? header
    : ["title", "client", "country", "year", "service_type", "permission"];
  if (hasHeader) lines.shift();
  if (!lines.length || lines.length > 2000)
    throw Error("Include 1 to 2,000 projects.");
  const fingerprint = (p: Row) =>
    [key(p.client), norm(p.country), norm(p.title), p.year || ""].join("|");
  const seen = new Set(projects.map(fingerprint));
  const rows = lines.map((values, i) => {
    const get = (k: string) => values[cols.indexOf(k)] || "";
    const service_type = get("service_type"),
      sid = get("service_id");
    const service = services().find((s) =>
      sid ? s.id === sid : s.title.toLowerCase() === service_type.toLowerCase(),
    );
    const row: Row = {
      row: i + (hasHeader ? 2 : 1),
      title: get("title"),
      country: get("country"),
      client: get("client"),
      year: get("year"),
      permission:
        permissions.find(
          (v) => v.toLowerCase() === get("permission").toLowerCase(),
        ) ||
        get("permission") ||
        d.default,
      service_type,
      service_id: service?.id,
      service: service?.title,
    };
    if (!norm(row.title) || !key(row.client) || !norm(row.country))
      row.error = "Title, client and country are required.";
    else if (
      cols.some(
        (col, i) =>
          values[i] &&
          ![
            "title",
            "client",
            "country",
            "year",
            "service_id",
            "service_type",
            "permission",
          ].includes(col),
      )
    )
      row.error = "Unrecognized column. Check the header before import.";
    else if (values.slice(cols.length).some(Boolean))
      row.error = "Extra columns. Check the header.";
    else if (
      row.year &&
      (!/^\d{4}$/.test(row.year) ||
        +row.year < 1000 ||
        +row.year > new Date().getFullYear())
    )
      row.error = "Check the year.";
    else if (!permissions.includes(row.permission))
      row.error = "Unknown naming permission";
    else if (sid && !service) row.error = "Unknown service ID.";
    else if (seen.has(fingerprint(row))) row.error = "Duplicate project";
    else {
      seen.add(fingerprint(row));
      if (service_type && !service) row.note = "Unlinked service type";
      if (d.commit)
        projects.unshift({
          ...row,
          id: String(projects.length + 1),
          version: 1,
          inferred: [],
          source: d.filename || "Pasted lines",
          source_row: row.row,
          state: "Waiting",
        });
    }
    return row;
  });
  if (d.commit) update();
  const ready = rows.filter((x) => !x.error).length;
  return { rows, ready, skipped: rows.length - ready, committed: d.commit };
}
ingest({
  text: `Portable monitor adoption in UK clinics | Demo Grove | United Kingdom | 2025 || Anonymise
Hospital purchasing criteria | Demo Elm | Canada | 2024 || Name the client
Remote patient monitoring | Demo Cove | Ireland | 2023 || Name the client
Industrial automation | Demo Tessera | Germany | 2023 || Do not reference
Clinical equipment demand | Demo Velora | United Kingdom | 2025 || Anonymise
Solar panel manufacturing in India | Demo Solara | India | 2024 | Sample market assessment | Name the client`,
  commit: true,
});
Object.assign(projects[0], {
  industry: "Energy",
  geography: "India",
  keywords: "Solar panel production",
  inferred: ["industry", "geography", "keywords"],
  state: "Enriched",
});
export function offlineProjects(
  path: string,
  d: Row,
  method: string,
  user: Row,
) {
  const [route, params] = path.split("?"),
    op = route.split("/")[1],
    f = new URLSearchParams(params);
  const tab = f.get("tab"),
    q = f.get("q")?.toLowerCase() || "",
    offset = Number(f.get("offset"));
  const editor = user.role !== "Executive";
  if (op === "match") return matches(d.text);
  if ((op || tab === "clients") && !editor)
    throw Error("Manager access required.");
  if (op === "import") return ingest(d);
  if (op === "settings") {
    if (user.role !== "Admin") throw Error("Admin access required.");
    Object.assign(settings, d);
    if (settings.enabled)
      for (const p of projects)
        if (p.state === "Waiting")
          Object.assign(p, {
            keywords: p.keywords || p.title,
            inferred: p.keywords ? [] : ["keywords"],
            state: "Enriched",
          });
    return { message: "Demo settings saved" };
  }
  if (method === "PATCH") {
    const p = projects.find((x) => x.id === op)!;
    if (p.version !== d.version) throw Error("Reopen the latest version.");
    const inferred = p.inferred.filter(
      (k: string) => !d.confirm.includes(k) && p[k] === d[k],
    );
    Object.assign(p, d, {
      version: p.version + 1,
      inferred,
      state: inferred.length ? "Enriched" : "Reviewed",
    });
    update();
    return {};
  }
  update();
  const clients = new Map<string, Row>();
  for (const p of projects) {
    const id = key(p.client) + "|" + norm(p.country);
    const c = clients.get(id) || {
      id,
      name: p.client,
      country: p.country,
      projects: 0,
    };
    c.projects++;
    c.latest = Math.max(+p.year, c.latest || 0) || null;
    clients.set(id, c);
  }
  let rows: Row[] = editor
    ? projects.map((p) => ({
        ...p,
        service: services().find((s) => s.id === p.service_id)?.title,
        reference: ref(p),
      }))
    : (projects.map(ref).filter(Boolean) as Row[]);
  if (tab === "clients") rows = [...clients.values()];
  if (tab === "recent")
    rows = signals
      .filter(
        (s) =>
          s.lifecycle !== "Archived" &&
          s.event_date >=
            new Date(Date.now() - settings.days * 86400000)
              .toISOString()
              .slice(0, 10),
      )
      .map((s) => {
        const company = companies.find((c) => c.id === s.company_id)!;
        return {
          ...s,
          company: company.legal_name,
          already_client: company.already_client,
          matches: matches(s.headline + " " + s.summary),
        };
      })
      .sort((a, b) => b.event_date.localeCompare(a.event_date));
  rows = rows.filter((x) =>
    Object.values(x).join(" ").toLowerCase().includes(q),
  );
  return structuredClone({
    rows: rows.slice(offset, offset + 25),
    total: rows.length,
    days: settings.days,
    services: services(),
    settings,
    usage: { calls: 0, cost: 0, unpriced: 0 },
    stats: {
      total: projects.length,
      clients: clients.size,
      usable: projects.filter((p) => ref(p)).length,
      queued: 0,
    },
  });
}
export {matches,update,projects,ref}
