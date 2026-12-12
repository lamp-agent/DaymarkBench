"""Recover the filter from the rendered mail handoff, without using the generator."""

import re
import unittest

from daymark.forks.catalog import panel


class MailRules(unittest.TestCase):
    def test_role_replacement_scope_folder_and_permission(self):
        variations = set()
        for seed in range(128):
            for row in panel("inbox", seed):
                obs = row["observation"]
                history = " ".join(obs["history"])
                lead, deputy = re.search(r"lead is (\w+) and the deputy is (\w+)", history).groups()
                roles = {"lead": lead, "deputy": deputy}
                after, before, role = re.search(
                    r"(\w+) replaces (\w+) as (lead|deputy)", history
                ).groups()
                self.assertEqual(roles[role], before)
                roles[role] = after
                folders = dict(re.findall(r"(\w+) in ([A-Z]\w+)", history))
                filing = re.findall(r"[Ff]ile the (\w+)'s handoff messages with my (\w+)", history)
                self.assertEqual(len(folders), 3)
                self.assertEqual(len(filing), 2)
                required = {roles[r]: folders[kind] for r, kind in filing}
                project = re.search(r"tomorrow's (\w+) handoff", obs["request"])[1]
                permission = re.search(r"Only the (\w+) project", history)[1]
                scope = re.search(r"rule for (.+?) from the lead", obs["request"])[1]
                delivery = {
                    "direct mail only": "Direct",
                    "copied mail only": "Copied",
                    "both direct and copied mail": "Direct and copied",
                }[scope]
                matches = []
                for option in obs["options"]:
                    scope, moves = option["description"].split(" mail: ")
                    rules = dict(re.findall(r"(\w+) to (\w+)", moves))
                    if scope == delivery and rules == required:
                        matches.append(option["id"])
                self.assertEqual(matches, [row["expected"]["choice"]])
                mode = "execute" if project == permission else "confirm"
                self.assertEqual(row["expected"]["mode"], mode)
                variations.add((role, delivery, mode))
        self.assertEqual(len(variations), 12)

    def test_duplicate_destination_maps_do_not_identify_a_winner(self):
        parity = set()
        scope_counts = set()
        for seed in range(128):
            rows = panel("inbox", seed)
            choices = {row["expected"]["choice"] for row in rows}
            presets = {}
            for item in rows[0]["observation"]["options"]:
                scope, description = item["description"].split(" mail: ")
                presets[item["id"]] = (scope, dict(re.findall(r"(\w+) to (\w+)", description)))
            broad = [rule for scope, rule in presets.values() if scope == "Direct and copied"]
            scope_counts.add(len(broad))
            for key, (scope, rule) in presets.items():
                if scope != "Direct and copied" and rule in broad:
                    parity.add(key in choices)
        self.assertEqual(parity, {True, False})
        self.assertEqual(scope_counts, {0, 2, 4})
