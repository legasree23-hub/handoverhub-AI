"""Catch incomplete or flattened uploads before running the app."""
from pathlib import Path
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


class ProjectLayout(unittest.TestCase):
    def test_assets_and_templates(self):
        required = ('static/style.css', 'static/mark.svg', 'templates/base.html',
                    'templates/login.html', 'templates/register.html',
                    'templates/dashboard.html', 'templates/employees.html',
                    'templates/new.html', 'templates/detail.html',
                    'templates/profile.html', 'templates/error.html')
        for relative in required:
            with self.subTest(relative=relative):
                self.assertTrue((ROOT / relative).is_file(), relative)
                self.assertGreater((ROOT / relative).stat().st_size, 0)
        self.assertIn('url_for(\'static\', filename=\'style.css\')',
                      (ROOT / 'templates/base.html').read_text(encoding='utf-8'))
        self.assertEqual(ElementTree.parse(ROOT / 'static/mark.svg').getroot().tag,
                         '{http://www.w3.org/2000/svg}svg')


if __name__ == '__main__':
    unittest.main()
