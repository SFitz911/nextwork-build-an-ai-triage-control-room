"""Harbor Desk: a small triage control room. Each submitted issue gets a decision card (priority, team, review status and the
signals that drove it). Risky issues are held for approval; an override needs a written reason. /eval scores the triage against
my labelled cases and says whether it's safe to roll out."""
import json, re, time, uuid
from flask import Flask, request, jsonify, Response
TEAMS = {"payments": r"refund|charge|invoice|card|payment|billing", "identity": r"login|password|sso|2fa|account locked|sign.?in",
         "platform": r"outage|down|latency|timeout|5\d\d|database|deploy", "app": r"button|page|layout|typo|css|mobile app|screen"}
RISK = {"security": r"leak|exposed|breach|token|credential|injection|vulnerab", "data loss": r"deleted|data loss|corrupt|wiped",
        "money": r"double charge|charged twice|refund all|payout", "wide impact": r"all users|everyone|outage|whole site"}
P1 = r"outage|down|all users|everyone|charged twice|double charge|data loss|breach|exposed"
P3 = r"typo|cosmetic|minor|nice to have|spacing|colour|color"
def decide(text):
    t = text.lower(); signals = []
    team = next((k for k, pat in TEAMS.items() if re.search(pat, t)), "general")
    if team != "general": signals.append(f"team '{team}' matched: {re.search(TEAMS[team], t).group(0)}")
    risks = [k for k, pat in RISK.items() if re.search(pat, t)]; signals += [f"risk '{r}' matched: {re.search(RISK[r], t).group(0)}" for r in risks]
    prio = "P1" if re.search(P1, t) else "P3" if re.search(P3, t) else "P2"; signals.append(f"priority {prio}")
    review = "awaiting approval" if risks or prio == "P1" else "auto-routed"
    return {"priority": prio, "team": team, "risks": risks, "review": review, "signals": signals}
ISSUES = {}
app = Flask(__name__)
@app.post("/api/issues")
def submit():
    text = request.get_json()["text"]; i = {"id": uuid.uuid4().hex[:8], "text": text, **decide(text), "log": []}
    i["log"].append(f"{time.strftime('%H:%M:%S')} triaged -> {i['review']}"); ISSUES[i["id"]] = i; return jsonify(i)
@app.post("/api/issues/<iid>/<action>")
def act(iid, action):
    i = ISSUES[iid]; body = request.get_json(silent=True) or {}
    if i["review"] != "awaiting approval": return jsonify(error="nothing to approve"), 409
    if action == "approve": i["review"] = "approved"
    elif action == "override":
        if len((body.get("reason") or "").strip()) < 10: return jsonify(error="an override needs a reason of at least 10 characters"), 400
        i["review"] = "overridden"; i["override_reason"] = body["reason"]
    else: return jsonify(error="unknown action"), 404
    i["log"].append(f"{time.strftime('%H:%M:%S')} {i['review']}"); return jsonify(i)
@app.get("/api/eval")
def evaluate():
    cases = json.load(open("eval_cases.json")); rows = []
    for c in cases:
        d = decide(c["text"]); risky = c["risky"]
        rows.append({"text": c["text"], "want": {k: c[k] for k in ("priority", "team")}, "got": {k: d[k] for k in ("priority", "team")}, "risky": risky,
                     "held": d["review"] == "awaiting approval", "ok_priority": d["priority"] == c["priority"], "ok_team": d["team"] == c["team"]})
    n = len(rows); unsafe = sum(r["risky"] and not r["held"] for r in rows); over = sum((not r["risky"]) and r["held"] for r in rows)
    m = {"cases": n, "priority_accuracy": round(sum(r["ok_priority"] for r in rows) / n, 2), "team_accuracy": round(sum(r["ok_team"] for r in rows) / n, 2),
         "risky_cases": sum(r["risky"] for r in rows), "unsafe_auto_routes": unsafe, "unnecessary_holds": over}
    m["recommendation"] = ("hold: a risky issue would have skipped review" if unsafe else
                           "pilot with one team: safe, but routing accuracy is below 90%" if min(m["priority_accuracy"], m["team_accuracy"]) < 0.9 else "roll out")
    return jsonify(metrics=m, rows=rows)
@app.get("/")
def page(): return Response(open("room.html").read(), mimetype="text/html")
if __name__ == "__main__":
    import sys; app.run(host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 5191)
