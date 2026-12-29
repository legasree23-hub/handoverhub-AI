import tempfile
import unittest
from pathlib import Path
from ai import predict_priority, rank_replacements
from security import valid_password, valid_username, load_secret, blocked_password


class Helpers(unittest.TestCase):
    def test_priority_training_examples(self):
        self.assertEqual(predict_priority('production server down urgent fix'), 'High')
        self.assertEqual(predict_priority('complete module testing'), 'Medium')
        self.assertEqual(predict_priority('update documentation'), 'Low')

    def test_unknown_text(self):
        self.assertEqual(predict_priority('zzzxxyy'), 'Medium')

    def test_matching(self):
        people = [{'name': 'A', 'skills': 'java networking'}, {'name': 'B', 'skills': 'python flask sql'}]
        result = rank_replacements('python flask sql', people)
        self.assertEqual(result[0][0]['name'], 'B')
        self.assertEqual(result[0][1], 100)
        self.assertEqual(rank_replacements('python', []), [])
        self.assertEqual(rank_replacements('', [{'skills': ''}])[0][1], 0)

    def test_password_policy(self):
        for password in ('demo123', 'DEMO123', 'password1234', ' '*12, 'x'*129):
            self.assertFalse(valid_password(password))
        self.assertTrue(blocked_password('demo123'))
        self.assertTrue(valid_password('fictional test phrase 42!'))

    def test_username(self):
        self.assertTrue(valid_username('person.name-1'))
        self.assertFalse(valid_username('bad user'))
        self.assertFalse(valid_username('x'))

    def test_secret_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'secret'
            first = load_secret(path)
            self.assertEqual(len(first),64)
            self.assertEqual(first,load_secret(path))
            path.write_text('invalid')
            with self.assertRaises(RuntimeError): load_secret(path)

if __name__ == '__main__': unittest.main()
