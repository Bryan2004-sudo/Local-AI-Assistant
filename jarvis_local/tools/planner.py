"""Transactional planning records, recurring check-ins and a local daily briefing."""

import json
from datetime import date, timedelta


def encode(obj):
    return json.dumps(obj, ensure_ascii=False)


def info(body):
    try:
        value = json.loads(body)
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {"done": body == "✓"}


def add_plan(v, title, due, milestones):
    def commit(db):
        goal = db.execute(
            "insert into records(kind,title,body) values('Goal',?,?)",
            (title, encode({"due": due, "done": False})),
        ).lastrowid
        for step in milestones:
            db.execute(
                "insert into records(kind,title,body) values('Task',?,?)",
                (
                    step["title"],
                    encode({"parent": goal, "due": step["due"], "done": False}),
                ),
            )
        return goal

    return v.change(commit, "Goal and milestones saved")


def complete(v, kind, ident):
    def commit(db):
        result = db.execute(
            "select body from records where id=? and kind=?", (ident, kind)
        ).fetchone()
        if not result:
            raise ValueError("This entry changed.")
        data = info(result[0])
        if kind == "Goal":
            pending = [
                info(b)
                for _, _, b in v.rows("Task")
                if info(b).get("parent") == ident and not info(b).get("done")
            ]
            if pending:
                raise ValueError("Complete the remaining milestones first.")
        data.update(done=True, completed=date.today().isoformat())
        db.execute("update records set body=? where id=?", (encode(data), ident))

    v.change(commit, "Planner entry completed")


def briefing(v):
    today = date.today().isoformat()
    tasks = v.rows("Task")
    goals = v.rows("Goal")
    lines = [f"Daily briefing · {today}"]
    due = [
        (t, info(b).get("due", ""))
        for _, t, b in tasks
        if not info(b).get("done") and info(b).get("due", "9999") <= today
    ]
    lines += (
        ["\nToday and overdue", *(f"• {t} ({d})" for t, d in due[:30])]
        if due
        else ["No tasks due today."]
    )
    for ident, title, body in goals[:15]:
        children = [info(b) for _, _, b in tasks if info(b).get("parent") == ident]
        progress = (
            f"{sum(bool(c.get('done')) for c in children)}/{len(children)} milestones"
            if children
            else ("complete" if info(body).get("done") else "in progress")
        )
        lines.append(f"• {title} — {progress}")
    days = {title for _, title, _ in v.rows("Check-in")}
    day = date.today()
    if day.isoformat() not in days:
        day -= timedelta(days=1)
    streak = 0
    while day.isoformat() in days:
        streak += 1
        day -= timedelta(days=1)
    lines.append(f"Check-in streak: {streak} day(s).")
    return "\n".join(lines)
