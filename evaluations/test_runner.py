"""Checks that the evaluator rejects plausible but incorrect results."""
import copy
import unittest
from unittest.mock import patch
import pandas as pd
from evaluations.run import check_turn, execute_case, load_cases, oracle_rows, summary


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = load_cases()[0]
        self.data = pd.DataFrame([
            dict(site_id='A', latitude=0., longitude=180., tio2=8., omat=.2, cluster=0),
            dict(site_id='B', latitude=0., longitude=0., tio2=8., omat=.2, cluster=1),
            dict(site_id='C', latitude=0., longitude=180., tio2=1., omat=.01, cluster=0),
            dict(site_id='D', latitude=0., longitude=180., tio2=8., omat=0., cluster=0),
        ])
        self.expected = self.case['turns'][0]
        self.observed = dict(action='search', plan=self.case['initial_plan'], response='Evidence',
                             rows=oracle_rows(self.data, self.case['initial_plan']))

    def test_independent_physical_reference_and_exclusions(self):
        self.assertEqual([r['site_id'] for r in self.observed['rows']], ['A', 'B'])
        self.assertEqual(self.observed['rows'][0]['prospectivity_index'], 40.)
        self.assertAlmostEqual(self.observed['rows'][1]['prospectivity_index'], 11.7157287525381)

    def test_wrong_action_plan_order_value_and_evidence_fail(self):
        self.assertTrue(all(check_turn(self.observed, self.expected, self.data).values()))
        for field, value, criterion in [('action', 'unsupported', 'action'),
                ('plan', dict(self.observed['plan'], top_n=5), 'plan'),
                ('rows', list(reversed(self.observed['rows'])), 'shortlist_ids'),
                ('response', '', 'response')]:
            with self.subTest(field=field):
                bad = dict(self.observed, **{field: value})
                self.assertFalse(check_turn(bad, self.expected, self.data)[criterion])
        bad = copy.deepcopy(self.observed)
        bad['rows'][0]['prospectivity_index'] += .01
        self.assertFalse(check_turn(bad, self.expected, self.data, ui=True)['shortlist_values'])
        self.assertFalse(check_turn(self.observed, dict(self.expected, required_text=['missing']),
                                    self.data)['required_evidence'])

    def test_display_rounding_allowed_but_not_wrong_site(self):
        rounded = copy.deepcopy(self.observed)
        for r in rounded['rows']:
            for k in r:
                if k != 'site_id': r[k] = round(r[k], 3)
        self.assertTrue(all(check_turn(rounded, self.expected, self.data, ui=True).values()))
        rounded['rows'][0]['site_id'] = 'invented'
        self.assertFalse(check_turn(rounded, self.expected, self.data, ui=True)['shortlist_ids'])

    def test_provider_failure_never_passes_or_becomes_model_failure(self):
        rows = pd.DataFrame(self.observed['rows'])
        with patch('core.rank_sites', return_value=rows), patch('core.plan_chat', side_effect=ValueError('Gemini request failed')):
            result = execute_case(self.case, self.data, 'live', 'test', 'test-secret')
        self.assertEqual(result['status'], 'unscored')
        counts = summary([result])['overall']
        self.assertEqual(counts['passed'], 0)
        self.assertIsNone(counts['accuracy'])


if __name__ == '__main__': unittest.main()
