/* Reuse the pinned continuum solver. The historical TCP entry point is not
 * called in this configuration. All policies use one controller binary. */
#define main archived_tcp_main
#include "../src/surggate_rt.c"
#undef main
#include "geometry.h"
#include "runtime.h"

static void propose(Config cfg, Offer *m, int recovery) {
    m->phase=recovery ? (2*m->seq)%100 : 2*(m->seq-1);
    double u=center_at(cfg,m->phase);
    center_xyz(u,m->center);
    if(recovery) { m->joints[0]=30; return; } /* Retreat away from the modeled path. */
    memcpy(m->joints,replay[m->seq-1],sizeof m->joints);
    if(cfg.policy!=REPLAY) {
        double p[3],c[3];
        catheter_continuum_fk(m->joints[0],m->joints[1],m->joints[2],p);
        if(cfg.policy==CAPSULE)u=clip(-.8*(p[0]+11)+.6*(p[2]-10),-2.976,2.717);
        center_xyz(u,c);
        if(push_out(p,c,cfg.policy==CAPSULE?6.13:11.73))
            catheter_continuum_ik(p,m->joints);
    }
}

static int send_offer(int coid, Offer *m, size_t bytes) {
    int result=MsgSend(coid,m,bytes,NULL,0);
    if(result<0){perror("controller MsgSend");exit(3);}
    return result;
}

static void until(int64_t target) {
    struct timespec ts={target/1000000,(target%1000000)*1000};
    int e;
    do e=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,NULL); while(e==EINTR);
    if(e)exit(4);
}

static void *observer(void *arg) {
    int coid=*(int*)arg;
    for(;;) { MsgSendPulse(coid,60,PROBE,0); usleep(4000); }
    return NULL;
}

int control(Config cfg, int channel, int recovery, const char *fault, int delay) {
    int coid=ConnectAttach(0,getppid(),channel,_NTO_SIDE_CHANNEL,0);
    if(coid<0){perror("ConnectAttach");return 2;}
    Offer m;
    int64_t due=clock_us();
    for(unsigned i=1;i<=(recovery?63u:4u);i++) {
        until(due);
        m=(Offer){.kind=COMMAND,.version=1,.seq=i};
        propose(cfg,&m,recovery);
        int h=horizon(cfg,&m,.01);
        m.accepted=clock_us();
        m.valid_until=m.accepted+h;
        if(send_offer(coid,&m,sizeof m)!=(i>=3))return 5;
        due+=10000;
    }
    if(recovery) {for(;;)pause();}
    Offer ping={.kind=PING,.version=1,.seq=m.seq};
    for(int t=5000;t<delay;t+=5000) {
        until(m.accepted+t);
        send_offer(coid,&ping,sizeof ping);
    }
    until(m.accepted+delay);
    ping.kind=FAULT;
    send_offer(coid,&ping,sizeof ping);
    if(!strcmp(fault,"crash"))_exit(17);
    if(!strcmp(fault,"disconnect")){ConnectDetach(coid);for(;;)pause();}
    if(!strcmp(fault,"stall")){
        pthread_t p;
        if(pthread_create(&p,NULL,observer,&coid))return 6;
    }
    if(!strcmp(fault,"silence")) {
        ping.kind=PING;
        for(;;){usleep(5000);send_offer(coid,&ping,sizeof ping);}
    }
    if(!strcmp(fault,"malformed"))send_offer(coid,&m,7);
    if(!strcmp(fault,"replay"))send_offer(coid,&m,sizeof m);
    if(!strcmp(fault,"offmodel")){
        int64_t h=m.valid_until-m.accepted;
        m.seq++;m.center[1]=1;m.accepted=clock_us();m.valid_until=m.accepted+h;
        send_offer(coid,&m,sizeof m);
    }
    for(;;)pause();
}
