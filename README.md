# ExpenseDesk: Receipt -> Reimbursement (no AI inside)

Claude reads the receipt photo -> calls MCP tools -> claim lands here -> a human edits and approves.

## Run locally
    pip install -r requirements.txt
    uvicorn app:app --reload
    # open http://localhost:8000  (login: demo / demo123)

## Deploy (Render, free tier)
1. Push these 3 files to a GitHub repo.
2. Render -> New Web Service -> pick the repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Env vars: `ADMIN_USER`, `ADMIN_PASS`, `MCP_SECRET` (long random text), `SESSION_KEY` (random text)

## Connect to Claude
1. Claude -> Settings -> Connectors -> Add custom connector
2. URL: `https://YOUR-APP.onrender.com/<MCP_SECRET>/mcp`
3. Save. Then in chat: upload a receipt photo and say "Add this to ExpenseDesk".

## Tools Claude gets
- `create_claim`  - new claim from a receipt
- `list_claims`   - view claims (optional status filter)
- `update_claim`  - fix any field

## Notes
- Free hosting wipes the SQLite file on restart. Fine for a demo; re-seed before recording.
- No AI keys anywhere in this code.
