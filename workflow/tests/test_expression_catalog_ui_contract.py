"""표정 목록의 페이지 이동과 검색 결과를 확인한다."""
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.expression_observer import read_hermes_expression_catalog


class ExpressionCatalogUiContractTests(unittest.TestCase):
    def test_observed_first_last_and_empty_pages(self):
        records=[{'id':f'expression_{index}','label_ko':f'표정 {index}'} for index in range(21)]
        with patch('workflow.domains.image.expression_generation.load_expression_configuration',return_value={'expressions':records}):
            first=read_hermes_expression_catalog({'query':'','limit':20})
            cursor={'offset':20,'snapshot':first['snapshot']}
            last=read_hermes_expression_catalog({'query':'','limit':20,**cursor})
            empty=read_hermes_expression_catalog({'query':'없는 표정','limit':20})
        self.assertEqual(first['next_offset'], 20)
        self.assertEqual([r['id'] for r in first['records'] + last['records']], [r['id'] for r in records])
        self.assertIsNone(last['next_offset'])
        self.assertEqual(empty['records'], [])
