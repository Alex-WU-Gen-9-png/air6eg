#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-only
# Local diagnostics only. Do not print addresses, identifiers or radio clients.
set -eu
export LC_ALL=C
iface=rax0
if [ "$#" -eq 1 ]; then iface="$1"; fi
case "$iface" in *[!a-zA-Z0-9_.-]*|-*|'') echo 'Invalid interface' >&2; exit 2 ;; esac
if [ "$#" -gt 1 ]; then echo 'Usage: check-runtime.sh [radio-interface]' >&2; exit 2; fi
if command -v air6-native-ipv6 >/dev/null 2>&1; then
    if air6-native-ipv6 check >/dev/null 2>&1; then
        echo 'native_ipv6=ready'
    else
        echo 'native_ipv6=check_required'
    fi
else
    echo 'native_ipv6=component_not_installed'
fi
if command -v iw >/dev/null 2>&1; then
    iw dev "$iface" info 2>/dev/null | awk '
    $1 == "channel" && $2 ~ /^[0-9]+$/ {
        channel=$2
        for(i=1;i<=NF;i++) {
            if($i=="width:" && $(i+1) ~ /^[0-9]+$/) width=$(i+1)
            if($i=="center1:" && $(i+1) ~ /^[0-9]+$/) center=$(i+1)
        }
    }
    END {
        if(channel && width && center)
            print "radio_channel="channel, "width_mhz="width, "center_mhz="center
        else print "radio=unavailable"
    }'
else
    echo 'radio=unavailable'
fi
for pcm in pcm2p pcm6c; do
    name="/proc/asound/card0/$pcm/sub0/status"
    if [ ! -r "$name" ]; then echo "$pcm=unavailable"; continue; fi
    awk -v name="$pcm" 'NR==1{
        state=($1=="closed" ? "closed" : ($1=="state:" && $2~/^[A-Z_]+$/ ? $2 : "unknown"))
        print name "=" state
    }' "$name"
done
if command -v lua >/dev/null 2>&1 && lua -e '
    local f=require("nixio.fs")
    assert(type(f.readfile)=="function" and type(f.writefile)=="function")
' >/dev/null 2>&1; then
    echo 'nixio_fs=available'
else
    echo 'nixio_fs=check_required'
fi
