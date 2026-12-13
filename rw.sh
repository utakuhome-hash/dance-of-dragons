#!/data/data/com.termux/files/usr/bin/bash
# کنترل بازی روی Railway از Termux
# bash rw.sh deploy | logs | restart | status | domain | env | setenv KEY=VALUE | pushenv
cd "$(dirname "$0")"
case "$1" in
  deploy)  railway up --detach ;;
  logs)    railway logs ;;
  restart) railway redeploy -y ;;
  status)  railway status ;;
  domain)  railway domain ;;
  env)     railway variable list ;;
  setenv)  shift; railway variable set "$@" ;;
  pushenv)
    # همهٔ مقدارهای .env را به Railway می‌فرستد (فقط یک‌بار لازم است)
    python3 - <<'PY'
import subprocess,re
args=[]
for line in open('.env',encoding='utf-8'):
    line=line.strip()
    if not line or line.startswith('#') or '=' not in line: continue
    k,v=line.split('=',1); k=k.strip(); v=v.strip().strip('"').strip("'")
    if k in ('PORT',): continue
    args.append('%s=%s'%(k,v))
print('sending',len(args),'variables:',', '.join(a.split('=')[0] for a in args))
subprocess.run(['railway','variable','set','--skip-deploys']+args)
PY
    ;;
  *) echo "deploy | logs | restart | status | domain | env | setenv K=V | pushenv" ;;
esac
