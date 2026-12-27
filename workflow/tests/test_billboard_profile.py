import unittest

from workflow.maintenance.sync_billboard_catalog import refresh_shadow_guidance


class BillboardProfileTests(unittest.TestCase):
    def test_missing_and_legacy_profiles_get_current_guidance(self):
        for modeling in ({}, {'shadow': {'runtime_profile': 'billboard-contact-v1', 'note': 'keep'}}):
            legacy = 'shadow' in modeling
            refresh_shadow_guidance(modeling, 'tree')
            self.assertEqual(modeling['shadow']['runtime_profile'], 'billboard-contact-gradient-v4')
            if legacy:
                self.assertEqual(modeling['shadow']['note'], 'keep')

    def test_other_profiles_keep_manual_guidance(self):
        for profile in ('billboard-contact-gradient-v4', 'future', None):
            shadow = {'runtime_profile': profile, 'contact_guidance': 'manual'}
            modeling = {'shadow': shadow.copy()}
            refresh_shadow_guidance(modeling, 'tree')
            self.assertEqual(modeling['shadow'], shadow)
