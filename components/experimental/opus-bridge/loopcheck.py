# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic Opus loopback over pipes. No device access, files or SSH by default."""
import ctypes as C, math, os, select, subprocess, time, sys
from ctypes.util import find_library
def check(args,frames=150):
    name=os.environ.get('OPUS_LIBRARY') or find_library('opus')
    if not name:raise RuntimeError("Set OPUS_LIBRARY to the host libopus path")
    lib=C.CDLL(name)
    for f in [lib.opus_encoder_create,lib.opus_decoder_create]:f.restype=C.c_void_p
    err=C.c_int()
    enc=C.c_void_p(lib.opus_encoder_create(16000,1,2048,C.byref(err)))
    assert enc.value and not err.value
    dec=C.c_void_p(lib.opus_decoder_create(16000,1,C.byref(err)))
    assert dec.value and not err.value
    lib.opus_encoder_ctl.argtypes=[C.c_void_p,C.c_int]
    assert not lib.opus_encoder_ctl(enc,4002,C.c_int(24000))
    assert not lib.opus_encoder_ctl(enc,4006,C.c_int(0))
    a=(C.c_int16*320)();b=(C.c_ubyte*60)()
    start=time.monotonic()
    child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    times=[];original=[];replayed=[]
    def take(n):
        out=b''
        while len(out)<n:
            assert select.select([child.stdout],[],[],2.5)[0],"timeout"
            s=os.read(child.stdout.fileno(),n-len(out));assert s,"early EOF"
            out+=s
        return out
    try:
        assert take(1)==b'R'
        epoch=time.monotonic()
        for i in range(frames):
            for j in range(320):
                t=(320*i+j)/16000
                a[j]=int((10000+3000*math.sin(t*24))*math.sin(2*math.pi*(310*t+65*t*t)))
            original.extend(a)
            time.sleep(max(0,epoch+0.020*i-time.monotonic()))
            t0=time.monotonic()
            assert lib.opus_encode(enc,a,320,b,60)==60
            assert child.stdin.write(b'\x01'+bytes(b))==61
            assert take(1)==b'D'
            assert lib.opus_decode(dec,take(60),60,a,320,0)==320
            assert take(1)==b'A'
            times.append((time.monotonic()-t0)*1000)
            replayed.extend(a)
        child.stdin.close()
        assert child.wait(timeout=2)==0
    finally:
        if child.poll() is None:child.kill();child.wait()
        lib.opus_encoder_destroy(enc);lib.opus_decoder_destroy(dec)
    def score(k):
        x=original[:12000:4]; y=replayed[k:k+12000:4]
        return sum(a*b for a,b in zip(x,y))/(sum(a*a for a in x)*sum(b*b for b in y))**0.5
    corr,lag=max((score(i),i) for i in range(401))
    times.sort()
    print("frames",frames,"startup_ms",round((epoch-start)*1000),"rtt_ms(p50,p95,max)",[round(times[i],2) for i in [len(times)//2,int(.95*len(times)),-1]],"over20ms",sum(t>20 for t in times),"correlation",round(corr,3),"codec_offset_ms",lag/16)
    assert corr>.70 and times[int(.95*len(times))]<45 and max(times)<250

def reject_bad_frames(binary):
    for invalid in [bytes([6]),bytes([255]),b'\x01'+bytes(12)]:
        p=subprocess.Popen([binary,'--loop'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            assert p.stdout.read(1)==b'R'
            p.stdin.write(b'\x00'+invalid)
            p.stdin.flush()
            if len(invalid)>1: p.stdin.close()
            rc=p.wait(timeout=2)
            assert rc in (0,14,15) and p.stdout.read()==b''
            if len(invalid)==1:assert rc==14
        finally:
            if p.poll() is None:p.kill();p.wait()
            p.stdout.close();p.stdin.close()
    print("PASS: heartbeat, invalid counts, truncated data and EOF")

if __name__=='__main__':
    if len(sys.argv)!=2 or not __debug__:raise SystemExit("usage: python3 loopcheck.py /path/to/bridge")
    binary=sys.argv[1]
    check([binary,'--loop'])
    reject_bad_frames(binary)
