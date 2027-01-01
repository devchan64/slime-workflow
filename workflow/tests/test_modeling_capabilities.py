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
