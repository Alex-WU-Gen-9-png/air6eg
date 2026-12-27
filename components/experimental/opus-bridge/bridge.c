// SPDX-License-Identifier: AGPL-3.0-only
// Ephemeral SSH stdio bridge. No listener, credentials, recordings, dialling or mixer changes.
// Mac -> Air: 1..5 followed by that many 60-byte CBR frames. 0 is a heartbeat.
// Air -> Mac: 'R' ready, 'A' decoded, 'D' plus one Opus frame, 'X' xrun, 'L' old uplink dropped.
#define _GNU_SOURCE
#include <unistd.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <signal.h>
#include <errno.h>
#include <poll.h>
#include <dlfcn.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif
#ifndef AIR6_LIVE
#define AIR6_LIVE 0
#endif
#if AIR6_LIVE && !defined(__linux__)
#error "ALSA call endpoints are only supported on Linux targets"
#endif
#ifndef OPUS_LIBRARY
#define OPUS_LIBRARY "libopus.so.0"
#endif
#include <sys/resource.h>
#include <time.h>
enum { N=320,B=60,Q=5 };
#define FN(ret,name,...) static ret (*name)(__VA_ARGS__)
#define LOAD(lib,name) do{*(void**)(&name)=dlsym(lib,#name);if(!name)return 0;}while(0)
FN(void*,opus_encoder_create,int,int,int,int*);
FN(void*,opus_decoder_create,int,int,int*);
FN(int,opus_encoder_ctl,void*,int,...);
FN(int,opus_encode,void*,const int16_t*,int,unsigned char*,int);
FN(int,opus_decode,void*,const unsigned char*,int,int16_t*,int,int);
FN(const char*,opus_get_version_string,void);
static void *enc,*dec;
static int opus_init(void){
    void *p=dlopen(OPUS_LIBRARY,RTLD_NOW); if(!p)return 0;
    LOAD(p,opus_encoder_create);LOAD(p,opus_decoder_create);LOAD(p,opus_encoder_ctl);
    LOAD(p,opus_encode);LOAD(p,opus_decode);LOAD(p,opus_get_version_string);
    int e=-1;
    enc=opus_encoder_create(16000,1,2048,&e); if(!enc||e)return 0;
    dec=opus_decoder_create(16000,1,&e); if(!dec||e)return 0;
    return !opus_encoder_ctl(enc,4002,24000)&&!opus_encoder_ctl(enc,4006,0)&&!opus_encoder_ctl(enc,4010,5);
}
FN(int,snd_pcm_open,void**,const char*,int,int);
FN(int,snd_pcm_close,void*);
FN(int,snd_pcm_prepare,void*);
FN(int,snd_pcm_start,void*);
FN(int,snd_pcm_drop,void*);
FN(int,snd_pcm_nonblock,void*,int);
FN(int,snd_pcm_hw_params_malloc,void**);
FN(void,snd_pcm_hw_params_free,void*);
FN(int,snd_pcm_hw_params_any,void*,void*);
FN(int,snd_pcm_hw_params_set_access,void*,void*,int);
FN(int,snd_pcm_hw_params_set_format,void*,void*,int);
FN(int,snd_pcm_hw_params_set_channels,void*,void*,unsigned);
FN(int,snd_pcm_hw_params_set_rate,void*,void*,unsigned,int);
FN(int,snd_pcm_hw_params_set_period_size,void*,void*,unsigned long,int);
FN(int,snd_pcm_hw_params_set_buffer_size,void*,void*,unsigned long);
FN(int,snd_pcm_hw_params,void*,void*);
FN(int,snd_pcm_poll_descriptors,void*,struct pollfd*,unsigned);
FN(long,snd_pcm_readi,void*,void*,unsigned long);
FN(long,snd_pcm_writei,void*,const void*,unsigned long);
static int alsa_init(void){
    void *a=dlopen("libasound.so.2",RTLD_NOW); if(!a)return 0;
    LOAD(a,snd_pcm_open);LOAD(a,snd_pcm_close);LOAD(a,snd_pcm_prepare);LOAD(a,snd_pcm_start);
    LOAD(a,snd_pcm_drop);LOAD(a,snd_pcm_nonblock);LOAD(a,snd_pcm_hw_params_malloc);
    LOAD(a,snd_pcm_hw_params_free);LOAD(a,snd_pcm_hw_params_any);LOAD(a,snd_pcm_hw_params_set_access);
    LOAD(a,snd_pcm_hw_params_set_format);LOAD(a,snd_pcm_hw_params_set_channels);
    LOAD(a,snd_pcm_hw_params_set_rate);LOAD(a,snd_pcm_hw_params_set_period_size);
    LOAD(a,snd_pcm_hw_params_set_buffer_size);LOAD(a,snd_pcm_hw_params);
    LOAD(a,snd_pcm_poll_descriptors);LOAD(a,snd_pcm_readi);LOAD(a,snd_pcm_writei);return 1;
}
static int open_pcm(void **out,int capture){
    void *h=0,*p=0;
    if(snd_pcm_open(&h,capture?"hw:0,6":"hw:0,2",capture,1)<0)return 0;
    *out=h;
    if(snd_pcm_hw_params_malloc(&p)<0)return 0;
    int ok=snd_pcm_hw_params_any(h,p)>=0 && snd_pcm_hw_params_set_access(h,p,3)>=0 &&
        snd_pcm_hw_params_set_format(h,p,2)>=0 && snd_pcm_hw_params_set_channels(h,p,1)>=0 &&
        snd_pcm_hw_params_set_rate(h,p,16000,0)>=0 && snd_pcm_hw_params_set_period_size(h,p,N,0)>=0 &&
        snd_pcm_hw_params_set_buffer_size(h,p,4*N)>=0 && snd_pcm_hw_params(h,p)>=0 &&
        snd_pcm_prepare(h)>=0 && snd_pcm_nonblock(h,1)>=0;
    snd_pcm_hw_params_free(p);return ok;
}
static int io(int fd,void *p,size_t n){
    while(n){
        ssize_t r=fd?write(fd,p,n):read(fd,p,n);
        if(r<0&&errno==EINTR)continue;
        if(r<=0)return 0;
        p=(char*)p+r;n-=r;
    }return 1;
}
static int event(char c){return io(1,&c,1);}
static int down(const int16_t *pcm){
    unsigned char b[B+1]={'D'};
    return opus_encode(enc,pcm,N,b+1,B)==B&&io(1,b,sizeof b);
}
static long long ms(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec*1000LL+t.tv_nsec/1000000;
}
static int active(void){return access("/var/run/air6_voice_active.flag",F_OK)==0;}
static int run(int loop, void *rx, void *tx){
    int16_t silence[N]={0},up[Q][N]={0},pcm[N];
    unsigned head=0,len=0;
    struct pollfd f[2]={{.fd=0,.events=POLLIN},{.fd=-1}};
    if(!loop){
        if(snd_pcm_poll_descriptors(rx,&f[1],1)!=1||snd_pcm_start(rx)<0)return 10;
        if(snd_pcm_writei(tx,silence,N)!=N||snd_pcm_writei(tx,silence,N)!=N)return 11;
    }
    if(!event('R'))return 12;
    long long seen=ms(),last=seen,arrival=0;
    int xruns=0;
    for(;;){
        alarm(4);
        int count=poll(f,loop?1:2,250);
        if(count<0&&errno==EINTR)continue;
        long long now=ms();
        if(count<0||now-seen>2800||(!loop&&(!active()||now-last>900)))return 13;
        if(f[0].revents&(POLLERR|POLLHUP|POLLNVAL))return 0;
        if(f[0].revents&POLLIN){
            unsigned char m=0,packet[B];
            if(!io(0,&m,1))return 0;
            if(m>Q)return 14;
            seen=now;
            for(unsigned i=0;i<m;i++){
                if(!io(0,packet,B)||opus_decode(dec,packet,B,pcm,N,0)!=N)return 15;
                if(loop){if(!down(pcm))return 16;continue;}
                if(len==Q){head=(head+1)%Q;len--;if(!event('L'))return 17;}
                memcpy(up[(head+len)%Q],pcm,sizeof pcm);len++;arrival=ms();
            }
            if(m&&!event('A'))return 18;
        }
        if(loop||!f[1].revents)continue;
        long got=snd_pcm_readi(rx,pcm,N);
        if(got==-EAGAIN)continue;
        if(got==-EPIPE&&++xruns<5&&snd_pcm_prepare(rx)>=0&&snd_pcm_start(rx)>=0&&event('X'))continue;
        if(got!=N||!down(pcm))return 19;
        last=ms();
        if(last-arrival>120)len=0;
        long n=snd_pcm_writei(tx,len?up[head]:silence,N);
        if(n==-EPIPE&&++xruns<5&&snd_pcm_prepare(tx)>=0&&event('X')){
            if(snd_pcm_writei(tx,silence,N)!=N)return 20;
            n=snd_pcm_writei(tx,len?up[head]:silence,N);
        }
        if(n==-EAGAIN)continue;
        if(n!=N)return 21;
        if(len){head=(head+1)%Q;len--;}
    }
}
int main(int argc,char **argv){
    struct rlimit no_core={0,0};setrlimit(RLIMIT_CORE,&no_core);
#ifdef __linux__
    if(prctl(PR_SET_PDEATHSIG,SIGTERM)<0)return 2;
#endif
    signal(SIGPIPE,SIG_IGN);alarm(5);
    if(argc!=2||!opus_init()||(AIR6_LIVE&&!alsa_init()))return 2;
    if(!strcmp(argv[1],"--probe")){puts(opus_get_version_string());return 0;}
    if(!strcmp(argv[1],"--loop"))return run(1,0,0);
    if(!AIR6_LIVE||strcmp(argv[1],"--live")||!active())return 3;
    void *rx=0,*tx=0;
    int r=open_pcm(&rx,1)&&open_pcm(&tx,0)?run(0,rx,tx):4;
    if(rx){snd_pcm_drop(rx);snd_pcm_close(rx);}
    if(tx){snd_pcm_drop(tx);snd_pcm_close(tx);}
    return r;
}
