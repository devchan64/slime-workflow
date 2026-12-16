"""작은 단위 테스트에서만 DB 편집 객체를 임시 문서로 대체한다."""
from pathlib import Path
import unittest
from unittest.mock import patch
from workflow.common.asset_registrations import RegistrationEdit, SERVICE_ROOT


def setUpModule():
    original = RegistrationEdit.open
    def open_fixture(root):
        root = Path(root)
        if root.resolve() == SERVICE_ROOT or (root/'ledger/manifest.yaml').exists() and not (root/'registration-fixture.yaml').exists():
            return original(root)
        return root/'registration-fixture.yaml'
    mock = patch.object(RegistrationEdit, 'open', side_effect=open_fixture)
    mock.start()
    unittest.addModuleCleanup(mock.stop)
