import {
  companies,
  signals,
  contacts,
  history,
  providers,
  policy,
  insert,
} from "./masterDemo";
import { active } from "./typesDemo";
type R = Record<string, any>;
const config: R[] = providers
  .filter((v) => v.name !== "Manual")
  .map((p, i) => ({
    name: p.name,
    version: 1,
    connected: i === 0,
    configured: i === 0,
    enabled: i === 0,
    priority: i + 1,
    credit_cap: i ? 0 : 10,
    used: 0,
    pending: 0,
    can_find: true,
    can_verify: true,
  }));
const calls: R[] = [],
  decisions = new Map<string, R>();
const day = (n = 0) =>
  new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);
const norm = (s: string) => s.toLowerCase().trim();
const roleMatch = (r: R, roles: string[]) =>
  roles.some((x) => norm([r.role, r.title].join(" ")).includes(norm(x)));
const title = [
  "Head of strategy",
  "Head of product",
  "Head of strategy",
  "Head of strategy",
];
contacts.forEach((p, i) => {
  p.title = title[i] || p.title;
});
function charge(op: string, amount: number, user: R) {
  const p = config[0];
  if (!p.enabled || !(op === "email-verifier" ? p.can_verify : p.can_find))
    throw Error("Demo provider disabled.");
  if (p.used + amount > p.credit_cap) throw Error("Demo credit cap reached.");
  p.used += amount;
  calls.unshift({
    started_at: new Date().toISOString(),
    provider: p.name,
    operation: op,
    actor: user.name,
    http_status: 200,
    credits: amount,
    unit: "credit",
    outcome: "Simulation",
  });
}
export function offlineContacts(path: string, d: R | undefined, user: R) {
  if (path === "providers") {
    if (user.role !== "Admin") throw Error("Admin required.");
    if (!d)
      return structuredClone({
        providers: config
          .map((x) => ({
            ...x,
            reuse: providers.find((y) => y.name === x.name)!.reuse,
          }))
          .sort((a, b) => a.priority - b.priority),
        calls,
        demo: true,
      });
    const p = config.find((v) => v.name === d.name)!;
    const configured = d.clear ? false : !!d.key || p.configured;
    if (
      d.enabled &&
      (!configured ||
        !p.connected ||
        !Number(d.credit_cap) ||
        !(d.can_find || d.can_verify))
    )
      throw Error("Check provider key, connection, capabilities and cap.");
    Object.assign(p, {
      enabled: d.enabled,
      configured,
      priority: d.priority,
      can_find: d.can_find,
      can_verify: d.can_verify,
      credit_cap: Number(d.credit_cap),
      version: p.version + 1,
    });
    providers.find((v) => v.name === p.name)!.reuse = d.reuse;
    return { message: "Demo settings saved" };
  }
  const [, sid, op] = path.split("/"),
    s = signals.find((x) => x.id === sid)!,
    c = companies.find((x) => x.id === s.company_id)!;
  const roles: string[] =
    s.partnerRoles || active().find((t) => t.name === s.kind)?.definition.roles || [];
  const key = (r: R) => sid + "|" + r.email;
  const people = () => contacts.filter((x) => x.company_id === c.id);
  function rows() {
    return people().map((p) => {
      const choice = decisions.get(key(p));
      const observation = [p.verified, p.status, p.email].join("|");
      const decision =
        choice?.observation === observation ? choice?.value : null;
      const next = !p.email
        ? "Missing email"
        : ["Opted out", "Bounced"].includes(p.status)
          ? "Blocked"
          : p.status === "Invalid"
            ? "Invalid"
            : decision === "Skipped"
              ? "Skipped"
              : !p.verified
                ? "Verify"
                : p.verified < day(policy.verify_days)
                  ? "Re-verify"
                  : decision ||
                    (p.status === "Risky" ? "Review risk" : "Reusable");
      return { ...p, target: roleMatch(p, roles), observation, next };
    });
  }
  let message = "";
  if (d && op === "manual") {
    if (contacts.some((x) => norm(x.email || "") === norm(d.email)))
      throw Error("Email already recorded.");
    insert("contacts", {
      ...d,
      company_id: c.id,
      provider: "Manual",
      found: day(),
      status: "Unverified",
    });
    message = "Added to the Contact Database";
  }
  if (d && op === "find") {
    const existing = rows().find(
      (x) =>
        !["Skipped", "Invalid", "Blocked", "Missing email"].includes(x.next) &&
        (d.name
          ? norm(x.full_name) === norm(d.name)
          : roleMatch(x, d.role ? [d.role] : roles)),
    );
    if (existing)
      message =
        "Stored contact found · " +
        existing.full_name +
        " · " +
        existing.next +
        ". No provider call.";
    else {
      const i = people().length + 1;
      charge(d.name ? "email-finder" : "domain-search", 1, user);
      insert("contacts", {
        company_id: c.id,
        full_name: d.name || "Demo leader " + i,
        title: d.role || roles[0],
        role: d.role || roles[0],
        provider: "Hunter.io",
        email: "leader" + i + "@" + c.domain,
        source: "Fictional lookup",
        provider_confidence: 92,
        found: day(),
        status: d.name ? "Valid" : "Unverified",
        ...(d.name ? { verified: day(), verifier: "Hunter.io" } : {}),
      });
      message = "Simulated result added";
    }
  }
  if (d && op === "decision") {
    const p = people().find((p) => p.email === d.email)!;
    if (d.action === "verify") {
      charge("email-verifier", 0.5, user);
      p.status = p.email.startsWith("risk")
        ? "Risky"
        : p.email.startsWith("invalid")
          ? "Invalid"
          : "Valid";
      p.verified = day();
      p.verifier = "Hunter.io";
      history.unshift({ ...p });
      message = "Simulated verification · " + p.status;
    } else if (d.action === "restore") {
      decisions.delete(key(p));
      message = "Decision cleared";
    } else {
      if (d.action !== "skip")
        for (const [k, v] of decisions)
          if (k.startsWith(sid + "|") && v.value !== "Skipped")
            decisions.delete(k);
      message =
        d.action === "select"
          ? "Selected"
          : d.action === "accept"
            ? "Risk accepted"
            : "Skipped";
      decisions.set(key(p), { value: message, observation: d.observation });
    }
  }
  return structuredClone({
    company: c.legal_name,
    domain: c.domain,
    days: policy.verify_days,
    roles,
    rows: rows(),
    message,
  });
}
