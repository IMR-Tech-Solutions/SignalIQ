import base64
import html
import os
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

os.chdir(Path(__file__).parent)
Path("profile_fields.json").write_bytes(Path("../backend/profile_fields.json").read_bytes())
for component in ["Master", "Types", "Knowledge", "Profile", "Projects", "Engine", "Contacts", "Drafts", "Mail", "Partners", "Sales", "Growth", "Operations"]:
    Path(component + ".tsx").write_text(
        Path("../web/app", component + ".tsx").read_text()
    )

web = Path("../web")
page = (web / "app/page.tsx").read_text()
page = (
    page[: page.index("async function api")]
    + Path("access.ts").read_text()
    + page[page.index("function Password") :]
)
page = page.replace(
    "const [help, set] = useState(false);", 'const [demo, choose] = useState("manager");'
)
page = page.replace(
    "Sign in to your SignalIQ workspace.",
    "Use the prefilled demo account or choose another role.",
)
page = page.replace(
    '<Form\n            button="Sign in"',
    '''<div className="choices">{["Admin","Manager","Executive"].map(role=><button key={role} aria-pressed={role.toLowerCase()===demo} onClick={()=>choose(role.toLowerCase())}>{role}</button>)}</div>
          <Form key={demo} button="Sign in"''',
)
page = page.replace(
    'autoComplete="username"',
    '''defaultValue={demo+"@example.com"} autoComplete="off"''',
).replace(
    "name={name}",
    """name={name} defaultValue={label==="Password"?"Stage28DemoOnly":undefined}""",
)
page = (
    page[: page.index('<div className="help">')]
    + """<div className="help">Initial demo password · <b>Stage28DemoOnly</b></div>"""
    + page[page.index("</div>\n        <footer>") :]
)
page = (
    page.replace("Private workspace", "Offline demo")
    .replace('{options.maintenance ? "Running" : "Awaiting heartbeat"}', "Offline")
    .replace("<b>{version}</b>", "<b>Offline</b>")
    .replace(
        "Share this password privately. The member must change it on first",
        "Use a made-up password. The member must change it on first",
    )
)
page += '\ncreateRoot(document.getElementById("app")!).render(<Page/>)'
Path("page.tsx").write_text(page)
Path("Signal.tsx").write_text((web / "app/Signal.tsx").read_text())
subprocess.run(
    [
        "node_modules/.bin/esbuild",
        "page.tsx",
        "--bundle",
        "--alias:lucide-react=./node_modules/lucide-react/dist/cjs/lucide-react.js",
        "--jsx=automatic",
        "--minify",
        "--outfile=demo.js",
    ],
    check=True,
)
css = next((web / "out/_next/static/css").glob("*.css")).read_text()
css = re.sub(
    r"url\(/_next/([^)]+)\)",
    lambda m: (
        "url(data:font/woff2;base64,"
        + base64.b64encode((web / "out/_next" / m[1]).read_bytes()).decode()
        + ")"
    ),
    css,
)
css += """.choices{display:flex;gap:6px;margin-bottom:22px}.choices button{flex:1;border:1px solid #cbd6dc;border-radius:8px;padding:9px 3px;font-size:14px}.choices button[aria-pressed=true]{color:#00665c;border-color:#00786c;background:#ddf7ef}#info{background:#123649;color:white;text-align:center;font-size:13px;padding:8px;line-height:20px}.entry,.shell{min-height:calc(100svh - 36px)}.help{font-size:13px}"""
js = Path("demo.js").read_text().replace("</script", "<\\/script")
Path("./SignalIQ-Stage-28-Demo.html").write_text(
    """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; form-action 'none'"><title>SignalIQ · Stage 28 offline demo</title><style>"""
    + css
    + """</style></head><body><div id="info">Stage 28 demo · Simulated AI and reads · Fictional data · Changes reset on reload</div><div id="app"></div><script>"""
    + js
    + """</script></body></html>"""
)

f = Path("./SignalIQ-Stage-28-Demo.html")
lic = "Inter\n" + Path("Inter-LICENSE").read_text()
for k in ["react", "react-dom", "scheduler", "lucide-react"]:
    lic += "\n" + k + "\n" + Path("node_modules", k, "LICENSE").read_text()
f.write_text(
    f.read_text().replace(
        "</body>",
        '<template id="licenses"><pre>' + html.escape(lic) + "</pre></template></body>",
    )
)
with ZipFile(f.with_suffix(".zip"), "w", ZIP_DEFLATED) as z:
    z.write(f, f.name)
with ZipFile(f.with_suffix(".zip")) as z:
    assert z.read(f.name) == f.read_bytes()
