"""Integration suite: uses a temporary DB, never touches your real data."""
import io
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

# Configure isolated storage before importing the Flask application.
sandbox = tempfile.TemporaryDirectory()
os.environ['HANDOVER_DATA_DIR'] = sandbox.name
os.environ['COOKIE_SECURE'] = '0'
from app import app, create_manager, init_db, query
from werkzeug.security import check_password_hash

PW = 'Test-only passphrase 42!'
NEW = 'Test-only changed phrase 57!'

class Portal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        app.config.update(TESTING=True, DATABASE=str(Path(self.tmp.name)/'test.db'), UPLOAD_FOLDER=str(Path(self.tmp.name)/'uploads'))
        with app.app_context(): init_db()
        self.c = app.test_client()

    def rows(self, sql, args=()):
        with app.app_context(): return query(sql, args)

    def manager(self):
        with app.app_context(): create_manager('Team Manager', 'lead', PW)

    def post(self, path, data=None, **kw):
        # obtain CSRF via a GET page; same client retains cookie
        with self.c.session_transaction() as session: token = session.get('csrf')
        if not token:
            self.c.get('/login')
            with self.c.session_transaction() as session: token = session['csrf']
        return self.c.post(path, data={'csrf':token, **(data or {})}, **kw)

    def login(self, user, pw=PW):
        return self.post('/login', {'username':user,'password':pw},follow_redirects=True)

    def logout(self): self.post('/logout')

    def register(self, name, skills='python flask sql', password=PW):
        return self.post('/register', {'name':name.title(),'username':name,'skills':skills,'password':password,'confirm':password},follow_redirects=True)

    def uid(self, name): return self.rows('SELECT id FROM users WHERE username=?',(name,))[0]['id']

    def status(self, hid): return self.rows('SELECT status FROM handovers WHERE id=?',(hid,))[0]['status']

    def test_static_design_assets(self):
        page = self.c.get('/login')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'/static/style.css', page.data)
        self.assertIn(b'/static/mark.svg', page.data)
        for route, mime in (('/static/style.css', 'text/css'),
                            ('/static/mark.svg', 'image/svg+xml')):
            with self.c.get(route) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, mime)
                self.assertGreater(len(response.data), 50)

    def test_no_seed_and_manager_setup(self):
        self.assertEqual(self.rows('SELECT * FROM users'),[])
        self.assertIn(b'Wrong username', self.login('manager','demo123').data)
        with app.app_context():
            with self.assertRaises(ValueError): create_manager('Lead','lead','demo123')
        self.manager()
        self.assertNotEqual(self.rows('SELECT password FROM users')[0]['password'], PW)
        self.assertTrue(check_password_hash(self.rows('SELECT password FROM users')[0]['password'], PW))
        with app.app_context():
            with self.assertRaises(ValueError): create_manager('Other','other',PW)
        self.assertIn(b'Welcome, Team', self.login('lead').data)

    def test_registration_approval_role_and_password(self):
        self.manager()
        self.register('alice',password='demo123')
        self.assertEqual(self.rows("SELECT * FROM users WHERE username='alice'"),[])
        self.assertIn(b'Registration submitted', self.register('alice').data)
        self.assertIn(b'already registered', self.register('alice').data)
        self.assertIn(b'awaiting manager approval', self.login('alice').data)
        self.assertEqual(self.c.get('/employees').status_code,302)
        self.login('lead')
        self.assertIn(b'Pending approval',self.c.get('/employees').data)
        self.post(f'/employees/{self.uid("alice")}/approve')
        self.logout()
        self.assertIn(b'Welcome, Alice',self.login('alice').data)
        self.assertEqual(self.c.get('/employees').status_code,403)
        self.assertEqual(self.post(f'/employees/{self.uid("alice")}/approve').status_code,403)
        self.assertEqual(self.c.post('/profile',data={'name':'Alice'}).status_code,400)
        self.assertIn(b'correct current password',self.post('/profile',{'name':'Alice','current':'wrong','skills':'python','password':NEW,'confirm':NEW}).data)
        self.assertIn(b'Profile updated',self.post('/profile',{'name':'Alice','current':PW,'skills':'python','password':NEW,'confirm':NEW},follow_redirects=True).data)
        self.logout()
        self.assertIn(b'Wrong username',self.login('alice').data)
        self.assertIn(b'Welcome, Alice',self.login('alice',NEW).data)

    def test_login_rate_limit_and_headers(self):
        self.manager()
        for _ in range(5): self.login('lead','wrong')
        self.assertEqual(self.login('lead').status_code,429)
        r=self.c.get('/login')
        self.assertEqual(r.headers['X-Frame-Options'],'DENY')
        self.assertIn("default-src 'self'",r.headers['Content-Security-Policy'])
        self.assertEqual(r.headers['Cache-Control'],'no-store')

    def test_full_handover(self):
        self.manager()
        for user,skills in [('alice','python flask'),('bob','python flask sql'),('carol','networking'),('pending','python flask sql')]: self.register(user,skills)
        self.login('lead')
        for user in ('alice','bob','carol'): self.post(f'/employees/{self.uid(user)}/approve')
        self.logout(); self.login('alice')
        self.assertEqual(self.c.get('/handover/new').status_code,200)
        self.post('/handover/new',{'reason':'Leave','last_day':date.today().isoformat()})
        hid=self.rows('SELECT id FROM handovers')[0]['id']; base=f'/handover/{hid}'
        self.post(base+'/submit'); self.assertEqual(self.status(hid),'Draft')
        self.post(base+'/task',{'title':'production server down urgent fix','details':'python flask sql'})
        self.post(base+'/task',{'title':'update documentation','details':''})
        self.post(base+'/document',{'file':(io.BytesIO(b'unsafe extension'), 'test.exe')})
        self.assertEqual(self.rows('SELECT * FROM documents'),[])
        self.post(base+'/document',{'file':(io.BytesIO(b'handover notes'),'notes.txt')})
        doc=self.rows('SELECT id FROM documents')[0]['id']
        self.post(base+'/submit'); self.assertEqual(self.status(hid),'Pending Approval')
        self.assertEqual(self.post(base+'/review',{'decision':'approve'}).status_code,403)
        self.logout();self.login('carol')
        self.assertEqual(self.c.get(base).status_code,403)
        self.assertEqual(self.c.get(f'/document/{doc}').status_code,403)
        self.logout();self.login('lead')
        self.post(base+'/review',{'decision':'reject','comment':'Add context'});self.assertEqual(self.status(hid),'Draft')
        self.logout();self.login('alice');self.post(base+'/submit');self.logout();self.login('lead')
        self.post(base+'/review',{'decision':'approve'}); self.assertEqual(self.status(hid),'Approved')
        page=self.c.get(base).data;self.assertIn(b'Bob',page); self.assertNotIn(b'>Pending -',page)
        self.assertEqual(self.post(base+'/assign',{'replacement_id':self.uid('pending')}).status_code,403)
        self.assertEqual(self.post(base+'/assign',{'replacement_id':self.uid('alice')}).status_code,403)
        self.post(base+'/assign',{'replacement_id':self.uid('bob')});self.assertEqual(self.status(hid),'Assigned')
        self.logout();self.login('bob')
        self.assertEqual(self.c.get(f'/document/{doc}').data,b'handover notes')
        self.post(base+'/respond',{'decision':'decline'});self.assertEqual(self.status(hid),'Approved')
        self.logout();self.login('lead');self.post(base+'/assign',{'replacement_id':self.uid('bob')});self.logout();self.login('bob')
        self.post(base+'/respond',{'decision':'accept'});self.assertEqual(self.status(hid),'In Progress')
        for t in self.rows('SELECT id FROM tasks WHERE handover_id=?',(hid,)):
            self.post(f'/task/{t["id"]}/status',{'status':'Done'})
        self.assertEqual(self.status(hid),'Completed');self.assertIn(b'100%',self.c.get('/').data)
        self.logout();self.login('lead');self.assertIn(b'Completed',self.c.get('/').data)

if __name__=='__main__': unittest.main()
