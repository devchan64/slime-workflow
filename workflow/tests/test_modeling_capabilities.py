import unittest

from workflow.domains.modeling_studio import contract, replay_review, service


class StudioCapabilitiesTests(unittest.TestCase):
    def test_command_registry_stays_compatible(self):
        result = service.execute_studio_command("studio-list", {"commandsOnly": True})
        self.assertEqual(result, {"commands": contract.STUDIO_COMMAND_NAMES})

    def test_explicit_capabilities_are_tied_to_running_registry(self):
        result = service.execute_studio_command(
            "studio-list", {"commandsOnly": True, "includeCapabilities": True}
        )
        self.assertNotIn("projects", result)
        stages = {row["stage"]: row for row in result["replayStages"]}
        self.assertEqual(set(stages), set(replay_review.RECIPES))
        self.assertTrue(stages["rearEar"]["requiresReview"])
        self.assertFalse(stages["freshFinished"]["requiresReview"])
        self.assertEqual(result["faceInspection"]["maxWorkers"], 4)
        self.assertEqual(
            result["faceInspection"]["parallelSegments"], ["all", "studioCycle", "gazeBlink"]
        )

    def test_production_stages_match_revision_writes(self):
        result = service.execute_studio_command(
            "studio-list", {"commandsOnly": True, "includeCapabilities": True}
        )
        stages = result["productionStages"]
        self.assertEqual(
            [row["stage"] for row in stages],
            ["registration", "draft", "silhouette", "volume", "landmarks",
             "detail", "rig", "equipment", "motion"],
        )
        self.assertTrue(stages[0]["requiresExternalInput"])
        self.assertEqual(stages[0]["write"], [])
        self.assertTrue(stages[1]["requiresExternalInput"])
        self.assertEqual(stages[1]["write"], ["studio-create"])
        for row in stages:
            with self.subTest(stage=row["stage"]):
                self.assertTrue(row["evidence"])
                commands = set(row["inspect"] + row["write"])
                self.assertLessEqual(commands, set(result["commands"]))
                self.assertEqual(commands.intersection(service.STUDIO_INPUT_FIELDS), set(row["write"]))
                self.assertFalse(set(row["inspect"]).intersection(row["write"]))
                self.assertNotIn("studio-replay-head", commands)
