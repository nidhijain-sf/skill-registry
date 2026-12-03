import json
import unittest
from unittest import mock

import logic

CATALOG = [
    {"id": "release-notes-writer", "name": "Release Notes Writer", "platform": "claude", "category": "Docs",
     "tier": "community", "status": "approved", "owner": "Example Team", "tags": ["release", "writing"],
     "description": "Drafts release notes from merged pull requests."},
    {"id": "old-thing", "name": "Old Thing", "platform": "claude", "category": "Docs", "tier": "community",
     "status": "deprecated", "owner": "X", "tags": ["release"], "description": "Release helper, replaced."},
    {"id": "gone", "name": "Gone", "platform": "gemini", "category": "Docs", "tier": "community",
     "status": "revoked", "owner": "X", "tags": ["release"], "description": "Revoked release thing."},
]

VALID = {
    "platform": "Claude Code", "id": "meeting-notes", "name": "Meeting Notes", "category": "Productivity",
    "description": "Summarises meeting notes into decisions and action items.", "tags": "meetings, notes",
    "owner": "Example Team", "contact": "#example-team", "tools": "Read", "scopes": "",
    "scripts": logic.SCRIPTS_NONE, "confirm": True,
    "instructions": "Read the pasted meeting notes. List decisions, action items with owners, and open questions.",
}


class SearchTests(unittest.TestCase):
    def test_approved_first_and_revoked_hidden(self):
        ids = [s["id"] for s in logic.search(CATALOG, "release")]
        self.assertEqual(ids, ["release-notes-writer", "old-thing"])

    def test_no_match(self):
        self.assertEqual(logic.search(CATALOG, "zzz"), [])


class SubmitTests(unittest.TestCase):
    def test_valid_form_passes(self):
        self.assertEqual(logic.check(logic.sections_from_form(VALID)), {})

    def test_errors_map_to_blocks(self):
        bad = dict(VALID, description="short", instructions="short", confirm=False, scripts=logic.SCRIPTS_YES)
        problems = logic.check(logic.sections_from_form(bad))
        self.assertIn("description", problems)
        self.assertIn("instructions", problems)
        self.assertIn("confirm", problems)
        self.assertIn("scripts", problems)

    def test_issue_round_trips_through_intake(self):
        sections = logic.sections_from_form(VALID)
        title, body = logic.issue_for(sections, "someone (Slack)")
        self.assertEqual(title, "[Skill] meeting-notes")
        parsed = logic.intake.parse_sections(body)
        fields, errors = logic.intake.collect(parsed)
        self.assertEqual(errors, [])
        self.assertEqual(fields["id"], "meeting-notes")

    def test_create_issue_posts_json(self):
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = json.dumps({"html_url": "https://github.com/o/r/issues/9"}).encode()
        with mock.patch("urllib.request.urlopen", return_value=resp) as op:
            url = logic.create_issue("o/r", "tok", "t", "b")
        self.assertEqual(url, "https://github.com/o/r/issues/9")
        req = op.call_args[0][0]
        self.assertEqual(req.get_header("Authorization"), "Bearer tok")


if __name__ == "__main__":
    unittest.main()
