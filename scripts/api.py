"""Configuration et recette du laboratoire Zabbix 7.0. Bibliothèque standard uniquement."""
import json
import ssl
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.state'
URL = 'https://127.0.0.1:8443/api_jsonrpc.php'
secrets = json.loads((STATE/'secrets.json').read_text())
machines = json.loads((ROOT/'machines.json').read_text())
http = urllib.request.build_opener(urllib.request.ProxyHandler({}),
    urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(STATE/'lab.crt'))))
token = None


def api(method, **params):
    data = dict(jsonrpc='2.0', method=method, params=params, id=1)
    if token:
        data['auth'] = token
    req = urllib.request.Request(URL, json.dumps(data).encode(), {'Content-Type':'application/json'})
    with http.open(req, timeout=180) as response:
        result = json.load(response)
    if 'error' in result:
        raise RuntimeError(method + ': ' + str(result['error']['data']))
    return result['result']


def login():
    global token
    for _ in range(15):
        try:
            version = api('apiinfo.version')
            break
        except OSError:
            time.sleep(2)
    else:
        raise SystemExit("API inaccessible. Vérifiez le portail HTTPS.")
    print('API Zabbix', version)
    if not version.startswith('7.0.'):
        raise SystemExit('Version 7.0 requise')
    try:
        token = api('user.login', username='Admin', password=secrets['admin'])
    except RuntimeError:
        if (STATE/'initialized').exists() or sys.argv[1] != 'setup':
            raise
        token = api('user.login', username='Admin', password='zabbix')
        api('user.update', userid='1', current_passwd='zabbix', passwd=secrets['admin'])
        token = None
        token = api('user.login', username='Admin', password=secrets['admin'])
    (STATE/'initialized').touch()


def ensure(kind, key, value, **fields):
    ident = {'hostgroup':'groupid', 'mediatype':'mediatypeid'}.get(kind, kind+'id')
    rows = api(kind+'.get', output=[ident], filter={key:value})
    if rows:
        return rows[0][ident]
    print('+', kind, value)
    return api(kind+'.create', **{key:value}, **fields)[ident+'s'][0]


def template(name):
    return api('template.get', filter={'host':name}, output=['templateid'])[0]['templateid']


def item(hostid, iface, key, name, simple=False):
    args = dict(hostids=[hostid], filter={'key_':key}, output=['itemid'])
    rows = api('item.get', **args)
    if rows:
        return rows[0]['itemid']
    return api('item.create', hostid=hostid, interfaceid=iface, key_=key, name=name,
               type=3 if simple else 0, value_type=3, delay='5s', history='7d', trends='30d')['itemids'][0]


def trigger(description, expression, priority=4, **opts):
    return ensure('trigger','description',description,expression=expression,priority=priority,**opts)


def setup():
    group = ensure('hostgroup','name','CloudOps')
    proxy = ensure('proxy','name','relay',operating_mode=0,tls_accept=2,
                   tls_psk_identity='cloudops-relay',tls_psk=secrets['relaykey'])
    for host in api('host.get',filter={'host':'Zabbix server'},output=['hostid','status']):
        if host['status']=='0':
            api('host.update',hostid=host['hostid'],status=1)
    active = template('Linux by Zabbix agent active')
    passive = template('Linux by Zabbix agent')
    api('autoregistration.update',tls_accept=2,tls_psk_identity='cloudops-enroll',tls_psk=secrets['enroll'])
    ensure('action','name','CloudOps - Enregistrement',eventsource=2,status=0,
           filter={'evaltype':0,'conditions':[dict(conditiontype=24,operator=2,value='cloudops-enroll')]},
           operations=[dict(operationtype=2),dict(operationtype=4,opgroup=[dict(groupid=group)]),
                       dict(operationtype=6,optemplate=[dict(templateid=active)])])
    for host in ('web','mysql1','remote'):
        addr = machines[host]['ips'][0]
        extra = {'monitored_by':1,'proxyid':proxy} if host=='remote' else {}
        hid = ensure('host','host',host,groups=[dict(groupid=group)],templates=[dict(templateid=passive)],
            interfaces=[dict(type=1,main=1,useip=1,ip=addr,dns='',port='10050')],
            tls_connect=2,tls_accept=2,tls_psk_identity='cloudops-linux',tls_psk=secrets['psk'],
            tags=[dict(tag='site',value='B' if host=='remote' else 'A')],**extra)
        iface = api('hostinterface.get',hostids=[hid],output=['interfaceid'])[0]['interfaceid']
        item(hid,iface,'lab.clock','CloudOps - Horodatage agent')
        down = trigger('CloudOps - '+host+' sans données',f'nodata(/{host}/lab.clock,45s)=1')
        if host == 'mysql1':
            item(hid,iface,'lab.mysql','CloudOps - MySQL répond')
            trigger('CloudOps - MySQL indisponible','max(/mysql1/lab.mysql,#2)=0',
                    dependencies=[dict(triggerid=down)])
        else:
            key = 'net.tcp.service[http,,80]'
            item(hid,iface,key,'CloudOps - Disponibilité HTTP',True)
            tid = trigger('CloudOps - HTTP '+host+' indisponible',f'max(/{host}/{key},#2)=0',
                    tags=[dict(tag='endpoint',value=host)],dependencies=[dict(triggerid=down)])
            if host=='web':
                webtrigger=tid
                webid=hid
                item(hid,iface,'lab.cpu','CloudOps - CPU occupé (%)')
                trigger('CloudOps - CPU supérieur à 80 %','min(/web/lab.cpu,15s)>80',3)
    sid = ensure('script','name','CloudOps - Relancer Nginx',type=0,scope=1,execute_on=0,
                 command='/usr/bin/sudo -n /usr/local/sbin/heal-nginx')
    ensure('action','name','CloudOps - Réparation HTTP',eventsource=0,status=0,
           filter={'evaltype':0,'conditions':[dict(conditiontype=2,operator=0,value=webtrigger)]},
           operations=[dict(operationtype=1,opcommand=dict(scriptid=sid),
                       opcommand_hst=[dict(hostid=webid)],esc_step_from=1,esc_step_to=1)])
    ensure('service','name','CloudOps Web',algorithm=2,sortorder=1,
           problem_tags=[dict(tag='endpoint',operator=0,value='web')],
           tags=[dict(tag='service',value='cloudops')])
    ensure('sla','name','CloudOps 99.9',period=2,slo='99.9',effective_date=int(time.time())//86400*86400,
           timezone='Africa/Tunis',service_tags=[dict(tag='service',operator=0,value='cloudops')])
    widgets = []
    media = ensure('mediatype','name','CloudOps journal',type=1,exec_path='cloudops-notify',
                   parameters=[dict(sortorder=0,value='{ALERT.MESSAGE}')])
    admin = api('user.get',userids=['1'],output=['userid'],selectMedias='extend')[0]
    if not any(m['mediatypeid']==media for m in admin['medias']):
        keep=[{k:m[k] for k in ('mediatypeid','sendto','active','severity','period')} for m in admin['medias']]
        api('user.update',userid='1',medias=keep+[dict(mediatypeid=media,sendto=['journal'],active=0,
                                                severity=63,period='1-7,00:00-24:00')])
    def notify(state):
        return dict(operationtype=0,opmessage_usr=[dict(userid='1')],
                    opmessage=dict(default_msg=0,mediatypeid=media,subject=state,
                                   message=state+' {HOST.HOST} : {EVENT.NAME} / {EVENT.ID}'))
    ensure('action','name','CloudOps - Notifications locales',eventsource=0,status=0,
           filter={'evaltype':0,'conditions':[dict(conditiontype=0,operator=0,value=group)]},
           operations=[notify('PROBLEM')],recovery_operations=[notify('OK')])
    for kind,label,x,y,w,h in [('hostavail','Disponibilité des agents',0,0,36,4),
                                  ('problemsbysv','Incidents par gravité',36,0,36,4),
                                  ('problems','Incidents CloudOps',0,4,72,6),
                                  ('actionlog','Actions et notifications',0,10,72,5)]:
        widgets.append(dict(type=kind,name=label,x=x,y=y,width=w,height=h))
    ensure('dashboard','name','CloudOps NOC',pages=[dict(name='Supervision',widgets=widgets)])


def verify(extra):
    required = {'extra':['agent.ping']} if extra else {
        'web':['lab.clock','lab.cpu','net.tcp.service[http,,80]'],
        'mysql1':['lab.clock','lab.mysql'], 'remote':['lab.clock','net.tcp.service[http,,80]']}
    for attempt in range(48):
        missing = []
        nodes = api('hanode.get', output=['name','status','lastaccess'])
        roles = {r['name']:int(r['status']) for r in nodes
                 if r['name'] in ('zbx1','zbx2') and int(r['lastaccess']) > time.time()-60}
        if sorted(roles.values()) != [0,3]:
            missing.append('HA (0=secours, 3=actif) '+str(roles))
        for name,keys in required.items():
            values=api('item.get',host=name,filter={'key_':keys},output=['key_','lastclock','lastvalue','error'])
            got={r['key_']:r for r in values}
            for key in keys:
                row=got.get(key,{})
                if (int(row.get('lastclock',0)) < time.time()-120 or row.get('error') or
                    (key not in ('lab.clock','lab.cpu') and row.get('lastvalue')!='1')):
                    missing.append(name+'/'+key+' '+row.get('error',''))
        if not missing:
            print('HA :', roles, '(0=secours, 3=actif)')
            print('Mesures récentes reçues et contrôles disponibles :', ', '.join(required))
            return
        if attempt%6==0:
            print('En attente :',', '.join(missing),flush=True)
        time.sleep(5)
    raise SystemExit('Recette incomplète : '+str(missing))


if __name__=='__main__':
    login()
    try:
        if sys.argv[1]=='setup':
            setup()
        else:
            verify(sys.argv[-1]=='extra')
    finally:
        api('user.logout')
