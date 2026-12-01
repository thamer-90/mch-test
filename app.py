import sqlite3, secrets, html, json, os, hashlib, hmac, time
from http.cookies import SimpleCookie
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
from pathlib import Path
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from email.parser import BytesParser
from email.policy import default
import csv
import io
import re
import unicodedata
os.chdir(Path(__file__).resolve().parent)
os.umask(0o077)
from urllib.parse import urlsplit, urlencode
PILOT_ORIGIN = os.environ.get('MCH_PILOT_ORIGIN','').rstrip('/')
origin = urlsplit(PILOT_ORIGIN)
if origin.scheme != 'https' or not origin.hostname or origin.path or origin.username or origin.query or origin.fragment:
 raise RuntimeError('Set MCH_PILOT_ORIGIN to the HTTPS portal origin.')
DB = sqlite3.connect(os.environ.get('MCH_DB', '/data/portal.sqlite'))
DB.row_factory = sqlite3.Row
DB.execute('PRAGMA journal_mode=WAL')
DB.execute('PRAGMA foreign_keys=ON')
try:
 ZONE = ZoneInfo('Asia/Riyadh')
except ZoneInfoNotFoundError:
 ZONE = timezone(timedelta(hours=3))
def stamp():
 return datetime.now(ZONE).isoformat(timespec='seconds')
DB.executescript('CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, owner TEXT, beneficiary TEXT, dept TEXT, grp INTEGER, service TEXT, ext TEXT, priority TEXT, description TEXT, status TEXT, assigned TEXT, code TEXT); CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ticket INTEGER, actor TEXT, dept TEXT, action TEXT, stamp TEXT);')
groups = ['الدعم الفني والشبكات','المعلوماتية الصحية والأنظمة']
group_labels = ['الدعم الفني والشبكات - technical support and networking','المعلوماتية الصحية والانظمة - HIS']
roles = ['موظف المستشفى','رئيس القسم',*(f'موظف {label}' for label in group_labels),
         *(f'رئيس {label}' for label in group_labels),'مسؤول النظام','مساعد مدير المستشفى للتحول الرقمي · رئيس الفريقين']
names=['أحمد محمد عبدالله','خالد فهد محمد','محمد صالح عبدالله','عبدالله خالد محمد','فهد عبدالله محمد','سعد محمد خالد','علي صالح أحمد']
deps=['العيادات الخارجية']*2+groups+groups+['إدارة النظام']
department_labels = dict(zip(groups, group_labels))
department_labels.update({'الحاسب':group_labels[0],'الدعم الفني':group_labels[0],
                          'المعلوماتية الصحية':group_labels[1],'المعلوماتية الصحية والانظمة':group_labels[1]})
legacy_job_labels = {f'{title} {old}': f'{title} {label}'
                     for title in ('موظف','رئيس') for old,label in department_labels.items()}
services=[['عطل بالكمبيوتر - Computer failure','عطل بالطابعة - Printer failure','عطل بالشبكة - Network failure','عطل بالهاتف - Phone failure','عطل بالنظام - System failure','عطل بالماسح الضوئي - Scanner failure','أخرى - Other'],['IQVIA - إنشاء يوزر - Create User','IQVIA - نقل يوزر إلى مستشفى الولادة والأطفال - Transfer User to MCH','IQVIA - تنشيط يوزر بعد عودة من إجازة - Activate User after Vacation','IQVIA - أخرى - Other','OASIS','IQVIA - نقل الموظف إلى قسم آخر - Staff Transferred To Other Dep.','IQVIA - إضافة / إزالة (قسم، عيادة، جناح) - Add - Remove (Department, Clinic, Ward)','IQVIA - إضافة / إزالة (دور) - Add - Remove (Role)']]
DB.executescript("CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY, name TEXT, dept TEXT, role INTEGER, salt TEXT, password TEXT, status TEXT, email TEXT, national TEXT, birth TEXT, phone TEXT, job TEXT); CREATE TABLE IF NOT EXISTS account_events(actor TEXT, target TEXT, action TEXT, stamp TEXT);")
new_org = not DB.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='departments'").fetchone()
DB.executescript("""
CREATE TABLE IF NOT EXISTS divisions(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS departments(name TEXT PRIMARY KEY, division INTEGER NOT NULL REFERENCES divisions(id));
CREATE TABLE IF NOT EXISTS archived_pilot_tickets(ticket INTEGER PRIMARY KEY REFERENCES tickets(id), archived_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attachments(ticket INTEGER PRIMARY KEY REFERENCES tickets(id), filename TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY, recipient TEXT NOT NULL, ticket INTEGER, message TEXT NOT NULL, stamp TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS closure_permissions(
 recipient TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
);
INSERT OR IGNORE INTO closure_permissions VALUES ('requester',1),('beneficiary',0),('technical_head',1),('informatics_head',1);
CREATE TABLE IF NOT EXISTS role_permissions(
 role INTEGER NOT NULL, permission TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
 PRIMARY KEY(role,permission)
);
CREATE TABLE IF NOT EXISTS account_permissions(
 employee TEXT NOT NULL REFERENCES accounts(id), permission TEXT NOT NULL,
 enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), PRIMARY KEY(employee,permission)
);
CREATE TABLE IF NOT EXISTS monthly_awards(
 month TEXT NOT NULL, grp INTEGER NOT NULL CHECK(grp IN (0,1)),
 employee TEXT NOT NULL REFERENCES accounts(id), PRIMARY KEY(month,grp)
);
CREATE INDEX IF NOT EXISTS events_ticket ON events(ticket,id);
CREATE INDEX IF NOT EXISTS notices_recipient ON notices(recipient,seen);
""")
if 'beneficiary_id' not in {row['name'] for row in DB.execute('PRAGMA table_info(tickets)')}:
 DB.execute('ALTER TABLE tickets ADD COLUMN beneficiary_id TEXT')
if new_org:
 with DB:
  DB.execute("INSERT INTO divisions(id,name) VALUES(1,'إدارة المستشفى'),(2,'إدارة تقنية المعلومات')")
  legacy_departments = {row[0] for row in DB.execute('SELECT dept FROM accounts UNION SELECT dept FROM tickets') if row[0]}
  for department in set(deps) | legacy_departments:
   DB.execute('INSERT INTO departments VALUES(?,?)', (department, 2 if department in groups else 1))
  DB.execute("""INSERT INTO events(ticket,actor,dept,action,stamp)
   SELECT NULL,COALESCE(accounts.name,account_events.actor),COALESCE(accounts.dept,'غير متوفر'),
   'سجل حساب سابق — ' || account_events.action || ' · ' || account_events.target,account_events.stamp
   FROM account_events LEFT JOIN accounts ON accounts.id=account_events.actor""")
sessions = {}
login_attempts = {}
ASSETS = {name: Path(name).read_bytes() for name in ('logo.png', 'ui.css', 'ui.js')}
CLOSURE_OPTIONS = {
 'requester': 'مقدم الطلب',
 'beneficiary': 'المستفيد من الطلب بالنيابة',
 'technical_head': f'{roles[4]} · طلبات فريقه',
 'informatics_head': f'{roles[5]} · طلبات فريقه',
}
STATUS_PENDING = 'بانتظار الاعتماد'
PORT = int(os.environ.get('PORT','8765'))
ALLOWED_FILES = {'.pdf': b'%PDF-', '.png': b'\x89PNG\r\n\x1a\n', '.jpg': b'\xff\xd8\xff', '.jpeg': b'\xff\xd8\xff'}

def digest(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
def add_account(id,name,dept,role,password,status,email='',national='',birth='',phone='',job=''):
 salt=secrets.token_hex(16);DB.execute('INSERT INTO accounts VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(id,name,dept,role,salt,digest(password,salt),status,email,national,birth,phone,job));
def e(value):
 return html.escape(str(value if value is not None else ''))

def department_label(name):
 return department_labels.get(name,name)

PUBLIC_DEPARTMENTS = ('المختبر','الصيدلية','العيادات الخارجية','العيادات الداخلية','الطوارئ',
                      'فني تقديم رعاية صحية','العناية المركزة لحديثي الولادة','العناية المركزة للأطفال',
                      'الأشعة','العمليات','الولادة','التنويم','التمريض')
RESTRICTED_DEPARTMENTS = set(department_labels) | {'إدارة النظام','إدارة المستشفى','مساعد مدير المستشفى','مساعدو مدير المستشفى','مساعدين مدير المستشفى'}

with DB:
 hospital_division = DB.execute("SELECT id FROM divisions WHERE name='إدارة المستشفى'").fetchone()
 if hospital_division:
  DB.executemany('INSERT OR IGNORE INTO departments VALUES(?,?)',
                 [(name,hospital_division[0]) for name in ('إدارة المستشفى','مساعد مدير المستشفى',*PUBLIC_DEPARTMENTS)])

def department_options(selected='', restricted=False):
 return ''.join(f'<option value="{e(row[0])}" {"selected" if selected == row[0] else ""}>{e(department_label(row[0]))}</option>'
                for row in DB.execute('SELECT name FROM departments ORDER BY name')
                if not restricted or row[0] not in RESTRICTED_DEPARTMENTS)

def contact_inputs(person=None):
 values = person if person is not None else {}
 national, birth, phone = (e(values[key]) if key in values.keys() else ''
                           for key in ('national','birth','phone'))
 today = datetime.now(ZONE).date().isoformat()
 return (f'<label>رقم الهوية أو الإقامة<input name="national" value="{national}" dir="ltr" '
         'inputmode="numeric" pattern="[0-9٠-٩۰-۹]{10}" maxlength="10"></label>'
         f'<label>تاريخ الميلاد (ميلادي)<input name="birth" type="date" value="{birth}" max="{today}"></label>'
         f'<label>رقم الجوال<input name="phone" type="tel" value="{phone}" dir="ltr" maxlength="24"></label>')

def contact_values(form, existing=None):
 values = []
 for key in ('national','birth','phone'):
  if key not in form:
   values.append(existing[key] if existing is not None else '')
   continue
  value = form[key]
  if key != 'birth':
   value = ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in value)
  if key == 'national' and value and not re.fullmatch('[0-9]{10}',value):
   return None
  if key == 'phone' and value:
   value = re.sub(r'[ ()-]', '',value)
   if not re.fullmatch(r'\+?[0-9]{7,15}',value):
    return None
  if key == 'birth' and value:
   try:
    birthday = date.fromisoformat(value)
    if birthday.isoformat() != value or birthday > datetime.now(ZONE).date():
     return None
   except ValueError:
    return None
  values.append(value)
 return tuple(values)

CONTACT_ERROR = 'تحقق من رقم الهوية (10 أرقام) وتاريخ الميلاد ورقم الجوال.'

def account_form(fixed_department=None, public=False):
 fields = [('id','الرقم الوظيفي','text'),('name','الاسم الرباعي','text'),
           ('email','البريد الوزاري','email'),('job','المسمى الوظيفي','text')]
 return ''.join(f'<label>{label}<input name="{key}" required type="{kind}" maxlength="150"></label>'
                for key,label,kind in fields) + (
  ('<p>القسم · ' + e(department_label(fixed_department)) + '</p>' if fixed_department else
   '<label>القسم<select name="dept" required>' + department_options(restricted=public) + '</select></label>') +
  contact_inputs() + '<label>كلمة المرور<input type="password" name="password" required minlength="8" maxlength="128" autocomplete="new-password"></label>')

PERMISSIONS = {
 'submit':'تقديم البلاغات', 'proxy':'تقديم بلاغ بالنيابة', 'approve':'اعتماد البلاغات ورفضها',
 'assign':'إسناد البلاغات', 'receive':'استلام البلاغات', 'resolve':'معالجة البلاغات وتنفيذها',
 'close':'إغلاق البلاغات', 'code':'عرض رمز الإغلاق ضمن ضوابطه',
 'identity':'عرض الهوية والميلاد ضمن نطاق المعالجة', 'download':'تنزيل مرفقات البلاغات',
 'reports':'عرض التقارير وتصديرها', 'staff':'عرض دليل الموظفين',
 'add_staff':'إضافة موظفين', 'review_staff':'اعتماد الحسابات ورفضها',
 'organization':'إدارة الإدارات والأقسام','awards':'إدارة موظف الشهر',
 'audit':'عرض سجل العمليات','closure_policy':'إدارة إعدادات رمز الإغلاق',
}
BASE_PERMISSIONS = frozenset(('submit','code','download','identity'))
STAFF_PERMISSIONS = frozenset(('staff','add_staff','review_staff','proxy','approve','reports'))
ROLE_PERMISSIONS = (
 BASE_PERMISSIONS,
 BASE_PERMISSIONS | STAFF_PERMISSIONS,
 BASE_PERMISSIONS | {'receive','resolve','close'},
 BASE_PERMISSIONS | {'receive','resolve','close'},
 BASE_PERMISSIONS | STAFF_PERMISSIONS | {'assign'},
 BASE_PERMISSIONS | STAFF_PERMISSIONS | {'assign'},
 frozenset(PERMISSIONS),
 BASE_PERMISSIONS | STAFF_PERMISSIONS | {'assign'},
)
PAGE_PERMISSIONS = {
 'report':'reports','export':'reports','staff':'staff','org':'organization',
 'audit':'audit','awards':'awards','permissions':'closure_policy',
 'new':'submit','attachment':'download',
}

def overrides(user):
 return dict(DB.execute('SELECT permission,enabled FROM account_permissions WHERE employee=?',(user['id'],)))

def role_default(role, permission):
 row = DB.execute('SELECT enabled FROM role_permissions WHERE role=? AND permission=?',(role,permission)).fetchone()
 return bool(row[0]) if row else permission in ROLE_PERMISSIONS[role]

def permitted(user, permission):
 row = DB.execute('SELECT enabled FROM account_permissions WHERE employee=? AND permission=?',
                  (user['id'],permission)).fetchone()
 return bool(row[0]) if row else role_default(user['role'],permission)

def team_scope(user):
 role = user['role']
 if role in (2,3,4,5):
  return (role-2)%2
 department = department_label(user['dept'])
 return group_labels.index(department) if department in group_labels else -1

def in_team(user, group):
 return user['role'] == 7 or team_scope(user) == group

def staff_departments(user):
 if user['role'] == 7:
  return (user['dept'], *department_labels)
 return (user['dept'],)

def visibility(user):
 live = 'id NOT IN (SELECT ticket FROM archived_pilot_tickets)'
 if user['role'] == 6:
  return live, ()
 department_access = permitted(user,'approve')
 team_access = user['role'] in (2,3,4,5) or any(
  permitted(user,key) for key in ('assign','receive','resolve','close'))
 return live + """ AND (owner=? OR beneficiary_id=?
  OR (? AND (dept=? OR (? AND status=?)))
  OR ((grp=? OR ?) AND status NOT IN ('بانتظار الاعتماد','مرفوض')))""", (
   user['id'],user['id'],department_access,user['dept'],user['role'] == 7,STATUS_PENDING,team_scope(user) if team_access else -1,user['role'] == 7)

def ticket_for(ticket_id, user):
 where, args = visibility(user)
 return DB.execute(f'SELECT * FROM tickets WHERE id=? AND {where}', (ticket_id, *args)).fetchone()

def event(actor, action, ticket=None, recipients=()):
 when = stamp()
 DB.execute('INSERT INTO events(ticket,actor,dept,action,stamp) VALUES(?,?,?,?,?)',
            (ticket,actor['name'],actor['dept'],action,when))
 DB.executemany('INSERT INTO notices(recipient,ticket,message,stamp) VALUES(?,?,?,?)',
                [(employee,ticket,action.split(' — ',1)[0],when) for employee in set(recipients)
                 if employee and employee != actor['id']])

def can_view_closure_code(ticket, user):
 if ticket['status'] != 'بانتظار الإغلاق' or not ticket['code'] or not permitted(user,'code'):
  return False
 role, employee = user['role'], user['id']
 if role == 6:
  return True
 if employee == ticket['assigned']:
  return False
 allowed = {row[0] for row in DB.execute('SELECT recipient FROM closure_permissions WHERE enabled=1')}
 return (('requester' in allowed and employee == ticket['owner'])
         or ('beneficiary' in allowed and employee == ticket['beneficiary_id'])
         or (ticket['grp'] == 0 and role in (4,7) and 'technical_head' in allowed)
         or (ticket['grp'] == 1 and role in (5,7) and 'informatics_head' in allowed))

def display_stamp(value):
 return e(value[:16].replace('T',' · ')) if value else '—'

def actions(ticket, user):
 status, group, assigned = ticket['status'], ticket['grp'], ticket['assigned']
 employee = user['id']
 admin = user['role'] == 6
 same_team = in_team(user,group)
 result = []
 if status == STATUS_PENDING and permitted(user,'approve') and (
     admin or ((user['role'] == 7 or ticket['dept'] == user['dept']) and ticket['owner'] != employee)):
  result += ['اعتماد','رفض']
 if (status in ('معتمد','تم الإسناد','تم الاستلام','قيد المعالجة')
     and permitted(user,'assign') and (admin or same_team)):
  result += ['إسناد']
 if permitted(user,'receive') and ((status == 'معتمد' and (admin or same_team))
     or (status == 'تم الإسناد' and (admin or (same_team and employee == assigned)))):
  result += ['استلام']
 if admin or (employee == assigned and same_team):
  if status == 'بانتظار الإغلاق' and permitted(user,'close'):
   result += ['إغلاق']
  if permitted(user,'resolve'):
   result += {'تم الاستلام':['بدء المعالجة'],'قيد المعالجة':['تنفيذ الخدمة']}.get(status, [])
 return result

NEXT_STEPS = {
 STATUS_PENDING: ('اعتماد','مراجعة الاعتماد'),
 'معتمد': ('إسناد','إسناد البلاغ'),
 'تم الإسناد': ('استلام','استلام البلاغ'),
 'تم الاستلام': ('بدء المعالجة','بدء المعالجة'),
 'قيد المعالجة': ('تنفيذ الخدمة','تنفيذ الخدمة'),
 'بانتظار الإغلاق': ('إغلاق','إغلاق البلاغ'),
}

def action_queue(tickets, user):
 queue = []
 for ticket in tickets:
  next_step = NEXT_STEPS.get(ticket['status'])
  if not next_step:
   continue
  operation, label = next_step
  available = actions(ticket,user)
  if operation in available:
   queue.append((ticket,label))
  elif ticket['status'] == 'معتمد' and 'استلام' in available:
   queue.append((ticket,'استلام البلاغ'))
 return sorted(queue,key=lambda item: (item[0]['priority'] != 'عاجل',item[0]['id']))

def ticket_recipients(ticket, state, assigned):
 people = [ticket['owner'], ticket['beneficiary_id'], assigned, ticket['assigned']]
 if state == STATUS_PENDING:
  candidates = DB.execute("SELECT id,dept,role FROM accounts WHERE status='نشط' AND (role IN (6,7) OR dept=?)",
                          (ticket['dept'],))
 else:
  group = ticket['grp']
  departments = [name for name,label in department_labels.items() if label == group_labels[group]]
  placeholders = ','.join('?' for _ in departments)
  candidates = DB.execute(f"SELECT id,dept,role FROM accounts WHERE status='نشط' AND "
                          f"(role IN (?,?,7) OR dept IN ({placeholders}))",(group+2,group+4,*departments))
 for user in candidates:
  if state == STATUS_PENDING:
   relevant = (user['role'] in (6,7) or user['dept'] == ticket['dept']) and permitted(user,'approve')
  else:
   relevant = in_team(user,ticket['grp']) and (
    permitted(user,'assign') or (state == 'معتمد' and permitted(user,'receive')))
  if relevant:
   people.append(user['id'])
 return people


def csv_safe(value):
 value = str(value if value is not None else '')
 return "'" + value if value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n')) else value

class H(BaseHTTPRequestHandler):
 timeout = 10

 def token(self):
  cookie = SimpleCookie(self.headers.get('Cookie',''))
  token = cookie.get('sid')
  return token.value if token else ''

 def session(self):
  data = sessions.get(self.token())
  if not data or data[1] < time.time():
   sessions.pop(self.token(), None)
   return None
  return DB.execute("SELECT * FROM accounts WHERE id=? AND status='نشط'", (data[0],)).fetchone()

 def end_headers(self):
  self.send_header('X-Content-Type-Options','nosniff')
  self.send_header('X-Frame-Options','DENY')
  self.send_header('Referrer-Policy','same-origin')
  super().end_headers()

 def send_bytes(self, body, content_type, cache='no-store', filename=None):
  self.send_response(200)
  self.send_header('Content-Type', content_type)
  self.send_header('Cache-Control', cache)
  self.send_header('Content-Length', str(len(body)))
  if filename:
   from urllib.parse import quote
   self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(filename, safe=''))
  self.end_headers()
  self.wfile.write(body)

 def ticket_id(self, value):
  return int(value) if re.fullmatch('[0-9]{1,18}', value) else 0

 def redirect(self,path='/',cookie=None):
  self.send_response(303);self.send_header('Location',path)
  self.send_header('Cache-Control','no-store')
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers()
 def pilot_name_translations(self):
  names = json.loads(os.environ.get('MCH_PILOT_DISPLAY_NAMES','{}'))
  labels = {}
  for arabic,english in names.values():
   labels[arabic] = english
   labels[arabic.split()[0]] = english.split()[0]
  data = json.dumps(labels).replace('<',chr(92)+'u003c')
  return f'<script type="application/json" id="pilot-name-translations">{data}</script>'

 def language_links(self):
  params = [(key,value) for key,values in parse_qs(urlparse(self.path).query).items()
            if key != 'lang' for value in values]
  current = parse_qs(urlparse(self.path).query).get('lang',['ar'])[0]
  language,label = ('ar','العربية') if current == 'en' else ('en','English')
  href = '/?' + urlencode(params + [('lang',language)])
  return f'<a class="language-toggle quiet" data-language-switch lang="{language}" href="{e(href)}">{label}</a>'


 def login_page(self,register=False,msg=''):
  form=account_form(public=True) if register else '<label>الرقم الوظيفي أو اسم المستخدم<input name="id" data-login-ascii autocomplete="username" dir="ltr" lang="en" pattern="[ -~]+" autocapitalize="none" spellcheck="false" maxlength="150" required></label><label>كلمة المرور<input type="password" name="password" data-login-ascii autocomplete="current-password" dir="ltr" lang="en" pattern="[ -~]+" maxlength="128" required></label>'
  title = 'إنشاء الحساب' if register else 'تسجيل الدخول'
  status = f'<p role="status" class="auth-message">{e(msg)}</p>' if msg else ''
  out = f"""<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} | مستشفى الولادة والأطفال</title>
  <link rel="stylesheet" href="/ui.css?v=25"></head><body class="auth-screen">
  <main class="auth-shell {'auth-register' if register else ''}"><div class="auth-brand">
  <img src="/logo.png" alt="تجمع حائل الصحي"><strong>مستشفى الولادة والأطفال</strong>
  <span dir="ltr">HIS and IT Service Portal</span></div><section class="auth-card"><div class="sectionhead"><h1>{title}</h1>{self.language_links()}</div>{status}
  <form method="post"><input type="hidden" name="op" value="{'register' if register else 'login'}">
  <div class="{'form-grid' if register else 'auth-fields'}">{form}</div><button>{title}</button></form>
  
  </section></main><script src="/ui.js?v=25"></script></body></html>"""
  self.send_bytes(out.encode(),'text/html; charset=utf-8')

 def do_GET(self):
  path = urlparse(self.path)
  q = parse_qs(path.query)
  page = q.get('p',['home'])[0]
  asset = path.path.lstrip('/')
  if asset in ASSETS and path.path == '/' + asset:
   return self.send_bytes(ASSETS[asset], {'logo.png':'image/png','ui.css':'text/css; charset=utf-8',
                          'ui.js':'application/javascript; charset=utf-8'}[asset], 'public, max-age=300')
  if path.path == '/health':
   return self.send_bytes(b'ok','text/plain')
  if path.path != '/':
   return self.send_error(404)
  u = self.session()
  if not u:
   if page in ('report','export','attachment','employee_access','profile','roles','queue'):
    return self.send_error(403)
   msg = 'تم إرسال التسجيل لاعتماد الحساب' if q.get('registered') == ['1'] else ''
   return self.login_page(False, msg)
  r = u['role']
  if ((page in PAGE_PERMISSIONS and not permitted(u,PAGE_PERMISSIONS[page]))
      or (page in ('employee','employee_access','roles') and r != 6)):
   return self.send_error(403)
  if page not in ('home','list','new','detail','report','export','staff','org','audit','notices','attachment','permissions','employee','awards','employee_access','profile','roles','queue'):
   return self.send_error(404)
  if page == 'attachment':
   t = ticket_for(self.ticket_id(q.get('id',[''])[0]), u)
   if not t:
    return self.send_error(404)
   row = DB.execute('SELECT * FROM attachments WHERE ticket=?',(t['id'],)).fetchone()
   if not row:
    return self.send_error(404)
   with DB:
    event(u,'تنزيل المرفق',t['id'])
   return self.send_bytes(row['data'],'application/octet-stream',filename=row['filename'])
  ts = []
  if page in ('home','list','report','export','queue'):
   where, args = visibility(u)
   ts = DB.execute(f'SELECT * FROM tickets WHERE {where} ORDER BY id DESC',args).fetchall()
  if page == 'export':
   stream = io.StringIO()
   writer = csv.writer(stream)
   writer.writerow(['رقم الطلب','الخدمة','القسم','الأولوية','الحالة','رقم مقدم الطلب','المكلف'])
   for t in ts:
    writer.writerow([csv_safe(department_label(t[k]) if k == 'dept' else t[k]) for k in ('id','service','dept','priority','status','owner','assigned')])
   with DB:
    event(u,f'تصدير الطلبات · {len(ts)} سجل')
   return self.send_bytes(stream.getvalue().encode('utf-8-sig'),'text/csv; charset=utf-8',filename='mch-tickets.csv')
  unread = DB.execute('SELECT count(*) FROM notices WHERE recipient=? AND seen=0 AND '
                      '(ticket IS NULL OR ticket NOT IN (SELECT ticket FROM archived_pilot_tickets))',(u['id'],)).fetchone()[0]
  queue = action_queue(ts,u) if page in ('home','queue') else []
  links = [('home','الرئيسية'),('queue','بانتظار إجرائي'),('list','الطلبات'),('new','طلب جديد'),('report','التقارير'),
           ('notices',f'الإشعارات ({unread})' if unread else 'الإشعارات'),
           ('staff','الموظفون والاعتمادات'),('org','الإدارات والأقسام'),('permissions','صلاحيات الإغلاق'),
           ('awards','موظف الشهر'),('audit','سجل العمليات')]
  links = [(key,label) for key,label in links if key not in PAGE_PERMISSIONS or permitted(u,PAGE_PERMISSIONS[key])]
  if r == 6:
   links.insert(next((i+1 for i,(key,_) in enumerate(links) if key == 'org'),len(links)),('roles','الأدوار'))
  management = {'staff','org','permissions','awards','audit','roles'}
  nav = ''
  for heading, admin_group in (('مساحة العمل',False),('الإدارة',True)):
   items = ''.join(
    f'<a href="/?p={key}" {"aria-current=page" if page == key or (page in ("employee","employee_access") and key == "staff") or (page == "detail" and key == "list") else ""}>{label}</a>'
    for key,label in links if (key in management) == admin_group)
   if items:
    nav += f'<nav class="nav-group" aria-label="{heading}"><div class="navlabel">{heading}</div>{items}</nav>'
  c = ''
  if page == 'queue':
   c = self.queue_page(queue)
   if q.get('action_saved') == ['1']:
    c = '<p role="status" class="success">تم حفظ إجراء البلاغ</p>' + c
  elif page == 'roles':
   c = self.roles_page(q.get('role',['0'])[0],q.get('saved') == ['1'])
  elif page == 'profile':
   c = self.profile_page(u,q.get('password',[''])[0])
  elif page == 'audit':
   batch = max(1, min(1000000, self.ticket_id(q.get('batch',['1'])[0])))
   entries = DB.execute('SELECT * FROM events ORDER BY id DESC LIMIT 101 OFFSET ?',((batch-1)*100,)).fetchall()
   previous = f'<a href="/?p=audit&batch={batch-1}">الأحدث</a>' if batch > 1 else ''
   following = f'<a href="/?p=audit&batch={batch+1}">الأقدم</a>' if len(entries) > 100 else ''
   c = ('<section><h2>سجل العمليات</h2><p>توقيت الرياض للعمليات الجديدة</p>'
        + self.audit_table(entries[:100]) + f'<p>{previous} {following}</p></section>')
  elif page == 'staff':
   c = self.staff_page(u, q.get('saved') == ['1'])
  elif page in ('employee','employee_access'):
   row = DB.execute('SELECT * FROM accounts WHERE id=?',(q.get('id',[''])[0],)).fetchone()
   if not row or row['id'] == u['id']:
    return self.send_error(404)
   c = (self.employee_page(row,q.get('error',[''])[0]) if page == 'employee'
        else self.employee_access_page(row,q.get('saved') == ['1']))
  elif page == 'awards':
   c = self.awards_page(q.get('saved') == ['1'])
  elif page == 'permissions':
   c = self.permissions_page(q.get('saved') == ['1'])
  elif page == 'org':
   c = self.org_page()
  elif page == 'notices':
   rows = DB.execute('SELECT * FROM notices WHERE recipient=? ORDER BY id DESC LIMIT 100',(u['id'],))
   c = '<div class="page-title"><h1>الإشعارات</h1></div><section class="inbox">'
   if unread:
    c += '<form class="inbox-tools" method="post"><button class="quiet" name="op" value="seen">تحديد الكل كمقروء</button></form>'
   for row in rows:
    ticket = ticket_for(row['ticket'],u) if row['ticket'] else None
    if row['ticket'] and not ticket:
     continue
    tail = ''
    if ticket:
     tail = (f'<p>{e(ticket["service"])} · {e(department_label(ticket["dept"]))}</p>'
             f'<span class="pill">{e(ticket["status"])}</span> '
             f'<a href="/?p=detail&id={ticket["id"]}">فتح الطلب #{ticket["id"]} ←</a>')
    c += (f'<article class="notice {"unread" if not row["seen"] else ""}"><div class="sectionhead">'
          f'<h3>{e(row["message"])}</h3><small>{display_stamp(row["stamp"])}</small></div>{tail}</article>')
   if not c.endswith('</article>'):
    c += '<div class="empty">لا توجد إشعارات</div>'
   c += '</section>'
  elif page == 'new':
   choices = ''
   if permitted(u,'proxy'):
    employees = DB.execute("SELECT id,name FROM accounts WHERE status='نشط' AND id<>? AND (?=6 OR dept=?) ORDER BY name",
                           (u['id'],r,u['dept']))
    choices = '<label>الموظف المستفيد<select name="beneficiary"><option value="">طلب شخصي</option>' + ''.join(
     f'<option value="{e(x["id"])}">{e(x["name"])}</option>' for x in employees) + '</select></label>'
   c = f"""<div class="page-title"><h1>تقديم طلب خدمة</h1></div><section class="form-card"><form method="post" enctype="multipart/form-data">
   <input type="hidden" name="op" value="new"><div class="requester"><span class="avatar">{e(u['name'][:1])}</span><div><small>مقدم الطلب</small><b>{e(u['name'])}</b><span>{e(department_label(u['dept']))}</span></div></div>
   <fieldset><legend>بيانات الخدمة</legend><div class="form-grid">{choices}
   <label>القسم المختص<select name="grp" id="g"><option value="0">{group_labels[0]}</option><option value="1">{group_labels[1]}</option></select></label>
   <label>نوع الخدمة<select name="service" id="s" required></select></label>
   <label>التحويلة<input name="ext" required pattern="[0-9]+" maxlength="8" inputmode="numeric"></label>
   <label>الأولوية<select name="priority"><option>عادي</option><option>عاجل</option></select></label>
   </div></fieldset><fieldset><legend>تفاصيل البلاغ</legend><label>الوصف<textarea placeholder="اذكر موقع المشكلة والجهاز أو النظام المتأثر وما ظهر لك." name="description" required maxlength="4000"></textarea></label>
   <label>مرفق اختياري · PDF أو PNG أو JPEG حتى 5 ميغابايت<input type="file" name="attachment" accept=".pdf,.png,.jpg,.jpeg"></label>
   </fieldset><div class="form-footer"><a href="/?p=list">إلغاء</a><button>إرسال الطلب</button></div></form></section>
   <script type="application/json" id="service-data">{json.dumps(services,ensure_ascii=False)}</script>"""
  elif page == 'detail':
   t = ticket_for(self.ticket_id(q.get('id',[''])[0]),u)
   if not t:
    return self.fail(404,'البلاغ غير متاح لهذا الحساب. ارجع إلى قائمة الطلبات.')
   c = self.detail_page(t,u,q.get('error',[''])[0],q.get('submitted') == ['1'])
  else:
   counts=[len(ts),sum(t['status']=='بانتظار الاعتماد' for t in ts),sum(t['status'] in ('معتمد','تم الاستلام','قيد المعالجة','تم الإسناد','بانتظار الإغلاق') for t in ts),sum(t['status']=='مغلق' for t in ts)]
   labels=['إجمالي الطلبات','بانتظار الاعتماد','طلبات مفتوحة','طلبات مغلقة']; keys=['all','pending','open','closed']; icons=['▤','◷','…','✓']
   greeting='صباح الخير' if datetime.now(ZONE).hour<12 else 'مساء الخير'
   new_link = '<a class="primary" href="/?p=new">＋ طلب جديد</a>' if permitted(u,'submit') else ''
   c=f'<div class="welcome"><div><h1>{greeting}، {e(u["name"].split()[0])}</h1><p>تابع طلبات الخدمات التقنية وإدارة مهامك من مكان واحد.</p></div>{new_link}</div>' if page=='home' else f'<h1>{"التقارير" if page=="report" else "الطلبات"}</h1>'
   if page == 'home':
    c += (f'<a class="queue-card" href="/?p=queue"><span>بانتظار إجرائي</span>'
          f'<strong>{len(queue)}</strong></a>')
   c+='<div class="stats">'+''.join(f'<button class="stat" data-filter="{k}" aria-controls="tickets" aria-pressed="{str(k == "all").lower()}"><span class="symbol tone{i}">{ic}</span><small>{l}</small><strong>{n}</strong></button>' for i,(k,ic,l,n) in enumerate(zip(keys,icons,labels,counts)))+'</div>'
   if page == 'report':
    c += '<p><a class="primary" href="/?p=export">تصدير الطلبات المتاحة CSV</a></p>'
   if page in ('home','report'):
    c+='<div class="overview"><section><div class="sectionhead"><h3>توزيع الطلبات</h3><small>حسب الحالة</small></div>'+''.join(f'<div class="barrow"><span>{l}</span><b>{n}</b></div><div class="track"><i style="width:{n/max(1,counts[0])*100:.1f}%"></i></div>' for l,n in zip(labels[1:],counts[1:]))+'</section><section><div class="sectionhead"><h3>آخر المستجدات</h3><small>سجل النشاط</small></div>'
    where, args = visibility(u)
    ev = DB.execute(f'SELECT * FROM events WHERE ticket IN (SELECT id FROM tickets WHERE {where}) ORDER BY id DESC LIMIT 4',args).fetchall()
    c+=''.join(f'<a class="activity" href="/?p=detail&id={x["ticket"]}"><span class="dot"></span><div><b>{e(x["action"])}</b><small>{e(x["actor"])} · #{x["ticket"]}</small></div></a>' for x in ev) or '<div class="empty">لا توجد مستجدات حتى الآن</div>'
    c+='</section></div>'
   c+='<section id="tickets"><div class="sectionhead"><div><h3>الطلبات</h3><small id="ticket-results" role="status"></small></div><input id="search" placeholder="بحث في الطلبات…" aria-label="بحث"></div><div class="tablewrap"><table><thead><tr><th>رقم الطلب</th><th>الخدمة</th><th>القسم</th><th>الأولوية</th><th>الحالة</th><th></th></tr></thead><tbody>'
   for t in ts:
    k='pending' if t['status']=='بانتظار الاعتماد' else 'closed' if t['status']=='مغلق' else 'rejected' if t['status']=='مرفوض' else 'open'
    c+=f'<tr data-kind="{k}"><td>#{t["id"]}</td><td class="service-cell"><a href="/?p=detail&id={t["id"]}">{e(t["service"])}</a><small>{group_labels[t["grp"]]}</small></td><td>{e(department_label(t["dept"]))}</td><td><span class="pill {"urgent" if t["priority"]=="عاجل" else ""}">{e(t["priority"])}</span></td><td><span class="pill {k}">{e(t["status"])}</span></td><td><a href="/?p=detail&id={t["id"]}">عرض ←</a></td></tr>'
   c+='</tbody></table></div><div id="empty" class="empty" '+('hidden' if ts else '')+'>لا توجد طلبات مطابقة</div></section>'
  if page == 'home':
   c += self.monthly_awards()
  out=f'''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مستشفى الولادة والأطفال</title><link rel="stylesheet" href="/ui.css?v=25"><header><div class="brand"><img src="/logo.png" alt="تجمع حائل الصحي"><div><b>مستشفى الولادة والأطفال</b><small>HIS and IT Service Portal</small></div></div><div class="account">{self.language_links()}<span class="avatar">{e(u['name'][:1])}</span><div><b>{e(u['name'])}</b><small>{roles[r]}</small></div><a class="profile-link" href="/?p=profile" {'aria-current="page"' if page == 'profile' else ''}><span class="profile-icon" aria-hidden="true"></span>حسابي</a><form method="post"><input type="hidden" name="op" value="logout"><button class="quiet">خروج</button></form></div></header><div class="shell"><aside>{nav}<div class="asidefoot">بوابة الخدمات التقنية<br><small>بيئة اختبار محلية</small></div></aside><main>{c}<footer>بيئة تطوير محلية · لا تستخدم بيانات حقيقية</footer></main></div>{self.pilot_name_translations()}<script src="/ui.js?v=25"></script></html>'''
  csrf = sessions[self.token()][2]
  out = out.replace(
   '<form method="post">', f'<form method="post"><input type="hidden" name="csrf" value="{csrf}">').replace(
   'enctype="multipart/form-data">', f'enctype="multipart/form-data"><input type="hidden" name="csrf" value="{csrf}">')
  self.send_bytes(out.encode(),'text/html; charset=utf-8')
 def queue_page(self, queue):
  heading = '<div class="page-title"><h1>بانتظار إجرائي</h1></div>'
  if not queue:
   return heading + '<section><p class="empty">لا توجد بلاغات تحتاج إجراء منك الآن.</p></section>'
  rows = ''.join(
   f'<tr><td>#{ticket["id"]}</td><td class="service-cell">{e(ticket["service"])}</td>'
   f'<td>{e(group_labels[ticket["grp"]])}</td><td><span class="pill {"urgent" if ticket["priority"] == "عاجل" else ""}">'
   f'{e(ticket["priority"])}</span></td><td><b>{label}</b></td>'
   f'<td><a href="/?p=detail&amp;id={ticket["id"]}">فتح الطلب</a></td></tr>'
   for ticket,label in queue)
  return (heading + '<section><div class="tablewrap"><table><thead><tr><th>رقم الطلب</th><th>الخدمة</th>'
          '<th>الفريق المختص</th><th>الأولوية</th><th>الإجراء المطلوب</th><th></th>'
          '</tr></thead><tbody>' + rows + '</tbody></table></div></section>')

 def profile_page(self, user, state):
  fields = [
   ('الرقم الوظيفي',user['id'],'ltr'),('القسم',department_label(user['dept']),'auto'),
   ('المسمى الوظيفي',legacy_job_labels.get(user['job'],user['job']),'auto'),
   ('الدور',roles[user['role']],'auto'),('حالة الحساب',user['status'],'auto'),
   ('البريد المسجّل',user['email'],'ltr'),('رقم الجوال',user['phone'],'ltr'),
   ('رقم الهوية أو الإقامة',user['national'],'ltr'),('تاريخ الميلاد (ميلادي)',user['birth'],'ltr'),
  ]
  details = ''.join(f'<div><dt>{label}</dt><dd><bdi dir="{direction if value else "auto"}">'
                    f'{e(value) if value else "غير مسجّل"}</bdi></dd></div>'
                    for label,value,direction in fields)
  messages = {'saved':'تم تغيير كلمة المرور وإنهاء جلسات الحساب الأخرى.',
              'current':'كلمة المرور الحالية غير صحيحة.',
              'length':'استخدم كلمة مرور من 8 إلى 128 حرفاً بالأحرف الإنجليزية والأرقام والرموز.',
              'match':'كلمتا المرور الجديدتان غير متطابقتين.',
              'reuse':'اختر كلمة مرور جديدة تختلف عن الحالية وكلمات المرور التجريبية.',
              'limit':'محاولات كثيرة. حاول مرة أخرى بعد دقيقة.'}
  message = ''
  if state in messages:
   style, role = ('success','status') if state == 'saved' else ('alert','alert')
   message = f'<p class="{style}" role="{role}">{messages[state]}</p>'
  return f"""<div class="page-title"><h1>حسابي</h1></div>{message}<div class="profile-layout">
  <section class="profile-details"><div class="profile-heading"><span class="avatar">{e(user['name'][:1])}</span>
  <div><h2>{e(user['name'])}</h2><small>{e(roles[user['role']])}</small></div></div>
  <dl class="contact-fields">{details}</dl></section>
  <section class="profile-security"><h2>تغيير كلمة المرور</h2><form method="post">
  <div class="password-fields">
  <label>كلمة المرور الحالية<input name="current_password" type="password" autocomplete="current-password" dir="ltr" lang="en" maxlength="128" required></label>
  <label>كلمة المرور الجديدة<input name="new_password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>
  <label>تأكيد كلمة المرور الجديدة<input name="confirm_password" type="password" autocomplete="new-password" minlength="8" maxlength="128" required></label>
  </div><button type="button" class="quiet password-toggle" data-show-password aria-pressed="false" hidden>إظهار كلمات المرور</button>
  <div class="form-footer"><button name="op" value="change_password">حفظ كلمة المرور</button></div></form></section></div>"""

 def change_password(self, form, user):
  target = '/?p=profile&password='
  current = form.get('current_password','')
  new = form.get('new_password','')
  key = ('password',user['id'])
  now = time.time()
  recent = [attempt for attempt in login_attempts.get(key,[]) if now-attempt < 60]
  if len(recent) >= 5:
   return self.redirect(target+'limit')
  if not new.isascii() or not 8 <= len(new) <= 128:
   return self.redirect(target+'length')
  if new != form.get('confirm_password'):
   return self.redirect(target+'match')
  if len(current) > 128 or not hmac.compare_digest(digest(current,user['salt']),user['password']):
   login_attempts[key] = recent + [now]
   return self.redirect(target+'current')
  if new == current or new == 'Mch-Test-2026!':
   return self.redirect(target+'reuse')
  salt = secrets.token_hex(16)
  with DB:
   DB.execute('UPDATE accounts SET salt=?,password=? WHERE id=?',(salt,digest(new,salt),user['id']))
   event(user,'تغيير كلمة مرور الحساب')
  session = self.token()
  for sid,data in list(sessions.items()):
   if data[0] == user['id'] and sid != session:
    sessions.pop(sid,None)
  login_attempts.pop(key,None)
  return self.redirect(target+'saved')

 def audit_table(self, rows):
  body = ''.join('<tr>' + ''.join(f'<td>{e(department_label(row[k]) if k == "dept" else row[k])}</td>' for k in ('ticket','stamp','actor','dept','action')) +
                 '</tr>' for row in rows)
  return ('<div class="tablewrap"><table class="audit"><thead><tr><th>الطلب</th><th>التوقيت</th>'
          '<th>المنفذ</th><th>قسم المنفذ</th><th>العملية</th></tr></thead><tbody>' +
          body + '</tbody></table></div>')

 def ticket_contacts(self, ticket, user):
  owner, beneficiary = ticket['owner'], ticket['beneficiary_id']
  people = {row['id']:row for row in DB.execute(
   'SELECT id,name,dept,job,email,phone,national,birth FROM accounts WHERE id IN (?,?)',
   (owner,beneficiary))}
  entries = [('المستفيد',beneficiary)] if beneficiary else []
  if owner != beneficiary:
   entries.append(('مقدم الطلب',owner))
  role, group = user['role'], ticket['grp']
  handles_service = (ticket['status'] not in (STATUS_PENDING,'مرفوض')
                     and (role in (group+4,7) or (in_team(user,group) and user['id'] == ticket['assigned'])))
  cards = []
  for title, employee in entries:
   person = people.get(employee)
   if not person:
    continue
   fields = [('القسم',department_label(person['dept']),False),
             ('المسمى الوظيفي',legacy_job_labels.get(person['job'],person['job']),False),
             ('الرقم الوظيفي',person['id'],True),('البريد المسجّل',person['email'],True),
             ('رقم الجوال',person['phone'],True)]
   if permitted(user,'identity') and (user['id'] == employee or role == 6 or (handles_service and employee == (beneficiary or owner))):
    fields += [('رقم الهوية أو الإقامة',person['national'],True),
               ('تاريخ الميلاد (ميلادي)',person['birth'],True)]
   metrics = ''.join(f'<div><dt>{label}</dt><dd><bdi dir="{"ltr" if ltr and value else "auto"}">'
                     f'{e(value) if value else "غير مسجّل"}</bdi></dd></div>'
                     for label,value,ltr in fields)
   cards.append(f'<article class="contact-card"><small>{title}</small><h3>{e(person["name"])}</h3>'
                f'<dl class="contact-fields">{metrics}</dl></article>')
  if not cards:
   return ''
  return '<section class="ticket-contacts"><h2>بيانات الموظف والتواصل</h2>' + ''.join(cards) + '</section>'

 def detail_page(self, ticket, user, error, submitted=False):
  i = ticket['id']
  requested = DB.execute('SELECT stamp FROM events WHERE ticket=? ORDER BY id LIMIT 1',(i,)).fetchone()
  people = dict(DB.execute('SELECT id,name FROM accounts WHERE id IN (?,?)',(ticket['owner'],ticket['assigned'])))
  owner = people.get(ticket['owner'],ticket['owner'])
  assignee = people.get(ticket['assigned'],ticket['assigned'])
  fields = [('الحالة',ticket['status']),('الأولوية',ticket['priority']),
            ('مقدم الطلب',owner),('المستفيد',ticket['beneficiary']),
            ('قسم المستفيد',department_label(ticket['dept'])),('التحويلة',ticket['ext']),
            ('الفريق المختص',group_labels[ticket['grp']]),('المكلّف',assignee),
            ('وقت التقديم',requested[0][:16].replace('T',' · ') if requested else '—')]
  c = (f'<div class="page-title"><a href="/?p=list">الطلبات</a><h1>طلب #{i}</h1>'
       f'<p>{e(ticket["service"])}</p></div>')
  if submitted and ticket['status'] in (STATUS_PENDING,'معتمد'):
   destination = 'أُحيل إلى الفريق المختص' if ticket['status'] == 'معتمد' else 'بانتظار اعتماد رئيس القسم'
   c += f'<p role="status" class="success">تم إرسال الطلب #{i} · {destination}</p>'
  c += '<div class="detail-layout"><section><h2>بيانات الطلب</h2><dl class="details">'
  c += ''.join(f'<dt>{label}</dt><dd>{e(value) or "—"}</dd>' for label,value in fields) + '</dl>'
  c += f'<div class="description"><h3>وصف البلاغ</h3><p>{e(ticket["description"])}</p></div>'
  attachment = DB.execute('SELECT filename FROM attachments WHERE ticket=?',(i,)).fetchone()
  if attachment and permitted(user,'download'):
   c += f'<p><a href="/?p=attachment&id={i}">تنزيل المرفق · {e(attachment[0])}</a></p>'
  c += '</section><section class="ticket-actions"><h2>إجراءات الطلب</h2>'
  if can_view_closure_code(ticket,user):
   c += ('<p class="closure-code">رمز الإغلاق · <strong dir="ltr">' + e(ticket['code'])
         + '</strong> <button class="quiet" type="button" id="copy-code">نسخ</button></p>')
  messages = {'code':'رمز الإغلاق غير صحيح','assignee':'اختر موظفاً نشطاً في الفريق المختص',
              'note':'أدخل السبب أو تفاصيل الحل (حتى 4000 حرفاً)'}
  if error in messages:
   c += f'<p role="alert" class="alert">{messages[error]}</p>'
  available = actions(ticket,user)
  if not available:
   c += '<p class="muted">لا توجد إجراءات متاحة لك في هذه المرحلة.</p>'
  for action in available:
   control = ''
   if action == 'إسناد':
    people = DB.execute("SELECT id,name,dept,role FROM accounts WHERE status='نشط' ORDER BY name")
    control = '<label>الموظف المكلف<select name="assignee" required><option value="">اختر موظفاً</option>'
    control += ''.join(f'<option value="{e(x["id"])}">{e(x["name"])}</option>' for x in people
                       if team_scope(x) == ticket['grp'] and permitted(x,'receive')) + '</select></label>'
   elif action in ('رفض','تنفيذ الخدمة','إغلاق'):
    label = {'رفض':'سبب الرفض','تنفيذ الخدمة':'تفاصيل الحل','إغلاق':'أدخل رمز الإغلاق'}[action]
    control = (f'<label>{label}<input name="note" required maxlength="6" inputmode="numeric" pattern="[0-9]{{6}}" autocomplete="off"></label>'
               if action == 'إغلاق' else f'<label>{label}<textarea name="note" required maxlength="4000"></textarea></label>')
   c += (f'<form method="post"><input type="hidden" name="id" value="{i}">'
         f'<input type="hidden" name="op" value="{action}">{control}<button>{action}</button></form>')
  return c + '</section></div>' + self.ticket_contacts(ticket,user) + '<section><h2>سجل سير الطلب</h2>' + self.audit_table(
   DB.execute('SELECT * FROM events WHERE ticket=? ORDER BY id',(i,))) + '</section>'

 def staff_page(self, user, saved=False):
  admin = user['role'] == 6
  departments = staff_departments(user)
  placeholders = ','.join('?' for _ in departments)
  rows = DB.execute(f'SELECT id,name,dept,role,status,email,job FROM accounts WHERE ? OR dept IN ({placeholders}) '
                    'ORDER BY CASE WHEN status=? THEN 0 ELSE 1 END,dept,name',
                    (admin,*departments,STATUS_PENDING))
  can_add = permitted(user,'add_staff') and (admin or user['dept'] not in RESTRICTED_DEPARTMENTS)
  role_control = ('<label>الدور<select name="initial_role">' + ''.join(
   f'<option value="{index}">{label}</option>' for index,label in enumerate(roles)) + '</select></label>') if admin else ''
  add_link = '<a class="primary" href="#add-employee">إضافة موظف</a>' if can_add else ''
  c = f'<div class="page-title sectionhead"><h1>الموظفون والاعتمادات</h1>{add_link}</div>'
  if saved:
   c += '<p role="status" class="success">تم حفظ بيانات الموظف</p>'
  c += ('<section><div class="sectionhead"><h2>دليل الموظفين</h2>'
        '<input id="staff-search" type="search" aria-label="بحث في الموظفين" placeholder="الاسم أو الرقم الوظيفي"></div>'
        '<div class="tablewrap"><table><thead><tr><th>الموظف</th><th>القسم</th><th>الدور</th><th>الحالة</th><th>الإجراء</th></tr></thead><tbody>')
  for row in rows:
   target = f'<input type="hidden" name="target" value="{e(row["id"])}">'
   c += (f'<tr><td><b>{e(row["name"])}</b><small>{e(row["id"])} · <bdi>{e(row["email"])}</bdi></small></td>'
         f'<td>{e(department_label(row["dept"]))}</td><td>{e(roles[row["role"]])}</td>'
         f'<td><span class="pill {"closed" if row["status"] == "نشط" else "pending"}">{e(row["status"])}</span></td><td>')
   if admin and row['id'] != user['id']:
    c += f'<a href="/?p=employee&amp;id={e(row["id"])}">تعديل الموظف ←</a> · <a href="/?p=employee_access&amp;id={e(row["id"])}">الصلاحيات</a>'
   if row['status'] == STATUS_PENDING and permitted(user,'review_staff') and (admin or row['role'] == 0):
    c += f'<form method="post">{target}<button name="op" value="account_approve">اعتماد</button> <button name="op" value="account_reject" class="quiet">رفض</button></form>'
   c += '</td></tr>'
  c += '</tbody></table></div><p id="staff-empty" class="empty" hidden>لا يوجد موظف مطابق</p></section>'
  if not can_add:
   return c
  return (c + '<section id="add-employee" class="form-card"><h2>إضافة موظف</h2><form method="post"><div class="form-grid">'
          + account_form(None if admin else user['dept']) + role_control + '</div><button name="op" value="direct_register">إضافة الموظف</button></form></section>')

 def employee_page(self, row, error):
  role_options = ''.join(f'<option value="{j}" {"selected" if j == row["role"] else ""}>{label}</option>' for j,label in enumerate(roles))
  status_options = ''.join(f'<option {"selected" if row["status"] == status else ""}>{status}</option>'
                           for status in ('نشط',STATUS_PENDING,'مرفوض','موقوف'))
  alert = {'invalid':'راجع البيانات وأدخل بريداً وزارياً أو بريداً تجريبياً صالحاً',
           'duplicate':'البريد مستخدم مسبقاً','contact':CONTACT_ERROR}
  message = f'<p role="alert" class="alert">{alert[error]}</p>' if error in alert else ''
  return (f'<div class="page-title"><a href="/?p=staff">دليل الموظفين</a><h1>تعديل الموظف</h1>'
          f'<p>{e(row["name"])} · {e(row["id"])}</p></div>{message}<section class="form-card"><form method="post">'
          f'<input type="hidden" name="target" value="{e(row["id"])}"><input type="hidden" name="from_editor" value="1">'
          f'<fieldset><legend>البيانات الوظيفية</legend><div class="form-grid">'
          f'<label>الاسم<input name="name" value="{e(row["name"])}" maxlength="150" required></label>'
          f'<label>البريد الوزاري<input name="email" type="email" dir="ltr" value="{e(row["email"])}" maxlength="150" required></label>'
          f'<label>المسمى الوظيفي<input name="job" value="{e(legacy_job_labels.get(row["job"],row["job"]))}" maxlength="150" required></label>'
          f'<label>القسم<select name="dept">{department_options(row["dept"])}</select></label></div></fieldset>'
          f'<fieldset><legend>بيانات الهوية والتواصل</legend><div class="form-grid">{contact_inputs(row)}</div></fieldset>'
          f'<fieldset><legend>الدور وحالة الحساب</legend><div class="form-grid">'
          f'<label>الدور<select name="role">{role_options}</select></label>'
          f'<label>الحالة<select name="status">{status_options}</select></label></div></fieldset>'
          '<div class="form-footer"><a href="/?p=staff">إلغاء</a><button name="op" value="account_edit">حفظ التغييرات</button></div></form></section>')

 def roles_page(self, selected, saved):
  role = int(selected) if selected in ('0','1','2','3','4','5','7') else 0
  links = ''.join(f'<a class="quiet primary" href="/?p=roles&amp;role={index}" '
                  f'{"aria-current=page" if role == index else ""}>{e(label)}</a>'
                  for index,label in enumerate(roles) if index != 6)
  checks = ''.join(f'<label class="permission"><input type="checkbox" name="{key}" value="1" '
                   f'{"checked" if role_default(role,key) else ""}>{label}</label>'
                   for key,label in PERMISSIONS.items())
  message = '<p class="success" role="status">تم حفظ صلاحيات الدور</p>' if saved else ''
  return (f'<div class="page-title"><h1>الأدوار</h1></div>{message}<section class="form-card">'
          f'<div class="role-links">{links}</div><h2>{e(roles[role])}</h2>'
          '<p>تُطبّق إعدادات الدور على الحسابات التي تستخدم «حسب الدور». صلاحيات مسؤول النظام تُدار لكل حساب.</p>'
          f'<form method="post"><input type="hidden" name="role" value="{role}">{checks}'
          '<button name="op" value="save_role">حفظ صلاحيات الدور</button></form></section>')

 def save_role(self, form, user):
  if user['role'] != 6:
   return self.send_error(403)
  selected = form.get('role')
  if selected not in ('0','1','2','3','4','5','7'):
   return self.send_error(400)
  role = int(selected)
  with DB:
   DB.executemany('INSERT OR REPLACE INTO role_permissions VALUES(?,?,?)',
                  [(role,key,form.get(key) == '1') for key in PERMISSIONS])
   event(user,f'تعديل صلاحيات الدور — {roles[role]}')
  return self.redirect(f'/?p=roles&role={role}&saved=1')

 def employee_access_page(self, person, saved):
  options = overrides(person)
  rows = []
  for key,label in PERMISSIONS.items():
   default = 'سماح' if role_default(person['role'],key) else 'منع'
   setting = options.get(key,-1)
   choices = ((-1,f'حسب الدور · {default}'),(1,'سماح'),(0,'منع'))
   control = ''.join(f'<option value="{value}" {"selected" if setting == value else ""}>{text}</option>'
                     for value,text in choices)
   rows.append(f'<label>{label}<select name="{key}">{control}</select></label>')
  status = '<p role="status" class="success">تم حفظ الصلاحيات</p>' if saved else ''
  return (f'<div class="page-title"><a href="/?p=staff">دليل الموظفين</a><h1>صلاحيات الموظف</h1>'
          f'<p>{e(person["name"])} · {e(roles[person["role"]])}</p></div>{status}'
          '<section class="form-card"><p>تُطبّق التغييرات فوراً. يحدد الدور والقسم نطاق السجلات والإجراءات.</p>'
          f'<form method="post"><input type="hidden" name="target" value="{e(person["id"])}">'
          '<div class="form-grid">' + ''.join(rows) + '</div>'
          '<button name="op" value="save_employee_access">حفظ الصلاحيات</button></form></section>')

 def save_employee_access(self, form, user):
  if user['role'] != 6 or form.get('target') == user['id']:
   return self.send_error(403)
  person = DB.execute('SELECT id FROM accounts WHERE id=?',(form.get('target'),)).fetchone()
  if not person:
   return self.send_error(404)
  if any(form.get(key) not in ('-1','0','1') for key in PERMISSIONS):
   return self.fail(400,'اختر قيمة لكل صلاحية.')
  changes = {key:int(form[key]) for key in PERMISSIONS if form[key] != '-1'}
  previous = overrides(person)
  with DB:
   DB.execute('DELETE FROM account_permissions WHERE employee=?',(person['id'],))
   DB.executemany('INSERT INTO account_permissions VALUES(?,?,?)',
                  [(person['id'],key,value) for key,value in changes.items()])
   summary = '، '.join(f'{label} ({ {0:"منع",1:"سماح"}.get(changes.get(key),"حسب الدور")})'
                      for key,label in PERMISSIONS.items() if changes.get(key) != previous.get(key))
   if summary:
    event(user,f'تعديل صلاحيات الموظف {person["id"]} — {summary}')
  return self.redirect(f'/?p=employee_access&id={person["id"]}&saved=1')

 def monthly_awards(self):
  month = datetime.now(ZONE).strftime('%Y-%m')
  winners = dict(DB.execute("""SELECT monthly_awards.grp,accounts.name FROM monthly_awards
   JOIN accounts ON accounts.id=monthly_awards.employee WHERE month=?""",(month,)))
  cards = ''
  for group, title in enumerate(group_labels):
   name = winners.get(group)
   displayed = e(name) if name else 'لم يُحدد موظف هذا الشهر'
   cards += (f'<article class="award-card"><span class="award-icon" aria-hidden="true">★</span>'
             f'<div><h3>{title}</h3><p>{displayed}</p></div></article>')
  return (f'<section id="employee-of-month" aria-labelledby="award-title"><div class="sectionhead">'
          f'<h2 id="award-title">موظف الشهر</h2><time dir="ltr" datetime="{month}">{month}</time></div>'
          f'<div class="award-grid">{cards}</div></section>')

 def awards_page(self, saved):
  month = datetime.now(ZONE).strftime('%Y-%m')
  current = dict(DB.execute('SELECT grp,employee FROM monthly_awards WHERE month=?',(month,)))
  controls = []
  for group, title in enumerate(group_labels):
   selected = current.get(group)
   rows = DB.execute("""SELECT id,name FROM accounts WHERE (status='نشط' AND role IN (?,?)) OR id=?
                      ORDER BY name""",(group+2,group+4,selected))
   options = ''.join(f'<option value="{e(row["id"])}" {"selected" if selected == row["id"] else ""}>'
                     f'{e(row["name"])}</option>' for row in rows)
   controls.append(f'<label>{title}<select name="winner{group}"><option value="">بدون اختيار</option>'
                   f'{options}</select></label>')
  message = '<p role="status" class="success">تم حفظ اختيارات الشهر</p>' if saved else ''
  return (f'<div class="page-title"><h1>موظف الشهر</h1><p><time dir="ltr" datetime="{month}">{month}</time></p></div>{message}'
          '<section class="form-card"><p>تظهر الأسماء المختارة في الصفحة الرئيسية لجميع الحسابات.</p>'
          f'<form method="post"><input type="hidden" name="month" value="{month}"><div class="form-grid">'
          + ''.join(controls) + '</div><button name="op" value="save_awards">حفظ الاختيارات</button></form></section>')

 def save_awards(self, form, user):
  if not permitted(user,'awards'):
   return self.send_error(403)
  month = datetime.now(ZONE).strftime('%Y-%m')
  if form.get('month') != month:
   return self.fail(409,'تغيّر الشهر. افتح إعدادات موظف الشهر من جديد.')
  current = dict(DB.execute('SELECT grp,employee FROM monthly_awards WHERE month=?',(month,)))
  winners = [(group, form.get(f'winner{group}','')) for group in range(2)]
  for group, employee in winners:
   if employee and employee != current.get(group) and not DB.execute(
      "SELECT 1 FROM accounts WHERE id=? AND status='نشط' AND role IN (?,?)",(employee,group+2,group+4)).fetchone():
    return self.fail(400,'اختر موظفاً نشطاً من الفريق المحدد.')
  with DB:
   DB.execute('DELETE FROM monthly_awards WHERE month=?',(month,))
   DB.executemany('INSERT INTO monthly_awards VALUES(?,?,?)',
                  [(month,group,employee) for group,employee in winners if employee])
   event(user,f'تحديث موظف الشهر · {month}')
  return self.redirect('/?p=awards&saved=1')

 def permissions_page(self, saved):
  enabled = {row[0] for row in DB.execute('SELECT recipient FROM closure_permissions WHERE enabled=1')}
  checks = ''.join(f'<label class="permission"><input type="checkbox" name="{key}" value="1" '
                   f'{"checked" if key in enabled else ""}><span>{label}</span></label>'
                   for key,label in CLOSURE_OPTIONS.items())
  success = '<p role="status" class="success">تم حفظ صلاحيات العرض</p>' if saved else ''
  return ('<div class="page-title"><h1>صلاحيات الإغلاق</h1></div>' + success
          + '<section class="form-card"><h2>من يشوف رمز الإغلاق؟</h2>'
          '<p>يظهر الرمز بعد تنفيذ الخدمة. يظل متاحاً لمسؤول النظام، والموظف المنفّذ يدخل الرمز الذي يسلّمه له شخص مخوّل.</p>'
          '<form method="post">' + checks + '<button name="op" value="save_closure_permissions">حفظ الصلاحيات</button></form></section>')

 def org_page(self):
  divisions = DB.execute('SELECT * FROM divisions ORDER BY id').fetchall()
  def options(selected=None):
   return ''.join(f'<option value="{row["id"]}" {"selected" if selected == row["id"] else ""}>{e(row["name"])}</option>'
                  for row in divisions)
  c = ('<section><h2>الإدارات</h2><form method="post"><label>اسم الإدارة الجديدة<input name="name" required maxlength="100"></label>'
       '<button name="op" value="division_add">إضافة إدارة</button></form><div class="records">')
  for row in divisions:
   c += (f'<form method="post"><input type="hidden" name="target" value="{row["id"]}">'
         f'<label>اسم الإدارة<input name="name" value="{e(row["name"])}" required maxlength="100"></label>'
         '<button name="op" value="division_edit">حفظ الإدارة</button> <button class="quiet" name="op" value="division_delete">حذف الإدارة الفارغة</button></form>')
  c += ('</div></section><section><h2>الأقسام</h2><form method="post">'
        '<label>اسم القسم الجديد<input name="name" required maxlength="100"></label>'
        f'<label>الإدارة<select name="division">{options()}</select></label>'
        '<button name="op" value="department_add">إضافة قسم</button></form><div class="records">')
  for row in DB.execute('SELECT * FROM departments ORDER BY name'):
   c += (f'<form method="post"><input type="hidden" name="target" value="{e(row["name"])}">'
         f'<label>اسم القسم<input name="name" value="{e(department_label(row["name"]))}" required maxlength="100"></label>'
         f'<label>الإدارة<select name="division">{options(row["division"])}</select></label>'
         '<button name="op" value="department_edit">حفظ القسم</button> <button class="quiet" name="op" value="department_delete">حذف القسم غير المرتبط</button></form>')
  return c + '</div></section>'

 def form_data(self):
  size = int(self.headers.get('Content-Length','0'))
  if not 0 < size <= 5 * 1024 * 1024 + 32768:
   raise ValueError('حجم النموذج غير صالح')
  kind = self.headers.get_content_type()
  raw = self.rfile.read(size)
  if kind == 'application/x-www-form-urlencoded':
   return {k:v[0].strip() if k not in ('password','current_password','new_password','confirm_password') else v[0] for k,v in
           parse_qs(raw.decode(),keep_blank_values=True,max_num_fields=32).items()}, None
  if kind != 'multipart/form-data' or '\n' in self.headers['Content-Type']:
   raise ValueError('نوع النموذج غير صالح')
  message = BytesParser(policy=default).parsebytes(
   b'Content-Type: ' + self.headers['Content-Type'].encode('ascii') + b'\r\n\r\n' + raw)
  if not message.is_multipart() or message.defects:
   raise ValueError('المرفق غير صالح')
  fields, attachment = {}, None
  for part in message.iter_parts():
   name = part.get_param('name',header='content-disposition')
   filename = part.get_filename()
   data = part.get_payload(decode=True)
   if name == 'attachment' and filename:
    filename = Path(filename.replace('\\','/')).name
    suffix = Path(filename).suffix.lower()
    if (attachment or len(filename) > 150 or any(unicodedata.category(c).startswith('C') for c in filename)
        or len(data) > 5 * 1024 * 1024 or suffix not in ALLOWED_FILES or not data.startswith(ALLOWED_FILES[suffix])):
     raise ValueError('اختر مرفق PDF أو PNG أو JPEG حتى 5 ميغابايت')
    attachment = filename, data
   elif name != 'attachment' and name and data is not None:
    value = data.decode()
    fields[name] = value if name in ('password','current_password','new_password','confirm_password') else value.strip()
  return fields, attachment

 def fail(self, status, message):
  body = ('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" '
          'content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/ui.css">'
          f'<main><section><h2>{e(message)}</h2><a href="/">العودة للبوابة</a></section></main><script src="/ui.js?v=25"></script></html>').encode()
  self.send_response(status)
  self.send_header('Content-Type','text/html; charset=utf-8')
  self.send_header('Cache-Control','no-store')
  self.end_headers()
  self.wfile.write(body)

 def do_POST(self):
  if urlparse(self.path).path != '/':
   return self.send_error(404)
  host = self.headers.get('Host','')
  if host != origin.netloc or self.headers.get('Origin') not in (None,PILOT_ORIGIN) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
   return self.send_error(403)
  try:
   p, attachment = self.form_data()
  except (ValueError,TypeError):
   return self.fail(400,'تعذر قراءة النموذج أو المرفق')
  op = p.get('op','')
  if op == 'login':
   return self.login(p)
  u = self.session()
  if op == 'register':
   return self.send_error(403)
  if not u or not hmac.compare_digest(p.get('csrf','').encode(),sessions[self.token()][2].encode()):
   return self.send_error(403)
  if op == 'logout':
   with DB:
    event(u,'تسجيل الخروج')
   sessions.pop(self.token(),None)
   return self.redirect('/','sid=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict')
  if op == 'save_role':
   return self.save_role(p,u)
  if op == 'change_password':
   return self.change_password(p,u)
  if op == 'save_employee_access':
   return self.save_employee_access(p,u)
  if op == 'save_awards':
   return self.save_awards(p,u)
  if op == 'save_closure_permissions':
   if not permitted(u,'closure_policy'):
    return self.send_error(403)
   with DB:
    DB.executemany('UPDATE closure_permissions SET enabled=? WHERE recipient=?',
                   [(p.get(key) == '1',key) for key in CLOSURE_OPTIONS])
    selected = [label for key,label in CLOSURE_OPTIONS.items() if p.get(key) == '1']
    event(u,'تعديل صلاحيات عرض رمز الإغلاق · ' + ('، '.join(selected) or 'مسؤول النظام فقط'))
   return self.redirect('/?p=permissions&saved=1')
  if op == 'direct_register':
   if not permitted(u,'add_staff'):
    return self.send_error(403)
   return self.register(p,u)
  if op in ('account_approve','account_reject','account_edit'):
   return self.manage_account(p,u)
  if op in ('division_add','division_edit','division_delete','department_add','department_edit','department_delete'):
   return self.manage_org(p,u)
  if op == 'seen':
   with DB:
    DB.execute('UPDATE notices SET seen=1 WHERE recipient=?',(u['id'],))
   return self.redirect('/?p=notices')
  if op == 'new':
   return self.new_ticket(p,attachment,u)
  return self.change_ticket(p,u)

 def login(self,p):
  now = time.time()
  recent = [t for t in login_attempts.get(self.client_address[0],[]) if now-t < 60]
  if len(recent) >= 20:
   return self.fail(429,'محاولات دخول كثيرة. أعد المحاولة بعد دقيقة.')
  identifier, password = p.get('id','').strip(), p.get('password','')
  aliases = {'mchadmin':'pilot-admin','khalaf':'pilot-lead','hind':'pilot-his',
             'helalh':'pilot-it'}
  if identifier.isascii():
   identifier = aliases.get(identifier.lower(),identifier)
  x = DB.execute('SELECT * FROM accounts WHERE lower(id)=lower(?)',(identifier,)).fetchone()
  if not x:
   x = DB.execute("SELECT * FROM accounts WHERE email<>'' AND lower(email)=lower(?)",(identifier,)).fetchone()
  if not x and identifier:
   matches = DB.execute(
    "SELECT * FROM accounts WHERE instr(email,'@')>1 AND lower(substr(email,1,instr(email,'@')-1))=lower(?) LIMIT 2",
    (identifier,)).fetchall()
   if len(matches) == 1:
    x = matches[0]
  valid = (re.fullmatch('[ -~]+',identifier) and re.fullmatch('[ -~]{1,128}',password)) and hmac.compare_digest(
   digest(password,x['salt'] if x else '00'*16),x['password'] if x else '00'*32)
  if not valid or not x or x['status'] != 'نشط':
   login_attempts[self.client_address[0]] = recent + [now]
   return self.login_page(False,'بيانات الدخول غير صحيحة أو الحساب غير معتمد.')
  for sid,data in list(sessions.items()):
   if data[1] < now or sid == self.token():
    sessions.pop(sid,None)
  token = secrets.token_urlsafe(32)
  sessions[token] = x['id'], now+28800, secrets.token_urlsafe(32)
  with DB:
   event(x,'تسجيل الدخول')
  return self.redirect('/',f'sid={token}; Secure; HttpOnly; SameSite=Strict; Path=/')

 def employee_fields(self,p):
  name,email,job,dept = (p.get(key,'') for key in ('name','email','job','dept'))
  email = email.lower()
  # The reserved domain permits only synthetic accounts; MOH addresses are accepted locally.
  if not (0 < len(name) <= 150 and 0 < len(job) <= 150 and len(email) <= 150
          and re.fullmatch(r'[^\s@]+@(?:moh\.gov\.sa|example\.invalid)',email)
          and DB.execute('SELECT 1 FROM departments WHERE name=?',(dept,)).fetchone()):
   return None
  return name,email,job,dept

 def register(self,p,actor=None):
  if actor and actor['role'] != 6:
   p['dept'] = actor['dept']
  fields = self.employee_fields(p)
  employee,password = p.get('id',''),p.get('password','')
  if not fields or not re.fullmatch('[0-9]{1,20}',employee) or not password.isascii() or not 8 <= len(password) <= 128:
   return self.fail(400,'تحقق من الرقم الوظيفي والبريد والقسم وكلمة المرور (8 أحرف على الأقل)')
  name,email,job,dept = fields
  if (not actor or actor['role'] != 6) and dept in RESTRICTED_DEPARTMENTS:
   return self.send_error(403)
  requested_role = p.get('initial_role','0')
  if requested_role not in tuple(map(str,range(len(roles)))) or (
      requested_role != '0' and (not actor or actor['role'] != 6)):
   return self.send_error(403)
  if DB.execute('SELECT 1 FROM accounts WHERE id=? OR lower(email)=?',(employee,email)).fetchone():
   return self.fail(409,'الرقم الوظيفي أو البريد مستخدم مسبقاً')
  contacts = contact_values(p)
  if contacts is None:
   return self.fail(400,CONTACT_ERROR)
  with DB:
   add_account(employee,name,dept,int(requested_role),password,'نشط' if actor else STATUS_PENDING,email,*contacts,job=job)
   registered = DB.execute('SELECT id,name,dept FROM accounts WHERE id=?',(employee,)).fetchone()
   reviewers = DB.execute("SELECT id FROM accounts WHERE status='نشط' AND (role=6 OR (dept=? AND role IN (1,4,5)))",(dept,))
   event(actor or registered,('إضافة موظف' if actor else 'طلب اعتماد حساب') + ' — ' + employee,
         recipients=() if actor else [row[0] for row in reviewers])
  return self.redirect('/?p=staff' if actor else '/?registered=1')

 def manage_account(self,p,u):
  op = p['op']
  x = DB.execute('SELECT * FROM accounts WHERE id=?',(p.get('target'),)).fetchone()
  if not x or (u['role'] != 6 and x['dept'] not in staff_departments(u)):
   return self.send_error(403)
  if op == 'account_edit':
   if u['role'] != 6 or u['id'] == x['id']:
    return self.send_error(403)
   fields = self.employee_fields(p)
   role,status = p.get('role'),p.get('status')
   if not fields or role not in tuple(map(str,range(len(roles)))) or status not in ('نشط',STATUS_PENDING,'مرفوض','موقوف'):
    if p.get('from_editor') == '1':
     return self.redirect(f'/?p=employee&id={x["id"]}&error=invalid')
    return self.fail(400,'بيانات الموظف غير صالحة')
   name,email,job,dept = fields
   if DB.execute('SELECT 1 FROM accounts WHERE lower(email)=? AND id<>?',(email,x['id'])).fetchone():
    if p.get('from_editor') == '1':
     return self.redirect(f'/?p=employee&id={x["id"]}&error=duplicate')
    return self.fail(409,'البريد مستخدم مسبقاً')
   contacts = contact_values(p,x)
   if contacts is None:
    if p.get('from_editor') == '1':
     return self.redirect(f'/?p=employee&id={x["id"]}&error=contact')
    return self.fail(400,CONTACT_ERROR)
   with DB:
    DB.execute('UPDATE accounts SET name=?,email=?,job=?,dept=?,role=?,status=?,national=?,birth=?,phone=? WHERE id=?',
               (name,email,job,dept,int(role),status,*contacts,x['id']))
    event(u,f'تعديل الموظف {x["id"]} — {roles[x["role"]]} ← {roles[int(role)]} · {x["status"]} ← {status} · {department_label(x["dept"])} ← {department_label(dept)}',
          recipients=[x['id']])
   for sid,data in list(sessions.items()):
    if data[0] == x['id']:
     sessions.pop(sid,None)
  else:
   if not permitted(u,'review_staff'):
    return self.send_error(403)
   if x['status'] != STATUS_PENDING or (u['role'] != 6 and x['role'] != 0):
    return self.fail(409,'الحساب غير متاح للاعتماد أو الرفض')
   status = 'نشط' if op == 'account_approve' else 'مرفوض'
   with DB:
    DB.execute('UPDATE accounts SET status=? WHERE id=?',(status,x['id']))
    event(u,f'حساب {x["id"]} · {status}',recipients=[x['id']])
  return self.redirect('/?p=staff&saved=1' if op == 'account_edit' else '/?p=staff')

 def manage_org(self,p,u):
  if not permitted(u,'organization'):
   return self.send_error(403)
  entity, action = p['op'].split('_')
  name,target = p.get('name',''),p.get('target','')
  division = self.ticket_id(p.get('division',''))
  if action != 'delete' and not 0 < len(name) <= 100:
   return self.fail(400,'اسم الإدارة أو القسم غير صالح')
  is_division = entity == 'division'
  if not is_division and target in RESTRICTED_DEPARTMENTS and (action == 'delete' or name != target):
   return self.fail(409,'هذا القسم مخصص للتسجيل عن طريق مسؤول النظام.')
  if not is_division:
   if action == 'edit' and name == department_label(target):
    name = target
   elif name in group_labels:
    name = groups[group_labels.index(name)]
  if action != 'add':
   exists = (DB.execute('SELECT 1 FROM divisions WHERE id=?',(self.ticket_id(target),)).fetchone() if is_division else
             DB.execute('SELECT 1 FROM departments WHERE name=?',(target,)).fetchone())
   if not exists:
    return self.send_error(404)
  try:
   with DB:
    if is_division:
     if action == 'add':
      DB.execute('INSERT INTO divisions(name) VALUES(?)',(name,))
     elif action == 'edit':
      DB.execute('UPDATE divisions SET name=? WHERE id=?',(name,self.ticket_id(target)))
     else:
      DB.execute('DELETE FROM divisions WHERE id=?',(self.ticket_id(target),))
    elif action == 'add':
     DB.execute('INSERT INTO departments VALUES(?,?)',(name,division))
    elif action == 'edit':
     DB.execute('UPDATE departments SET name=?,division=? WHERE name=?',(name,division,target))
     if name != target:
      DB.execute('UPDATE accounts SET dept=? WHERE dept=?',(name,target))
      DB.execute('UPDATE tickets SET dept=? WHERE dept=?',(name,target))
    elif DB.execute('SELECT dept FROM accounts WHERE dept=? UNION ALL SELECT dept FROM tickets WHERE dept=? LIMIT 1',
                    (target,target)).fetchone():
     raise sqlite3.IntegrityError
    else:
     DB.execute('DELETE FROM departments WHERE name=?',(target,))
    verb = {'add':'إضافة','edit':'تعديل','delete':'حذف'}[action]
    event(u, f'{verb} {"إدارة" if is_division else "قسم"} — {target + " ← " if action == "edit" else ""}{target if action == "delete" else name}')
  except sqlite3.IntegrityError:
   return self.fail(409,'الاسم مستخدم أو توجد أقسام أو سجلات مرتبطة')
  return self.redirect('/?p=org')

 def new_ticket(self,p,attachment,u):
  if not permitted(u,'submit'):
   return self.send_error(403)
  r = u['role']
  group = p.get('grp')
  ext, description = p.get('ext',''), p.get('description','')
  if (group not in ('0','1') or p.get('service') not in services[int(group)]
      or p.get('priority') not in ('عادي','عاجل') or not re.fullmatch('[0-9]{1,8}',ext)
      or not 0 < len(description) <= 4000):
   return self.fail(400,'راجع الخدمة والتحويلة والأولوية والوصف')
  beneficiary = u
  if p.get('beneficiary'):
   if not permitted(u,'proxy'):
    return self.send_error(403)
   beneficiary = DB.execute("SELECT * FROM accounts WHERE id=? AND status='نشط' AND (?=6 OR dept=?)",
                            (p['beneficiary'],r,u['dept'])).fetchone()
   if not beneficiary:
    return self.send_error(403)
  proxy = beneficiary['id'] != u['id']
  auto_approved = (r == 6 or proxy) and permitted(u,'approve')
  state = 'معتمد' if auto_approved else STATUS_PENDING
  with DB:
   i = DB.execute('''INSERT INTO tickets(owner,beneficiary,dept,grp,service,ext,priority,description,
                   status,assigned,code,beneficiary_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                  (u['id'],beneficiary['name'],beneficiary['dept'],int(group),p['service'],ext,
                   p['priority'],description,state,'','',beneficiary['id'])).lastrowid
   if attachment:
    DB.execute('INSERT INTO attachments VALUES(?,?,?)',(i,*attachment))
   ticket = ticket_for(i,u)
   label = ('تقديم طلب بالنيابة واعتماده' if auto_approved else 'تقديم طلب بالنيابة') if proxy else 'تقديم الطلب'
   event(u,label,i,ticket_recipients(ticket,state,''))
   if auto_approved and not proxy:
    event(u,'اعتماد عند التقديم',i)
   if attachment:
    event(u,'إضافة مرفق',i)
  return self.redirect(f'/?p=detail&submitted=1&id={i}')

 def change_ticket(self,p,u):
  i = self.ticket_id(p.get('id',''))
  ticket = ticket_for(i,u)
  op,note = p.get('op',''),p.get('note','')
  if not ticket or op not in actions(ticket,u):
   return self.send_error(403)
  url = f'/?p=detail&id={i}'
  if op in ('رفض','تنفيذ الخدمة') and not 0 < len(note) <= 4000:
   return self.redirect(url+'&error=note')
  assigned = ticket['assigned']
  code = ticket['code']
  if op == 'إسناد':
   assigned = p.get('assignee','')
   assignee = DB.execute("SELECT id,name,dept,role FROM accounts WHERE id=? AND status='نشط'",(assigned,)).fetchone()
   if not assignee or team_scope(assignee) != ticket['grp'] or not permitted(assignee,'receive'):
    return self.redirect(url+'&error=assignee')
  elif op == 'استلام':
   assigned = assigned or u['id']
  elif op == 'تنفيذ الخدمة':
   code = str(secrets.randbelow(900000)+100000)
  elif op == 'إغلاق':
   recent = [t for t in login_attempts.get(('close',i),[]) if time.time()-t < 60]
   if len(recent) >= 8:
    return self.fail(429,'أعد محاولة الإغلاق بعد دقيقة')
   if not code or not secrets.compare_digest(note.encode(),code.encode()):
    login_attempts[('close',i)] = recent + [time.time()]
    return self.redirect(url+'&error=code')
   login_attempts.pop(('close',i),None)
   code = ''
  state = {'اعتماد':'معتمد','رفض':'مرفوض','إسناد':'تم الإسناد','استلام':'تم الاستلام',
           'بدء المعالجة':'قيد المعالجة','تنفيذ الخدمة':'بانتظار الإغلاق','إغلاق':'مغلق'}[op]
  detail = (' — ' + note) if op in ('رفض','تنفيذ الخدمة') else (f' — {assignee["name"]}' if op == 'إسناد'  else '')
  with DB:
   DB.execute('UPDATE tickets SET status=?,assigned=?,code=? WHERE id=?',(state,assigned,code,i))
   event(u,op+detail,i,ticket_recipients(ticket,state,assigned))
  if not ticket_for(i,u):
   return self.redirect('/?p=queue&action_saved=1')
  return self.redirect(url)

def seed_test_accounts():
 accounts = (
  ('pilot-admin','مسؤول التجربة','إدارة النظام',6,'ADMIN'),
  ('pilot-requester','مقدم البلاغ','العيادات الخارجية',0,'REQUESTER'),
  ('pilot-lead','رئيس فريق التجربة','مساعد مدير المستشفى',7,'LEAD'),
  ('pilot-it','فني الدعم التجريبي',groups[0],2,'IT'),
  ('pilot-his','فني المعلوماتية التجريبي',groups[1],3,'HIS'),
  ('Thamer','موظف المعلوماتية التجريبي',groups[1],3,'THAMER'),
  ('Turki','موظف المعلوماتية التجريبي',groups[1],3,'TURKI'),
 )
 DB.execute('CREATE TABLE IF NOT EXISTS pilot_migrations (name TEXT PRIMARY KEY)')
 if DB.execute("SELECT 1 FROM pilot_migrations WHERE name='align-login-v24'").fetchone():
  return
 passwords = [os.environ.get('MCH_PASSWORD_'+item[-1],'') for item in accounts]
 if len(set(passwords)) != len(accounts) or any(not re.fullmatch('[!-~]{16,128}',pw) for pw in passwords):
  raise RuntimeError('Set a unique password of at least 16 characters for every pilot account.')
 with DB:
  for (username,name,department,role,_), password in zip(accounts,passwords):
   row = DB.execute('SELECT id,salt,password FROM accounts WHERE lower(id)=lower(?)',(username,)).fetchone()
   if not row:
    add_account(username,name,department,role,password,'نشط',username.lower()+'@example.invalid',job=roles[role])
   elif not hmac.compare_digest(digest(password,row['salt']),row['password']):
    salt = secrets.token_hex(16)
    DB.execute('UPDATE accounts SET salt=?,password=? WHERE id=?',(salt,digest(password,salt),row['id']))
  DB.execute("INSERT INTO pilot_migrations VALUES ('align-login-v24')")
 print('Pilot account login configuration aligned',flush=True)


def restore_thamer_login():
 migration = 'restore-thamer-temporary-password-20261201'
 if DB.execute('SELECT 1 FROM pilot_migrations WHERE name=?',(migration,)).fetchone():
  return
 account = DB.execute("SELECT id,status FROM accounts WHERE lower(id)='thamer'").fetchone()
 password = os.environ.get('MCH_PASSWORD_THAMER','')
 if not account or not re.fullmatch('[!-~]{16,128}',password):
  print('Thamer pilot login recovery needs account configuration',flush=True)
  return
 salt = secrets.token_hex(16)
 with DB:
  DB.execute('UPDATE accounts SET salt=?,password=? WHERE id=?',(salt,digest(password,salt),account['id']))
  DB.execute('INSERT INTO pilot_migrations VALUES (?)',(migration,))
 print(f'Thamer pilot password restored; account active: {account["status"] == "نشط"}',flush=True)

def restore_remaining_pilot_logins():
 migration = 'restore-five-pilot-logins-20261201'
 if DB.execute('SELECT 1 FROM pilot_migrations WHERE name=?',(migration,)).fetchone():
  return
 targets = (('pilot-admin','ADMIN'),('pilot-lead','LEAD'),('pilot-his','HIS'),
            ('pilot-it','IT'),('Turki','TURKI'))
 passwords = [os.environ.get('MCH_PASSWORD_'+key,'') for _,key in targets]
 if len(set(passwords)) != len(targets) or any(not re.fullmatch('[!-~]{16,128}',pw) for pw in passwords):
  raise RuntimeError('Missing unique credentials for remaining pilot accounts.')
 with DB:
  for (username,_), password in zip(targets,passwords):
   account = DB.execute('SELECT id,status FROM accounts WHERE lower(id)=lower(?)',(username,)).fetchone()
   if not account or account['status'] != 'نشط':
    raise RuntimeError(f'Pilot account not active: {username}')
   salt = secrets.token_hex(16)
   DB.execute('UPDATE accounts SET salt=?,password=? WHERE id=?',(salt,digest(password,salt),account['id']))
   updated = DB.execute('SELECT salt,password FROM accounts WHERE id=?',(account['id'],)).fetchone()
   if not hmac.compare_digest(digest(password,updated['salt']),updated['password']):
    raise RuntimeError(f'Credential verification failed: {username}')
  DB.execute('INSERT INTO pilot_migrations VALUES (?)',(migration,))
 print('Five remaining pilot credentials verified against persistent database',flush=True)

def sync_pilot_display_names_and_queue():
 names = json.loads(os.environ.get('MCH_PILOT_DISPLAY_NAMES','{}'))
 with DB:
  for username,(arabic,_) in names.items():
   previous = DB.execute('SELECT name FROM accounts WHERE id=?',(username,)).fetchone()
   if not previous or previous['name'] == arabic:
    continue
   DB.execute('UPDATE accounts SET name=? WHERE id=?',(arabic,username))
   DB.execute('UPDATE tickets SET beneficiary=? WHERE beneficiary_id=? AND beneficiary=?',
              (arabic,username,previous['name']))
  migration = 'notify-pilot-lead-of-existing-pending-tickets'
  if DB.execute('SELECT 1 FROM pilot_migrations WHERE name=?',(migration,)).fetchone():
   return
  for ticket in DB.execute('SELECT * FROM tickets WHERE status=?',(STATUS_PENDING,)):
   recipients = ticket_recipients(ticket,STATUS_PENDING,ticket['assigned'])
   if ('pilot-lead' in recipients and ticket['owner'] != 'pilot-lead'
       and not DB.execute('SELECT 1 FROM notices WHERE recipient=? AND ticket=?',('pilot-lead',ticket['id'])).fetchone()):
    DB.execute('INSERT INTO notices(recipient,ticket,message,stamp) VALUES(?,?,?,?)',
               ('pilot-lead',ticket['id'],'تقديم الطلب',stamp()))
  DB.execute('INSERT INTO pilot_migrations VALUES (?)',(migration,))
 print('Pilot display names and existing lead queue synchronized',flush=True)

def archive_current_pilot_tickets():
 migration = 'archive-pilot-requests-before-demo-20261201'
 if DB.execute('SELECT 1 FROM pilot_migrations WHERE name=?',(migration,)).fetchone():
  return
 with DB:
  cursor = DB.execute('INSERT OR IGNORE INTO archived_pilot_tickets SELECT id,? FROM tickets',(stamp(),))
  DB.execute('INSERT INTO pilot_migrations VALUES (?)',(migration,))
 print(f'Archived {cursor.rowcount} existing pilot tickets for the demo',flush=True)

if __name__ == '__main__':
 seed_test_accounts()
 archive_current_pilot_tickets()
 sync_pilot_display_names_and_queue()
 restore_thamer_login()
 restore_remaining_pilot_logins()
 server = HTTPServer(('0.0.0.0',PORT),H)
 print(f'Listening on port {PORT}',flush=True)
 server.serve_forever()
