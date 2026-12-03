# Skill Registry Slackbot

`/skills search <words>` finds skills in the catalog. `/skills submit` opens a form in Slack. Its answers become the same GitHub issue the web form creates, so the intake workflow, automated checks and reviewer approval apply unchanged. Approval still happens on the pull request in GitHub.

## Set-up

1. Create the Slack app: api.slack.com/apps, Create New App, From a manifest, paste `slack-app-manifest.yml`. Install it to the workspace (your Slack admin may need to approve it).
2. Collect two Slack tokens: the **Bot token** (`xoxb-...`, OAuth & Permissions) and an **App-level token** (`xapp-...`, Basic Information, with the `connections:write` scope).
3. Create a GitHub token that can only create issues on this repo (a fine-grained token with Issues: read and write on `skill-registry`). Use a dedicated account if you can.
4. Run it somewhere that stays on, from a checkout of this repo:

   ```bash
   pip install -r slackbot/requirements.txt
   export SLACK_BOT_TOKEN=...   SLACK_APP_TOKEN=...   GITHUB_TOKEN=...
   python slackbot/app.py
   ```

   Socket Mode means no public URL is needed. Keep the tokens in a secret store, never in the repo.

Optional environment variables: `REGISTRY_REPO` (default `nidhijain-sf/skill-registry`), `REGISTRY_PAGE` (catalog page link), `SUBMIT_ALLOWED_USERS` (comma-separated Slack user IDs allowed to submit; empty means everyone in the workspace).

## Who can submit

The web form only runs for people with access to the repo. Issues created by the bot come from the token's account, so the Slack form is open to anyone who can use the bot unless you set `SUBMIT_ALLOWED_USERS`. Every submission still needs a human reviewer's approval before it is listed.

## Review notifications (optional)

`.github/workflows/notify-slack.yml` posts to a channel when a skill pull request opens, merges or closes. Create a Slack incoming webhook for the channel and save it as the repository secret `SLACK_WEBHOOK_URL`. Without the secret the workflow does nothing.

## Tests

```bash
python slackbot/test_logic.py
```
