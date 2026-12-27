"""Local fixtures only. Does not contact the network or read a real mailbox."""
from pathlib import Path
import hashlib,sqlite3,subprocess,tempfile,shutil,os
here=Path(__file__).resolve().parent
src=(here/'air6-sms-snapshot').read_text()
lua=shutil.which('luajit') or shutil.which('lua')
assert lua
preamble=r'''
local synthetic=os.getenv("FIXTURE")
local old=io.popen
local dbreads=0
io.popen=function(cmd,mode)
 if cmd:match("action=auth_status") then
  return {read=function()return "Status: 200 OK\r\n\r\n"..synthetic end,close=function()end}
 end
 assert(cmd:match("^/usr/bin/sqlite3 %-readonly %-batch"),"read-only missing")
 assert(synthetic=="accepted" or synthetic=="broken","data opened before authentication")
 dbreads=dbreads+1
 if synthetic=="broken" then return {read=function()return "truncated" end,close=function()end} end
 cmd=cmd:gsub("/etc/wind/sms.db","fixture.db")
 return old(cmd,mode)
end
package.preload["luci.jsonc"]=function()
 return {
  parse=function(v)
   assert(v==synthetic)
   return {ok=true,passwordConfigured=synthetic~="unconfigured",authenticated=synthetic~="unauthenticated"}
  end,
  stringify=function(v)
   if v.ok then
    assert(dbreads==1 and v.readOnly and #v.messages==100)
    assert(v.messages[1].id==109 and v.messages[1].text=="第一行\n第二行|end")
    assert(v.messages[1].phone=="fake|recipient" and v.messages[1].read==false)
    assert(v.messages[100].id==10 and v.messages[100].read==true)
    return "fixture-ok"
   end
   return "denied"
  end
 }
end
'''
with tempfile.TemporaryDirectory(prefix="Air6-fixture-") as d:
 db=Path(d)/'fixture.db'
 c=sqlite3.connect(db)
 c.execute("CREATE TABLE sms(id INTEGER PRIMARY KEY,type TEXT,phone TEXT,timestamp INTEGER,read INTEGER,text TEXT)")
 c.executemany("INSERT INTO sms VALUES(?,?,?,?,?,?)",[(i,'received','fake|recipient',1700000000+i,1-i%2,'第一行\n第二行|end') for i in range(1,110)])
 c.commit();c.close()
 before=hashlib.sha256(db.read_bytes()).digest()
 tests=[("unconfigured","GET","fixture","","",401),("unauthenticated","GET","fixture","","",401),
        ("accepted","GET","","","",401),("accepted","GET","fixture","query","",400),
        ("accepted","GET","fixture","","https://test.invalid",403),("accepted","POST","fixture","","",405),
        ("broken","GET","fixture","","",503),("accepted","GET","fixture","","",200)]
 for fixture,method,cookie,query,origin,status in tests:
  env=dict(PATH='/usr/bin:/bin',REQUEST_METHOD=method,HTTP_COOKIE=cookie,QUERY_STRING=query,HTTP_ORIGIN=origin,FIXTURE=fixture)
  out=subprocess.run([lua,'-'],input=preamble+src.split('\n',1)[1],text=True,cwd=d,env=env,stdout=subprocess.PIPE,check=True).stdout
  assert out.startswith('Status: '+str(status)+' ') and 'Cache-Control: no-store' in out
  assert out.endswith('fixture-ok' if status==200 else 'denied')
 assert before==hashlib.sha256(db.read_bytes()).digest()
 print("8 local checks passed. 109 generated records. Unchanged test DB, auth gate, method, origin, truncated query, UTF-8, result limit.")
