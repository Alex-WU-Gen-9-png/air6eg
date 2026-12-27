#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-only
# Run from a trusted directory on the router. The default action only checks.
set -eu
export LC_ALL=C
fail(){ echo "air6-sms-snapshot: $1" >&2; exit 78; }
mode=${1:-check}
case "$mode" in install|check|rollback) ;; *) fail invalid_action ;; esac
[ "$#" -le 1 ] || fail invalid_arguments
[ "$(id -u)" = 0 ] || fail root_required
grep -q 'gem6xxx/softbank_air6_rg620t_emmc' /etc/openwrt_release || fail target
expected=5450b91fc9848a09cc17da20cba4a03c9a099ddb4108c2cf5982939eb4d5e8ab
if [ "$mode" = install ];then
    [ "$(jsonfilter -i /etc/air6-version.json -e '@.version')" = 2.6.12 ] || fail version
    [ "$(jsonfilter -i /etc/air6-version.json -e '@.buildCode')" = 2026113001 ] || fail build
    cd "$(dirname "$0")"
    exec < ./air6-sms-snapshot
fi
# Deployment body below is also exercised by rollback_check.py.

umask 077
dest=/www/cgi-bin/air6-sms-snapshot
api=/www/cgi-bin/air6-api
is_ours() { test -f "$1" && test ! -L "$1" && test "$(sha256sum "$1" | cut -d' ' -f1)" = "$expected"; }
idle() {
  test ! -e /var/run/air6_voice_active.flag || fail active
  callstate=$(mipc_wan_cli --get_call_status 2>/dev/null)
  echo "$callstate"|grep -Eq 'result:0([^0-9]|$)' || fail unavailable
  echo "$callstate"|grep -Eq 'count:0([^0-9]|$)' || fail active
}
test ! -L "$dest" && test ! -L /www/cgi-bin || fail symlink
if test -e "$dest";then is_ours "$dest" || fail unknown_file; state=installed;else state=absent;fi
if test "$mode" = check;then echo "reader=$state";exit 0;fi
if test "$mode" = rollback;then
  if test "$state" = installed;then idle;is_ours "$dest" || fail concurrent;rm "$dest";fi
  test ! -e "$dest" || fail rollback
  echo reader=absent
  exit 0
fi
test "$(sha256sum "$api"|cut -d' ' -f1)" = d0908fa44db301d54d1f59288c58e20b3a39851031fed4d85d12e2d7ddbe496c || fail api
test -x /usr/bin/sqlite3 && /usr/bin/sqlite3 -help 2>&1 |grep -q -e '-readonly' || fail sqlite
test -r /etc/wind/sms.db && test ! -L /etc/wind/sms.db || fail db
idle
deny(){
  env -i PATH=/bin:/usr/bin:/sbin:/usr/sbin REQUEST_METHOD=GET QUERY_STRING= "$1" </dev/null 2>/dev/null |head -n 1 |grep -q '^Status: 401 '
}
if test "$state" = installed;then deny "$dest" || fail auth_guard;echo reader=installed;exit 0;fi
work=$(mktemp -d /tmp/a6-sms-check.XXXXXX) || fail temp
trap 'rm -f "$work/reader";rmdir "$work"' EXIT
cat > "$work/reader"
is_ours "$work/reader" || fail transfer
chmod 700 "$work/reader"
FILE="$work/reader" lua -e 'assert(loadfile(os.getenv("FILE")))' || fail syntax
deny "$work/reader" || fail guard
idle
# Exclusive noclobber creation. Keep 0600 until the complete file has been checked.
(set -C; cat "$work/reader" > "$dest") || fail concurrent
is_ours "$dest" || fail verify
chmod 755 "$dest"
if ! deny "$dest";then is_ours "$dest" && rm "$dest";fail auth_guard;fi
echo 'reader=installed original_api=unchanged anonymous=denied'
