"""Render the actual Jinja templates with representative fictional data."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape


class Templates(unittest.TestCase):
    def test_render_all_pages(self):
        env=Environment(loader=FileSystemLoader(str(Path(__file__).resolve().parents[1]/'templates')),undefined=StrictUndefined,autoescape=select_autoescape())
        env.globals.update(url_for=lambda endpoint,**kw:'/'+endpoint, get_flashed_messages=lambda **kw:[])
        user=dict(name='Sample User',username='sample',role='manager',id=1,skills='Python',approved=0)
        record=dict(id=1,employee_id=2,replacement_id=3,status='Approved',reason='Leave',employee_name='Sample Employee',last_day='2027-01-01',replacement_name='Sample Colleague',comment='')
        for name in env.list_templates():
            if name=='base.html': continue
            for role in ('manager','employee') if name not in ('login.html','register.html') else ('public',):
                with self.subTest(page=name,role=role):
                    user['role']=role
                    g=SimpleNamespace(user=None if role=='public' else user)
                    html=env.get_template(name).render(g=g,request=SimpleNamespace(endpoint=name.split('.')[0]),csrf='test',handovers=[record],by_status={'Approved':1},task_counts={'Pending':2,'In Progress':0,'Done':1},today='2027-01-01',people=[user],h=record,tasks=[dict(id=1,title='Test',details='Notes',priority='High',status='Done')],docs=[dict(id=1,filename='note.txt')],suggestions=[(user,50)],task_status=['Pending','In Progress','Done'],code=403,message='Not allowed')
                    self.assertIn('HandoverHub',html)
                    self.assertNotIn('demo123',html)

if __name__=='__main__':unittest.main()
