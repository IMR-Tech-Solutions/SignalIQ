import { companies, signals, insert } from "./masterDemo";
import { entries, offlineProfile } from "./profileDemo";
import { matches, update } from "./projectsDemo";
import { active } from "./typesDemo";
import { sources, offlineKnowledge } from "./knowledgeDemo";
type R = Record<string, any>;
const views = new Map<string, Map<string, R>>(),
  copies = new Map<string, R>();
let settings: R = {
  provider: "OpenAI",
  enabled: false,
  model: "Offline fixture",
};
function rows() {
  update();
  return signals
    .filter((s) => s.lifecycle !== "Archived" && s.sources && s.event_date)
    .map((s) => {
      const c = companies.find((c) => c.id === s.company_id)!;
      return {
        ...s,
        links: s.sources.split(" "),
        company: c.legal_name,
        industry: c.industry,
        country: c.country,
        region: c.region,
        city: c.city,
        already_client: c.already_client,
      };
    })
    .sort((a, b) => b.event_date.localeCompare(a.event_date));
}
export function offlineEngine(path: string, d: R = {}, user: R) {
  const [route, query] = path.split("?"),
    [, op, action] = route.split("/");
  if (!views.has(user.id)) views.set(user.id, new Map());
  const personal = views.get(user.id)!,
    types = active();
  if (!op)
    return structuredClone({
      types,
      companies,
      views: [...personal.values()],
      settings,
      usage: { calls: 0, cost: 0, unpriced: 0 },
    });
  if (op === "view") {
    if (d.filters) personal.set(d.name, d);
    else personal.delete(d.name);
    return { message: d.filters ? "View saved" : "View removed" };
  }
  if (op === "settings") {
    settings = d;
    return { message: "Simulation settings updated" };
  }
  if (op === "fetch") {
    const ids = sources
      .filter(
        (x) =>
          ["Active", "Failing"].includes(x.status) &&
          (!x.signal_types?.length ||
            d.types.some((t: string) => x.signal_types.includes(t))),
      )
      .map((x) => x.id);
    offlineKnowledge(
      "knowledge/bulk",
      { ids, action: "Fetch now" },
      "POST",
      user,
    );
    return { message: ids.length + " simulated source refreshes" };
  }
  if (op === "manual") {
    const t = types.find((t) => t.name === d.kind);
    if (!t) throw Error("Choose an active type.");
    return insert("signals", {
      ...d,
      type_version: t.version,
      freshness: t.definition.freshness,
    });
  }
  if (op === "list") {
    if (d.start && d.end && d.start > d.end)
      throw Error("Check the date range.");
    const offset = Number(new URLSearchParams(query).get("offset"));
    const result = rows().filter(s=>!s.partner).filter(
      (s) =>
        d.types.includes(s.kind) &&
        (!d.industries.length || d.industries.includes(s.industry)) &&
        ["country", "city", "region", "confidence"].every(
          (k) => !d[k] || d[k] === s[k],
        ) &&
        (!d.start || s.event_date >= d.start) &&
        (!d.end || s.event_date <= d.end) &&
        s.sources.toLowerCase().includes((d.source || "").toLowerCase()) &&
        [s.company, s.headline, s.summary]
          .join(" ")
          .toLowerCase()
          .includes((d.search || "").toLowerCase()),
    );
    return { rows: result.slice(offset, offset + 25), total: result.length };
  }
  const signal = rows().find((s) => s.id === op)!;
  const services = entries.filter(
    (e) =>
      e.section === "Services" &&
      e.active &&
      e.triggers.some((t: R) => t.kind === "Signal"),
  );
  if (!copies.has(op))
    copies.set(op, {
      work: {
        owner: user.name,
        owner_id: user.id,
        version: 1,
        status: "Opened",
      },
    });
  const copy = copies.get(op)!,
    work = copy.work;
  if (work.owner_id !== user.id && user.role === "Executive")
    throw Error("Another member owns this working copy.");
  const refs = matches(
    [signal.headline, signal.summary, signal.country, signal.industry].join(
      " ",
    ),
  );
  if (action === "assess") {
    const m = offlineProfile(
      "profile/match",
      { kind: "Signal", name: signal.kind, body: signal.headline },
      user,
    ) as R;
    copy.fit = {
      result: m.result,
      status: m.status,
      assessment: {
        score: null,
        awaiting_dossier: true,
        issue:
          "Compatibility scoring is on hold until a full company dossier is available.",
        segment: "Unknown",
        capacity: "Unknown",
        recommendation: "Hold",
        citations: [],
      },
    };
    copy.ids = refs.slice(0, 3).map((r) => r.id);
    work.version++;
    work.status = "Assessed";
  }
  if (action === "override") {
    if (!d.reason || (!d.service_id && !d.recommendation))
      throw Error("Choose an override and a reason.");
    if (signal.already_client && d.recommendation === "Pursue")
      throw Error("Cold outreach is blocked for existing clients.");
    if (d.service_id) {
      work.service_id = d.service_id;
      work.pitch = services
        .find((e) => e.id === d.service_id)!
        .triggers.filter((t: R) => t.kind === "Signal")[d.trigger].pitch;
    }
    if (d.recommendation) work.recommendation = d.recommendation;
    work.version++;
    work.reason = d.reason;
    work.status = "Overridden";
  }
  const projects = refs
    .filter((r) => copy.ids?.includes(r.id))
    .map((r) => ({
      ...r,
      reason: r.score
        ? "Shared topic or location"
        : "No text overlap. Review before use.",
    }));
  return structuredClone({
    signal,
    work,
    fit: copy.fit,
    projects,
    services,
    decision: signal.already_client
      ? "Hold"
      : work.recommendation || copy.fit?.assessment.recommendation || "Hold",
  });
}

export {copies};
