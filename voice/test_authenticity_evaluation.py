import unittest
from voice.evaluate_authenticity import score_partitions


class AuthenticityEvaluationTests(unittest.TestCase):
    def test_test_scores_do_not_choose_threshold(self):
        rows=[]
        for i,(split,genuine,score) in enumerate([('development',True,0.9),('development',False,0.1),
                                                 ('test',True,0.2),('test',False,0.8)]):
            rows.append({'id':str(i),'source':'human','speaker_id':str(i),'split':split,'genuine':genuine,'score':score})
        report=score_partitions(rows)['human']
        self.assertEqual(report['development']['threshold'],0.5)
        self.assertEqual(report['held_out_recording_test']['far'],1)
        self.assertEqual(report['held_out_recording_test']['frr'],1)

    def test_missing_groups_are_unavailable(self):
        rows=[{'source':'human','split':'development','genuine':True,'score':0.9,'speaker_id':'a'}]
        self.assertIsNone(score_partitions(rows)['human']['test_far'])

    def test_sources_do_not_share_calibration(self):
        rows=[{'source':'human','split':'development','genuine':True,'score':0.9,'speaker_id':'a'},
              {'source':'synthetic_fixture','split':'development','genuine':False,'score':0.1,'speaker_id':'b'}]
        reports=score_partitions(rows)
        self.assertEqual(reports['human']['status'],'insufficient_development_trials')
        self.assertEqual(reports['synthetic_fixture']['status'],'insufficient_development_trials')


if __name__=='__main__':unittest.main()
