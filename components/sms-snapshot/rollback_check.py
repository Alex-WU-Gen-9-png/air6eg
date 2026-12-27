"""Dry exercise of the exact remote shell steps on disposable mock files only."""
import hashlib,subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
script=(here/'manage.sh').read_text().split('# Deployment body below is also exercised by rollback_check.py.',1)[1]
with tempfile.TemporaryDirectory(prefix='a6-reader-drill-') as d:
 base=Path(d)
 dest=base/'reader';api=base/'api';api.write_bytes(b'original firmware fixture')
 db=base/'mail';db.write_bytes(b'fixed database fixture')
 sqlite=base/'sqlite'
 sqlite.write_text('#!/bin/sh\necho "-readonly"\n');sqlite.chmod(0o700)
 content=b'#!/bin/sh\necho "Status: 401 Unauthorized"\n'
 new=hashlib.sha256(content).hexdigest()
 old=hashlib.sha256(api.read_bytes()).hexdigest()
 script=script.replace('/www/cgi-bin/air6-sms-snapshot',str(dest)).replace('/www/cgi-bin/air6-api',str(api)).replace('/www/cgi-bin',str(base))
 script=script.replace('/tmp/a6-sms-check.',str(base/'temp.')).replace('/usr/bin/sqlite3',str(sqlite)).replace('/etc/wind/sms.db',str(db)).replace('/var/run/air6_voice_active.flag',str(base/'active')).replace('d0908fa44db301d54d1f59288c58e20b3a39851031fed4d85d12e2d7ddbe496c',old)
 def drill(what,success=True,busy=0):
  prefix='set -eu\nfail(){ echo "$1" >&2; exit 78; }\nmode='+what+'\nexpected='+new+'\nmipc_wan_cli(){ echo "result:0 count:'+str(busy)+'"; }\nlua(){ return 0; }\n'
  x=subprocess.run(['/bin/sh','-c',prefix+script],cwd=base,input=content,capture_output=True)
  if (x.returncode==0)!=success:raise RuntimeError((what,x.returncode,x.stderr[:160]))
  assert db.read_bytes()==b'fixed database fixture'
  assert api.read_bytes()==b'original firmware fixture'
 drill('check')
 drill('install',False,1);assert not dest.exists()
 drill('install');assert dest.read_bytes()==content
 drill('install');assert dest.read_bytes()==content
 drill('check');drill('rollback',False,1);assert dest.read_bytes()==content
 drill('rollback');assert not dest.exists()
 drill('rollback');assert not dest.exists()
 dest.write_bytes(b'other build')
 drill('install',False);drill('rollback',False)
 assert dest.read_bytes()==b'other build'
 print('Offline shell drill OK: no overwrite, busy guards, idempotent install and rollback, firmware API and DB unchanged.')
