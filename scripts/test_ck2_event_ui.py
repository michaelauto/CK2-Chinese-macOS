import unittest
from ck2_event_ui import encode_template, TEMPLATE, SLOTS, EVENT, DECISION, DECISION_TEXT


class NativeEvent(unittest.TestCase):
    def test_native_directives(self):
        raw = encode_template(TEMPLATE,SLOTS)
        self.assertIn(b'\xa7G[Root.GetFirstName]\xa7!',raw)
        self.assertIn(b'\xa7Y[Root.GetTitledFirstName]\xa7!',raw)
        self.assertEqual(raw.count(b'\xa4'),2)
        self.assertEqual(raw.count(b'\xa7!'),4)
        self.assertEqual(raw.count(b'\\n'),3)
        for n in range(1,6):
            self.assertIn(b'\xa3%d\xa3' % n,raw)
        self.assertIn(b'is_triggered_only = yes',EVENT)
        self.assertEqual(encode_template('[From.GetFirstName] $NAME$',SLOTS),
                         b'[From.GetFirstName] $NAME$')

    def test_manual_decision(self):
        self.assertIn(b'potential = { ai = no }',DECISION)
        self.assertIn(b'ai_will_do = { factor = 0 }',DECISION)
        self.assertIn(b'character_event = { id = ck2zhprobe.1 }',DECISION)
        self.assertIn(b'id = ck2zhprobe.1',EVENT)
        self.assertIn(b'ck2zh_text_test;CK2 Text Test;',DECISION_TEXT)
        self.assertEqual(DECISION.count(b'{'),DECISION.count(b'}'))

    def test_reject_invalid(self):
        for item in ('§','£0£','£1','£6£','§?','[Root.Missing]','\n',';','未'):
            with self.subTest(item=item),self.assertRaises(ValueError):
                encode_template(item,SLOTS)


if __name__ == '__main__':
    unittest.main()
