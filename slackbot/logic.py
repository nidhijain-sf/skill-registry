"""Slackbot logic with no Slack imports, so it can be tested on its own.

Search reads the published catalog. Submit builds the same issue the web form creates, so the
intake workflow, checks and review apply unchanged.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import intake  # noqa: E402  (reuses the exact validation the intake workflow runs)

PLATFORM_LABELS = {"claude": "Claude Code", "gemini": "Gemini", "slack": "Slackbot"}
SCRIPTS_NONE = "None, this skill is instructions only"
SCRIPTS_YES = "It needs scripts, hooks or MCP servers"
CONFIRM_TEXT = "This submission contains no secrets, customer data or real personal data."

# Modal block id -> issue form label
FIELDS = {
    "platform": "Platform",
    "id": "Skill id",
    "name": "Name",
    "category": "Category",
    "description": "Description",
    "tags": "Tags (comma separated)",
    "owner": "Owner team",
    "contact": "Owner contact",
    "tools": "Tools or file access",
    "scopes": "Slack scopes (Slackbot only)",
    "scripts": "Scripts, hooks or MCP servers",
    "instructions": "Instructions",
}
BLOCK_BY_LABEL = {v: k for k, v in FIELDS.items()}
BLOCK_BY_LABEL["Confirmation"] = "confirm"

_cache = {"at": 0.0, "data": []}


def load_catalog(repo, ttl=300):
    """Fetch catalog.json from the repo's main branch, cached for ttl seconds."""
    if time.time() - _cache["at"] > ttl:
        url = f"https://raw.githubusercontent.com/{repo}/main/catalog/catalog.json"
        with urllib.request.urlopen(url, timeout=10) as resp:
            _cache["data"] = json.loads(resp.read().decode("utf-8"))
        _cache["at"] = time.time()
    return _cache["data"]


def search(catalog, query, limit=5):
    """Rank skills by how many query words appear in id, name, tags, category and description."""
    words = [w for w in query.lower().split() if w]
    scored = []
    for s in catalog:
        if s.get("status") == "revoked":
            continue
        hay = " ".join([s["id"], s["name"], s["category"], " ".join(s.get("tags", [])), s["description"]]).lower()
        hits = sum(w in hay for w in words)
        if words and hits == 0:
            continue
        # approved first, then more hits, then name
        scored.append((s.get("status") != "approved", -hits, s["name"].lower(), s))
    scored.sort(key=lambda t: t[:3])
    return [t[3] for t in scored[:limit]]


def install_hint(skill, marketplace="team-skills"):
    if skill["platform"] == "claude":
        return f"/plugin install {skill['id']}@{marketplace}"
    return "Open the catalog page for the install steps"


def sections_from_form(values):
    """values: {block_id: str}. Returns the {label: text} mapping intake.py expects."""
    sections = {label: (values.get(block) or "").strip() for block, label in FIELDS.items()}
    sections["Confirmation"] = f"- [{'x' if values.get('confirm') else ' '}] {CONFIRM_TEXT}"
    return sections


def check(sections):
    """Run the intake checks. Returns {block_id: message} for problems, empty when valid."""
    _, errors = intake.collect(sections)
    problems = {}
    for err in errors:
        block = "instructions"
        for label, b in BLOCK_BY_LABEL.items():
            if err.startswith(f"**{label}**"):
                block = b
                break
        else:
            if "confirmation" in err.lower() or "tick" in err.lower():
                block = "confirm"
            elif "Skills that need scripts" in err:
                block = "scripts"
        problems[block] = (problems[block] + " " if block in problems else "") + err.replace("**", "")
    return problems


def issue_for(sections, submitter):
    """Title and body for the GitHub issue, in the format scripts/intake.py parses."""
    parts = [f"Submitted from Slack by {submitter}.\n"]
    for label in list(FIELDS.values()) + ["Confirmation"]:
        text = sections.get(label, "")
        parts.append(f"### {label}\n\n{text or '_No response_'}\n")
    return f"[Skill] {sections['Skill id']}", "\n".join(parts)


def create_issue(repo, token, title, body):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=json.dumps({"title": title, "body": body}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "skill-registry-slackbot",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))["html_url"]
