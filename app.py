"""
ExpenseDesk: Receipt -> Reimbursement
-------------------------------------
Claude reads the receipt photo (in the customer's own Claude chat) and calls our
MCP tools. This app only STORES, EDITS and APPROVES claims. NO AI inside.

One file, three parts:
  1. Database  (SQLite, built into Python, zero setup)
  2. MCP tools (what Claude can call)
  3. Web pages (what a human sees and edits)
"""

import os
import sqlite3
import html
import csv
import io
from datetime import date

from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.middleware.sessions import SessionMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

# ---------- Settings (change via environment variables on your host) ----------
ADMIN_USER = os.getenv("ADMIN_USER", "demo")            # test login
ADMIN_PASS = os.getenv("ADMIN_PASS", "demo123")         # test password
MCP_SECRET = os.getenv("MCP_SECRET", "change-me-secret")  # hidden part of MCP URL
SESSION_KEY = os.getenv("SESSION_KEY", "dev-session-key")
DB_FILE = os.getenv("DB_FILE", "claims.db")

STATUSES = ["pending", "approved", "rejected"]


# =============================================================================
# 1. DATABASE
# =============================================================================
def db():
    """Open a connection. Rows behave like dictionaries."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the claims table if it doesn't exist yet."""
    with db() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vendor TEXT, amount REAL, currency TEXT,
                spent_on TEXT, category TEXT, notes TEXT,
                status TEXT DEFAULT 'pending'
            )"""
        )


init_db()


# =============================================================================
# 2. MCP TOOLS (Claude calls these)
# =============================================================================
# DNS-rebinding protection is for local servers; turn it off so it works online.
mcp = FastMCP(
    "ExpenseDesk",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


@mcp.tool()
def create_claim(vendor: str, amount: float, currency: str = "INR",
                 spent_on: str = "", category: str = "Other", notes: str = "") -> dict:
    """Create an expense claim from a receipt. Read the receipt photo first, then
    pass vendor, total amount, currency, date (YYYY-MM-DD), category and notes."""
    spent_on = spent_on or str(date.today())
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO claims (vendor, amount, currency, spent_on, category, notes) "
            "VALUES (?,?,?,?,?,?)",
            (vendor, amount, currency, spent_on, category, notes),
        )
        return {"id": cur.lastrowid, "status": "pending", "message": "Claim created"}


@mcp.tool()
def list_claims(status: str = "") -> list[dict]:
    """List claims. Optional status filter: pending, approved or rejected."""
    with db() as conn:
        if status:
            rows = conn.execute("SELECT * FROM claims WHERE status=? ORDER BY id DESC", (status,))
        else:
            rows = conn.execute("SELECT * FROM claims ORDER BY id DESC")
        return [dict(r) for r in rows]


@mcp.tool()
def update_claim(id: int, vendor: str = "", amount: float = -1, currency: str = "",
                 spent_on: str = "", category: str = "", notes: str = "") -> dict:
    """Edit a claim. Only the fields you pass are changed."""
    fields = {"vendor": vendor, "currency": currency, "spent_on": spent_on,
              "category": category, "notes": notes}
    fields = {k: v for k, v in fields.items() if v}   # drop empty ones
    if amount >= 0:
        fields["amount"] = amount
    if not fields:
        return {"message": "Nothing to update"}
    sets = ", ".join(f"{k}=?" for k in fields)
    with db() as conn:
        conn.execute(f"UPDATE claims SET {sets} WHERE id=?", (*fields.values(), id))
    return {"id": id, "message": "Claim updated"}


# =============================================================================
# 3. WEB APP (humans use this)
# =============================================================================
# Mount MCP under a secret path -> https://your-app/<MCP_SECRET>/mcp
mcp_asgi = mcp.streamable_http_app()
app = FastAPI(lifespan=lambda a: mcp.session_manager.run())
app.add_middleware(SessionMiddleware, secret_key=SESSION_KEY)
app.mount(f"/{MCP_SECRET}", mcp_asgi)


def e(x):
    """Escape text so users can't inject HTML."""
    return html.escape(str(x if x is not None else ""))


def page(body: str) -> HTMLResponse:
    """Wrap content in a tiny HTML page with minimal styling."""
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ExpenseDesk</title>
<style>
 body{{font-family:system-ui,sans-serif;max-width:820px;margin:24px auto;padding:0 12px}}
 table{{width:100%;border-collapse:collapse}} td,th{{padding:8px;border-bottom:1px solid #ddd;text-align:left}}
 input,select{{padding:6px;margin:4px 0;width:100%;box-sizing:border-box}}
 button{{padding:8px 14px;cursor:pointer}} .tag{{padding:2px 8px;border-radius:10px;background:#eee}}
 .approved{{background:#c8f0c8}} .rejected{{background:#f6c6c6}}
</style></head><body>
<h2>🧾 ExpenseDesk</h2>{body}</body></html>""")


def logged_in(request: Request) -> bool:
    return request.session.get("user") == ADMIN_USER


def login_page(error: str = "") -> HTMLResponse:
    """A centered, nicer-looking login card (its own full page)."""
    err = f"<p class='err'>{e(error)}</p>" if error else ""
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ExpenseDesk - Login</title>
<style>
 body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
      font-family:system-ui,sans-serif;background:linear-gradient(135deg,#4f46e5,#9333ea)}}
 .card{{background:#fff;padding:36px 32px;border-radius:16px;width:320px;
       box-shadow:0 10px 30px rgba(0,0,0,.25);text-align:center}}
 .logo{{font-size:42px}} h1{{margin:6px 0 4px;font-size:24px}}
 .sub{{color:#666;margin:0 0 20px;font-size:14px}}
 input{{width:100%;padding:11px;margin:6px 0;border:1px solid #ccc;border-radius:8px;
       box-sizing:border-box;font-size:15px}}
 input:focus{{outline:2px solid #4f46e5;border-color:transparent}}
 button{{width:100%;padding:12px;margin-top:10px;border:0;border-radius:8px;
        background:#4f46e5;color:#fff;font-size:16px;cursor:pointer}}
 button:hover{{background:#4338ca}} .err{{color:#c00;font-size:14px;margin:0 0 8px}}
</style></head><body><div class="card">
 <div class="logo">🧾</div><h1>ExpenseDesk</h1>
 <p class="sub">Receipts in. Reimbursements out.</p>{err}
 <form method="post">
  <input name="username" placeholder="Username" required autofocus>
  <input name="password" type="password" placeholder="Password" required>
  <button>Log in</button></form>
</div></body></html>""")


@app.get("/login", response_class=HTMLResponse)
def login_form():
    return login_page()


@app.post("/login")
def login(request: Request, username: str = Form(), password: str = Form()):
    if username == ADMIN_USER and password == ADMIN_PASS:
        request.session["user"] = username
        return RedirectResponse("/", status_code=303)
    return login_page("Wrong username or password")


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/", response_class=HTMLResponse)
def home(request: Request, status: str = ""):
    if not logged_in(request):
        return RedirectResponse("/login", status_code=303)
    with db() as conn:
        if status:
            rows = conn.execute("SELECT * FROM claims WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM claims ORDER BY id DESC").fetchall()
    trs = "".join(
        f"<tr><td>#{r['id']}</td><td>{e(r['vendor'])}</td>"
        f"<td>{e(r['currency'])} {r['amount']:.2f}</td><td>{e(r['category'])}</td>"
        f"<td><span class='tag {e(r['status'])}'>{e(r['status'])}</span></td>"
        f"<td><a href='/claim/{r['id']}'>Open</a></td></tr>"
        for r in rows
    ) or "<tr><td colspan=6>No claims yet. Ask Claude to add a receipt!</td></tr>"
    filters = " | ".join(f"<a href='/?status={s}'>{s}</a>" for s in STATUSES)
    return page(f"""<p><a href='/'>all</a> | {filters} | <a href='/export.csv'>Export CSV</a>
      | <a href='/logout'>Logout</a></p>
      <table><tr><th>ID</th><th>Vendor</th><th>Amount</th><th>Category</th><th>Status</th><th></th></tr>{trs}</table>""")


@app.get("/claim/{cid}", response_class=HTMLResponse)
def claim_view(request: Request, cid: int):
    if not logged_in(request):
        return RedirectResponse("/login", status_code=303)
    with db() as conn:
        r = conn.execute("SELECT * FROM claims WHERE id=?", (cid,)).fetchone()
    if not r:
        return page("<p>Not found. <a href='/'>Back</a></p>")
    opts = "".join(f"<option {'selected' if s == r['status'] else ''}>{s}</option>" for s in STATUSES)
    return page(f"""<p><a href='/'>← Back</a></p>
    <form method="post">
      Vendor<input name="vendor" value="{e(r['vendor'])}">
      Amount<input name="amount" type="number" step="0.01" value="{r['amount']}">
      Currency<input name="currency" value="{e(r['currency'])}">
      Date<input name="spent_on" value="{e(r['spent_on'])}">
      Category<input name="category" value="{e(r['category'])}">
      Notes<input name="notes" value="{e(r['notes'])}">
      Status<select name="status">{opts}</select>
      <button>Save</button></form>""")


@app.post("/claim/{cid}")
def claim_save(request: Request, cid: int, vendor: str = Form(), amount: float = Form(),
               currency: str = Form(), spent_on: str = Form(), category: str = Form(),
               notes: str = Form(""), status: str = Form()):
    if not logged_in(request):
        return RedirectResponse("/login", status_code=303)
    with db() as conn:
        conn.execute(
            "UPDATE claims SET vendor=?, amount=?, currency=?, spent_on=?, category=?, notes=?, status=? WHERE id=?",
            (vendor, amount, currency, spent_on, category, notes, status, cid),
        )
    return RedirectResponse("/", status_code=303)


@app.get("/export.csv")
def export_csv(request: Request):
    if not logged_in(request):
        return RedirectResponse("/login", status_code=303)
    with db() as conn:
        rows = conn.execute("SELECT * FROM claims ORDER BY id").fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["id", "vendor", "amount", "currency", "spent_on", "category", "notes", "status"])
    for r in rows:
        w.writerow([r[k] for k in r.keys()])
    return Response(out.getvalue(), media_type="text/csv")
