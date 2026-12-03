"""Skill Registry Slackbot: /skills search and /skills submit.

Run from a checkout of the repo (it reuses scripts/intake.py for validation):
  pip install -r slackbot/requirements.txt
  python slackbot/app.py
See slackbot/README.md for the environment variables and Slack app setup.
"""
import os

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

import logic

REPO = os.environ.get("REGISTRY_REPO", "nidhijain-sf/skill-registry")
PAGE = os.environ.get("REGISTRY_PAGE", f"https://{REPO.split('/')[0]}.github.io/{REPO.split('/')[1]}/")
ALLOWED = {u.strip() for u in os.environ.get("SUBMIT_ALLOWED_USERS", "").split(",") if u.strip()}

# Socket Mode: Slack connects over a websocket, so there are no HTTP requests to
# sign and no signing secret is needed.
app = App(token=os.environ["SLACK_BOT_TOKEN"], request_verification_enabled=False)

HELP = (
    "*Skill Registry*\n"
    "`/skills search <words>`  find a skill\n"
    "`/skills submit`  submit a new skill for review\n"
    f"Browse everything: <{PAGE}|catalog page>"
)


def text_input(block, label, optional=False, multiline=False, placeholder=None):
    el = {"type": "plain_text_input", "action_id": "v", "multiline": multiline}
    if placeholder:
        el["placeholder"] = {"type": "plain_text", "text": placeholder}
    return {"type": "input", "block_id": block, "optional": optional,
            "label": {"type": "plain_text", "text": label}, "element": el}


def select(block, label, options):
    opts = [{"text": {"type": "plain_text", "text": o}, "value": o} for o in options]
    return {"type": "input", "block_id": block, "label": {"type": "plain_text", "text": label},
            "element": {"type": "static_select", "action_id": "v", "options": opts}}


def submit_view():
    return {
        "type": "modal", "callback_id": "submit_skill",
        "title": {"type": "plain_text", "text": "Submit a skill"},
        "submit": {"type": "plain_text", "text": "Submit"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {"type": "section", "text": {"type": "mrkdwn", "text": "Your answers become a pull request that a reviewer approves before the skill is listed."}},
            select("platform", "Platform", list(logic.PLATFORM_LABELS.values())),
            text_input("id", "Skill id", placeholder="release-notes-writer"),
            text_input("name", "Name"),
            text_input("category", "Category"),
            text_input("description", "Description (20 to 300 characters)", multiline=True),
            text_input("tags", "Tags, comma separated"),
            text_input("owner", "Owner team"),
            text_input("contact", "Owner contact", placeholder="#team-channel"),
            text_input("tools", "Tools or file access", optional=True),
            text_input("scopes", "Slack scopes (Slackbot skills only)", optional=True, placeholder="chat:write, commands"),
            select("scripts", "Scripts, hooks or MCP servers", [logic.SCRIPTS_NONE, logic.SCRIPTS_YES]),
            text_input("instructions", "Instructions", multiline=True),
            {"type": "input", "block_id": "confirm", "optional": True,
             "label": {"type": "plain_text", "text": "Confirmation"},
             "element": {"type": "checkboxes", "action_id": "v", "options": [
                 {"text": {"type": "plain_text", "text": logic.CONFIRM_TEXT}, "value": "yes"}]}},
        ],
    }


def read_values(view):
    out = {}
    for block, actions in view["state"]["values"].items():
        v = actions["v"]
        if v["type"] == "static_select":
            out[block] = (v.get("selected_option") or {}).get("value", "")
        elif v["type"] == "checkboxes":
            out[block] = bool(v.get("selected_options"))
        else:
            out[block] = v.get("value") or ""
    return out


def result_blocks(skills, query):
    if not skills:
        return [{"type": "section", "text": {"type": "mrkdwn", "text": f"No skills match *{query}*. Try other words, or browse the <{PAGE}|catalog page>."}}]
    blocks = []
    for s in skills:
        badge = "" if s["status"] == "approved" else f"  _({s['status']})_"
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": (
            f"*{s['name']}*{badge}\n{logic.PLATFORM_LABELS[s['platform']]} · {s['tier']} · owner {s['owner']}\n"
            f"{s['description']}\n`{logic.install_hint(s)}`")}})
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"More on the <{PAGE}|catalog page>"}]})
    return blocks


@app.command("/skills")
def skills_command(ack, command, client, respond):
    ack()
    text = (command.get("text") or "").strip()
    verb, _, rest = text.partition(" ")
    verb = verb.lower()
    if verb == "search" and rest.strip():
        try:
            found = logic.search(logic.load_catalog(REPO), rest.strip())
        except Exception:
            respond(f"I couldn't read the catalog right now. Try the <{PAGE}|catalog page>.")
            return
        respond(blocks=result_blocks(found, rest.strip()), text="Skill search results")
    elif verb == "submit":
        if ALLOWED and command["user_id"] not in ALLOWED:
            respond("Submitting from Slack is limited to approved people. Use the Submit button on the catalog page instead.")
            return
        client.views_open(trigger_id=command["trigger_id"], view=submit_view())
    else:
        respond(HELP)


@app.view("submit_skill")
def handle_submit(ack, body, view, client):
    user_id = body["user"]["id"]
    if ALLOWED and user_id not in ALLOWED:
        ack(response_action="errors", errors={"platform": "You are not allowed to submit from Slack."})
        return
    sections = logic.sections_from_form(read_values(view))
    problems = logic.check(sections)
    if problems:
        ack(response_action="errors", errors=problems)
        return
    ack()
    title, issue_body = logic.issue_for(sections, f"{body['user'].get('name', 'a teammate')} (Slack)")
    try:
        url = logic.create_issue(REPO, os.environ["GITHUB_TOKEN"], title, issue_body)
        msg = f"Thanks. Your skill was submitted: {url}\nA pull request opens within a minute. A reviewer approves it before it is listed."
    except Exception:
        msg = "I couldn't create the submission on GitHub. Nothing was sent. Try again, or use the Submit button on the catalog page."
    client.chat_postMessage(channel=user_id, text=msg)


if __name__ == "__main__":
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
