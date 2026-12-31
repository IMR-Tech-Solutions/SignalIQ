"use client";
import Operations,{ProfileAssets} from "./Operations";
import Growth from "./Growth";
import Sales from "./Sales";
import {ChartNoAxesCombined, FilePenLine} from "lucide-react";
import Partners from "./Partners";
import {Handshake} from "lucide-react";
import MailPanel from "./Mail";
import { CalendarClock } from "lucide-react";
import Drafts,{DraftSettings} from "./Drafts";
import { ContactProviders } from "./Contacts";
import Engine from "./Engine";
import {Radio} from "lucide-react";
import Projects from "./Projects";
import {FolderKanban} from "lucide-react";
import Profile from "./Profile";
import {Building} from "lucide-react";
import Master from "./Master";
import Knowledge, {Alerts} from "./Knowledge";
import Types, {Classifier} from "./Types";
import {Database, Library, Tags} from "lucide-react";
import { useEffect, useState, FormEvent, ReactNode } from "react";
import {
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  ArrowRight,
  ShieldCheck,
  Building2,
  Users,
  Settings2,
  UserRound,
  LogOut,
  Plus,
  Search,
  Pencil,
  ChevronRight,
  X,
  Check,
  Activity,
  Globe2,
  Layers3,
} from "lucide-react";
import { Logo, Signal } from "./Signal";

type Member = {
  id: string;
  email: string;
  name: string;
  role: string;
  commercial_owner: boolean;
  platform_admin: boolean;
  active: boolean;
  must_change: boolean;
};
type Session = { user: Member; workspace: string; timezone: string };
type Options = { zones: string[]; maintenance: boolean };
type Submit = (data: Record<string, string>) => Promise<void>;
async function api(path: string, data?: object, method = "POST") {
  const res = await fetch("/api/" + path, {
    method: data ? method : "GET",
    headers: { "Content-Type": "application/json", "X-SignalIQ": "1" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    if (res.status === 401 && !["me", "login"].includes(path))
      location.reload();
    throw Error(
      (await res.json().catch(() => null))?.detail ||
        "Workspace unavailable. Please try again.",
    );
  }
  return res.json();
}

function Password({
  name = "password",
  label = "Password",
  placeholder = "Enter your password",
  fresh = false,
}: {
  name?: string;
  label?: string;
  placeholder?: string;
  fresh?: boolean;
}) {
  const [shown, show] = useState(false);
  return (
    <label>
      {label}
      <span className="field">
        <LockKeyhole />
        <input
          name={name}
          type={shown ? "text" : "password"}
          required
          minLength={fresh ? 12 : 1}
          maxLength={256}
          autoComplete={fresh ? "new-password" : "current-password"}
          placeholder={placeholder}
        />
        <button
          type="button"
          aria-label={shown ? "Hide password" : "Show password"}
          onClick={() => show(!shown)}
        >
          {shown ? <EyeOff /> : <Eye />}
        </button>
      </span>
    </label>
  );
}
function Form({
  children,
  button,
  submit,
}: {
  children: ReactNode;
  button: string;
  submit: Submit;
}) {
  const [error, set] = useState(""),
    [busy, work] = useState(false);
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    work(true);
    set("");
    const form = e.currentTarget;
    try {
      await submit(
        Object.fromEntries(new FormData(form)) as Record<string, string>,
      );
      form.reset();
    } catch (err) {
      set((err as Error).message);
    } finally {
      work(false);
    }
  }
  return (
    <form onSubmit={send} className="grid gap-5">
      {children}
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>
        {busy ? "Please wait…" : button}
        {button === "Sign in" && <ArrowRight size={19} />}
      </button>
    </form>
  );
}
function Login({ refresh }: { refresh: () => Promise<void> }) {
  const [help, set] = useState(false);
  return (
    <main className="entry">
      <section className="art">
        <Logo />
        <Signal />
        <div className="pitch">
          <div className="eyebrow flex gap-3 items-center">
            <i />
            Sales intelligence
          </div>
          <h2>
            Turn signals into
            <br />
            <em>signed business.</em>
          </h2>
        </div>
      </section>
      <section className="login">
        <Logo />
        <div className="credentials">
          <h1>Welcome back</h1>
          <p>Sign in to your SignalIQ workspace.</p>
          <Form
            button="Sign in"
            submit={async (data) => {
              await api("login", data);
              await refresh();
            }}
          >
            <label>
              Work email
              <span className="field">
                <Mail />
                <input
                  type="email"
                  name="email"
                  autoComplete="username"
                  required
                  placeholder="you@company.com"
                />
              </span>
            </label>
            <Password />
          </Form>
          <div className="help">
            <button aria-expanded={help} onClick={() => set(!help)}>
              Need help signing in?
            </button>
            {help && (
              <p>
                Ask your IMR administrator to check your account status and work
                email. For first access, use the temporary password they
                provided.
              </p>
            )}
          </div>
        </div>
        <footer>
          <ShieldCheck size={16} />
          Private workspace<span>•</span>Introspective Market Research
        </footer>
      </section>
    </main>
  );
}
function Account({ changed }: { changed: () => Promise<void> }) {
  return (
    <div className="panel narrow">
      <h2>Change password</h2>
      <p>Use at least 12 characters. Other sessions will be signed out.</p>
      <Form
        button="Update password"
        submit={async ({ confirm, ...data }) => {
          if (confirm !== data.password)
            throw Error("New passwords must match.");
          await api("password", data);
          await changed();
        }}
      >
        <Password label="Current password" name="current" />
        <Password
          fresh
          label="New password"
          placeholder="At least 12 characters"
        />
        <Password
          fresh
          label="Confirm password"
          name="confirm"
          placeholder="Repeat new password"
        />
      </Form>
    </div>
  );
}

function Edit({
  member,
  owner,
  close,
  saved,
}: {
  member?: Member;
  owner?: Member;
  close: () => void;
  saved: () => Promise<void>;
}) {
  const [role, set] = useState(member?.role || "Executive"),
    [active, toggle] = useState(member?.active ?? true);
  return (
    <dialog
      ref={(node) => {
        if (node && !node.open) node.showModal();
      }}
      onCancel={close}
      aria-label="Team member"
    >
      <div className="flex justify-between items-center mb-6">
        <h2>{member ? "Edit access" : "Add member"}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <Form
        button={member ? "Save changes" : "Create account"}
        submit={async (data) => {
          const access = {
            role,
            active,
            commercial_owner: data.owner === "on",
          };
          if (member) await api("team/" + member.id, access, "PATCH");
          else
            await api("team", {
              ...access,
              name: data.name,
              email: data.email,
              password: data.password,
            });
          await saved();
        }}
      >
        {member ? (
          <div>
            <b>{member.name}</b>
            <p>{member.email}</p>
          </div>
        ) : (
          <>
            <label>
              Full name
              <input required name="name" maxLength={100} />
            </label>
            <label>
              Work email
              <input required type="email" name="email" />
            </label>
            <Password
              fresh
              label="Temporary password"
              placeholder="At least 12 characters"
            />
            <small>
              Share this password privately. The member must change it on first
              sign-in. No email will be sent.
            </small>
          </>
        )}
        <label>
          Role
          <select value={role} onChange={(e) => set(e.target.value)}>
            <option>Executive</option>
            <option>Manager</option>
            <option>Admin</option>
          </select>
        </label>
        {role === "Admin" && (
          <small>IMR Admins also receive Platform Admin access.</small>
        )}
        {member && (
          <label className="check">
            <input
              type="checkbox"
              checked={active}
              onChange={(e) => toggle(e.target.checked)}
            />
            Active account
          </label>
        )}
        {role === "Manager" && active && (
          <>
            <label className="check">
              <input
                name="owner"
                type="checkbox"
                defaultChecked={member?.commercial_owner}
              />
              Commercial owner
            </label>
            {owner && owner.id !== member?.id && (
              <small>Assigning ownership replaces {owner.name}.</small>
            )}
          </>
        )}
      </Form>
    </dialog>
  );
}

function Team({
  user,
  notify,
}: {
  user: Member;
  notify: (message: string) => void;
}) {
  const [team, set] = useState<Member[]>([]),
    [search, filter] = useState(""),
    [editing, edit] = useState<Member | null | undefined>(null),
    [error, fail] = useState("");
  async function load() {
    set(await api("team"));
  }
  useEffect(() => {
    load().catch((e) => fail(e.message));
  }, []);
  const admin = user.role === "Admin",
    owner = team.find((m) => m.commercial_owner);
  const rows = team.filter((m) =>
    [m.name, m.email, m.role]
      .join(" ")
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  );
  return (
    <>
      <div className="toolbar flex flex-wrap gap-3 items-center justify-between">
        <span className="field">
          <Search />
          <input
            type="search"
            aria-label="Search members"
            placeholder="Search members"
            value={search}
            onChange={(e) => filter(e.target.value)}
          />
        </span>
        {admin && (
          <button className="primary" onClick={() => edit(undefined)}>
            <Plus />
            Add member
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="table">
        <table>
          <thead>
            <tr>
              <th>Member</th>
              <th>Role</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.id}>
                <td>
                  <b>{m.name}</b>
                  {m.id === user.id ? " (you)" : ""}
                  <small>{m.email}</small>
                </td>
                <td>
                  {m.role}
                  <small>
                    {m.commercial_owner
                      ? "Commercial owner"
                      : m.platform_admin
                        ? "Platform Admin"
                        : ""}
                  </small>
                </td>
                <td>
                  <span className={m.active ? "badge" : "inactive"}>
                    {m.active ? "Active" : "Inactive"}
                  </span>
                </td>
                <td>
                  {admin && user.id !== m.id && (
                    <button
                      aria-label={"Edit " + m.name}
                      onClick={() => edit(m)}
                    >
                      <Pencil size={17} />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <p className="p-5">No matching members</p>}
      </div>
      <p className="mt-5">Commercial owner · {owner?.name || "Unassigned"}</p>
      {editing !== null && (
        <Edit
          member={editing}
          owner={owner}
          close={() => edit(null)}
          saved={async () => {
            await load();
            edit(null);
            notify("Team updated");
          }}
        />
      )}
    </>
  );
}
function Settings({
  session,
  changed,
}: {
  session: Session;
  changed: () => Promise<void>;
}) {
  const [options, set] = useState<Options>(),
    [version, vector] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    api("settings")
      .then(set)
      .catch((e) => fail(e.message));
    if (session.user.platform_admin)
      api("platform")
        .then((x) => vector(x.vector))
        .catch((e) => fail(e.message));
  }, [session]);
  return (
    <div className="grid gap-5 narrow">
      {error && <p role="alert">{error}</p>}
      <div className="panel">
        <h2>Workspace</h2>
        <p>{session.workspace}</p>
        {options && (
          <Form
            key={session.timezone}
            button="Save changes"
            submit={async (data) => {
              await api("settings", data, "PATCH");
              await changed();
            }}
          >
            <label>
              Time zone
              <select name="timezone" defaultValue={session.timezone}>
                {options.zones.map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </select>
            </label>
          </Form>
        )}
      </div>
      <div className="panel">
        <h2>System</h2>
        {options && (
          <div className="line">
            <Activity />
            Scheduled jobs{" "}
            <b>{options.maintenance ? "Running" : "Awaiting heartbeat"}</b>
          </div>
        )}
        {version && (
          <div className="line">
            <Layers3 />
            Vector search<b>{version}</b>
          </div>
        )}
      </div>
      <DraftSettings api={api}/>
      <MailPanel api={api} user={session.user} settings/>
      {session.user.platform_admin && <ContactProviders api={api}/>}
      {session.user.platform_admin && <Classifier api={api}/>}
      <div className="panel">
        <h2>Integrations</h2>
        {[
          "Research models",

          "Calling",
          "Calendar & CRM",
        ].map((s) => (
          <div key={s} className="line">
            {s}
            <small>Planned</small>
          </div>
        ))}
      </div>
    </div>
  );
}
export default function Page() {
  const [session, set] = useState<Session | null>(),
    [dossierId, chooseCompany] = useState(""),
    [draftSignal, chooseDraft] = useState(""),
    [page, navigate] = useState("Workspace"),
    [message, notify] = useState("");
  async function refresh() {
    set(await api("me"));
  }
  useEffect(() => {
    if(new URLSearchParams(location.search).has("mail")) navigate("Sequences");
    refresh().catch(() => set(null));
  }, []);
  useEffect(() => {
    const timer = setTimeout(() => notify(""), 4000);
    return () => clearTimeout(timer);
  }, [message]);
  function go(name:string){chooseCompany("");chooseDraft("");navigate(name)}
  if (session === undefined)
    return (
      <div className="loading">
        <Logo />
      </div>
    );
  if (!session) return <Login refresh={refresh} />;
  const { user, workspace, timezone } = session;
  const items = [
    { name: "Workspace", icon: Building2 },
    {name:"Sales",icon:ChartNoAxesCombined},
    {name:"Growth",icon:Activity},
    {name:"Operations",icon:Layers3},
    ...(user.role==="Manager"?[{name:"Proposal Studio",icon:FilePenLine}]:[]),
    {name:"Signal Engine",icon:Radio},
    {name:"Drafts",icon:Mail},
    {name:"Partners",icon:Handshake},
    {name:"Sequences",icon:CalendarClock},
    ...(user.platform_admin ? [{ name: "Knowledge Centre", icon: Library }] : []),
    ...(user.role!=="Executive"?[{name:"Signal types",icon:Tags}]:[]),
    {name:"Company Profile",icon:Building},
    {name:"Project Database",icon:FolderKanban},
    { name: "Master database", icon: Database },
    { name: "Team", icon: Users },
    { name: "Settings", icon: Settings2 },
    { name: "My account", icon: UserRound },
  ].filter(
    ({ name }) =>
      name === "My account" ||
      (!user.must_change &&
        (name !== "Team" || user.role !== "Executive") &&
        (name !== "Settings" || user.role === "Admin")),
  );
  const current = user.must_change ? "My account" : page;
  async function logout() {
    try {
      await api("logout", {});
      go("Workspace");
      set(null);
      notify("");
    } catch {
      notify("Unable to sign out. Please retry.");
    }
  }
  return (
    <div className="shell">
      <aside>
        <Logo />
        <nav>
          {items.map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={current === name ? "selected" : ""}
              onClick={() => go(name)}
            >
              <Icon />
              {name}
            </button>
          ))}
        </nav>
        <button onClick={logout}>
          <LogOut />
          Sign out
        </button>
      </aside>
      <main>
        <header>
          <span>IMR</span>
          <ChevronRight size={16} />
          {current}
          <button
            className="avatar"
            aria-label="My account"
            onClick={() => go("My account")}
          >
            {user.name.slice(0, 1).toUpperCase()}
          </button>
        </header>
        <article>
          <h1>{current}</h1>
          {message && (
            <div className="notice" role="status">
              <Check size={16} />
              {message}
            </div>
          )}
          {!user.must_change && ["Manager","Admin"].includes(user.role) && <Alerts key={user.id} api={api} />}
          {current === "Knowledge Centre" && user.platform_admin && <Knowledge api={api} notify={notify}/>}
          {current === "Workspace" && (
            <>
              <div className="banner">
                <Signal />
                <h2>Welcome, {user.name}</h2>
                <p>{workspace}</p>
              </div>
              <div className="panel">
                <h2>Workspace details</h2>
                <div className="line">
                  <Globe2 />
                  Time zone<b>{timezone}</b>
                </div>
                <div className="line">
                  <ShieldCheck />
                  Your access
                  <b>
                    {user.role}
                    {user.commercial_owner ? " · Commercial owner" : ""}
                    {user.platform_admin ? " · Platform Admin" : ""}
                  </b>
                </div>
                {items.slice(1).map(({ name, icon: Icon }) => (
                  <button key={name} className="line" onClick={() => go(name)}>
                    <Icon />
                    {name}
                    <ChevronRight className="ml-auto" />
                  </button>
                ))}
              </div>
            </>
          )}
          {["Sales","Proposal Studio"].includes(current) && <Sales key={current} api={api} user={user} studio={current==="Proposal Studio"} go={go}/>}
          {current==="Signal Engine" && <Engine onDossier={cid=>{chooseCompany(cid);navigate("Growth");window.scrollTo(0,0)}} onDraft={sid=>{chooseDraft(sid);navigate("Drafts");window.scrollTo(0,0)}} api={api} user={user} notify={notify}/>}
          {current==="Growth" && <Growth initial={dossierId} api={api} user={user} go={go} draft={sid=>{chooseDraft(sid);navigate("Drafts");window.scrollTo(0,0)}}/>}
          {current==="Operations" && <Operations api={api} user={user}/> }
          {current==="Partners" && <Partners api={api} user={user} draft={sid=>{chooseDraft(sid);navigate("Drafts");window.scrollTo(0,0)}}/>}
          {current==="Sequences" && <MailPanel api={api} user={user}/>}
          {current==="Drafts" && <Drafts schedule={()=>go("Sequences")} api={api} user={user} initial={draftSignal} clear={()=>chooseDraft("")}/>}
          {current==="Signal types" && user.role!=="Executive" && <Types api={api} notify={notify}/>}
          {current==="Company Profile" && user.role!=="Admin" && <ProfileAssets api={api} user={user}/> }
          {current==="Company Profile" && <Profile user={user} api={api} notify={notify}/>}
          {current==="Project Database" && <Projects api={api} user={user} notify={notify}/>}
          {current === "Master database" && <Master admin={user.platform_admin} api={api} notify={notify} />}
          {current === "Team" && <Team user={user} notify={notify} />}
          {current === "Settings" && (
            <Settings
              session={session}
              changed={async () => {
                await refresh();
                notify("Workspace updated");
              }}
            />
          )}
          {current === "My account" && (
            <>
              <p className="mb-6">
                {user.must_change
                  ? "Change your temporary password to access the workspace."
                  : user.name + " · " + user.email}
              </p>
              <Account
                changed={async () => {
                  await refresh();
                  notify("Password updated");
                  go("Workspace");
                }}
              />
            </>
          )}
        </article>
      </main>
    </div>
  );
}
