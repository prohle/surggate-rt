/* Host harness for the actual Studio event loop. Only time, QNX IPC, process
 * control, logs and the surrounding supervisor state are supplied here. */
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <setjmp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "geometry.h"

_Static_assert(WD==30000 && REACTION==5000 && BRAKE==3000 && RESERVE==8000,
               "Review proof and tests when budgets change");
enum { PULSE_CODE_HEARTBEAT=5, PID=42 };
struct _pulse { int code, scoid; union sigval value; };
struct _msg_info { int pid; size_t srcmsglen, msglen; };
struct _client_info { int pid; };
static pthread_mutex_t g_act_mx=PTHREAD_MUTEX_INITIALIZER;
static pid_t g_child=PID,live_pid,live_stop_pid;
static int64_t live_progress,live_expiry,live_accepted,live_stop,live_stop_limit;
static unsigned live_count,live_seq,live_stop_seq,g_wd_trips,g_hb_pulses;
static int g_hb_armed;
static double g_last_hb_ms,g_t_inject=-1,g_t_detect=-1,g_t_estop=-1;
static char g_act_state[24],g_act_reason[48],live_stop_reason[48];
static void set_actuator(const char *,const char *);

enum Event { TIMER, BEAT, SPOOF, GOOD, WRONG_PID, REPLAYED, SKIP, OFF_MODEL,
             FORGED_EXPIRY, TRUNCATED, FUTURE, LOST_REPLY, EVENTS };
static enum Event event;
static int64_t received,commit;
static int calls,reads,kills,response;
static unsigned checks;
static Offer offer;
static jmp_buf done;

static int fake_clock(clockid_t clock,struct timespec *ts){
    assert(clock==CLOCK_MONOTONIC);
    int64_t t=reads++ ? commit : received;
    *ts=(struct timespec){t/1000000,(t%1000000)*1000};
    return 0;
}
static int MsgReceive(int chid,void *buf,size_t size,struct _msg_info *info){
    assert(chid==1 && size>=sizeof offer);
    if(calls++)longjmp(done,1);
    if(event<=SPOOF){
        struct _pulse p={.code=event==TIMER?0:PULSE_CODE_HEARTBEAT,
                         .scoid=7,.value.sival_int=PID};
        memcpy(buf,&p,sizeof p);
        return 0;
    }
    *info=(struct _msg_info){event==WRONG_PID?PID+1:PID,
                            event==TRUNCATED?7:sizeof offer,sizeof offer};
    memcpy(buf,&offer,sizeof offer);
    return 2;
}
static int ConnectClientInfo(int scoid,struct _client_info *info,int flags){
    assert(scoid==7 && !flags);
    info->pid=event==SPOOF?PID+1:PID;
    return 0;
}
static void MsgError(int id,int code){assert(id==2 && code==EPERM);response=-1;}
static int MsgReply(int id,int count,const void *t,size_t size){
    assert(id==2 && size==sizeof commit && *(const int64_t *)t==commit);
    response=count;
    return event==LOST_REPLY?-1:0;
}
static void fake_kill(pid_t pid,int sig){assert(pid==PID && sig==SIGKILL);kills++;}
static void slog(const char *fmt,...){(void)fmt;}
#define clock_gettime fake_clock
#define kill fake_kill
#include "authority.h"
#undef kill
#undef clock_gettime

static void set_actuator(const char *state,const char *why){
    assert(strcmp(state,"ESTOP")==0);
    pthread_mutex_lock(&g_act_mx);
    withdraw_locked(why,commit);
    pthread_mutex_unlock(&g_act_mx);
}
/* Keep the test escape point outside the supervisor compiler frame. */
static __attribute__((noinline)) void dispatch_case(void){live_loop(1);}
static void step(enum Event e,int64_t time,int delay){
    event=e;received=time;commit=time+delay;
    response=-2;reads=calls=kills=0;
    if(!setjmp(done))dispatch_case();
    assert(reads>=2);
    checks++;
}
static void init(unsigned count,int64_t wd,int64_t geom){
    live_pid=PID;live_count=count;live_seq=7;
    live_accepted=geom-26000;
    live_expiry=count ? geom+8000 : 0;
    live_progress=wd-30000;
    live_stop=0;live_stop_limit=0;live_stop_seq=0;live_stop_pid=0;
    g_hb_armed=1;g_hb_pulses=g_wd_trips=0;
    strcpy(g_act_state,count==3?"RUN":"ESTOP");
}
static void prepare(enum Event e,int64_t time){
    const Config cfg={REPLAY,HEART,2,0};
    offer=(Offer){.kind=COMMAND,.version=1,.seq=live_seq+1,.phase=6,.accepted=time};
    memcpy(offer.joints,replay[3],sizeof offer.joints);
    center_xyz(center_at(cfg,6),offer.center);
    assert(horizon(cfg,&offer,.01)==34000);
    if(e==REPLAYED)offer.seq--;
    if(e==SKIP)offer.seq++;
    if(e==FUTURE)offer.accepted++;
    if(e==OFF_MODEL)offer.center[1]=.001;
    offer.valid_until=offer.accepted+34000+(e==FORGED_EXPIRY);
}
static void boundary(unsigned count,int64_t wd,int64_t geo,enum Event e,int delay){
    const int64_t t=100000,now=t+delay;
    init(count,wd,geo);
    prepare(e,t);
    step(e,t,delay);
    /* Independent oracle for the state at completion of one serialized event. */
    int trip=now>=wd,expired=count && now>=geo;
    int owner=e>=GOOD && e!=WRONG_PID;
    int grant=owner && !trip && e==GOOD;
    unsigned prior=expired || trip ? 0:count;
    unsigned expected=grant?(prior==3?3:prior+1):owner?0:prior;
    assert(live_count==expected);
    assert(!strcmp(g_act_state,expected==3?"RUN":"ESTOP"));
    assert(kills==trip && g_wd_trips==(unsigned)trip);
    assert(g_hb_pulses==(unsigned)(!trip && e==BEAT));
    assert(live_progress==(!trip && e==BEAT?now:wd-30000));
    if(e>=GOOD)assert(response==(trip||!owner?-1:e==LOST_REPLY?(int)(prior==3?3:prior+1):(int)expected));
    if(expected==3)assert(live_deadline()>now);
    if(count==3 && (trip || expired || (owner && !grant))){
        assert(live_stop==now && live_stop_pid==PID);
        assert(live_stop_seq==(unsigned)(!trip && !expired && e==LOST_REPLY?8:7));
        if(live_stop_seq==7)assert(live_stop_limit==(wd<geo?wd:geo));
    }
}
int main(void){
    const int offsets[]={-5001,-5000,-1,0,1,4999,5000,5001};
    for(unsigned n=0;n<=3;n++)
        for(unsigned w=0;w<8;w++)
            for(unsigned g=0;g<8;g++)
                for(int e=TIMER;e<EVENTS;e++)
                    for(int lag=0;lag<=1;lag++)
                        boundary(n,100000+offsets[w],100000+offsets[g],e,lag);
    printf("PASS %u single-event boundary cases\n",checks);
    /* Same process, three successive grants, expiry despite a fresh pulse. */
    init(0,130000,110000);
    for(int i=0;i<3;i++){
        prepare(GOOD,100000+i*1000);
        step(GOOD,100000+i*1000,0);
        assert(response==i+1 && !strcmp(g_act_state,i==2?"RUN":"ESTOP"));
    }
    step(BEAT,127999,0);
    assert(live_deadline()==128000);
    step(BEAT,128000,0);
    assert(!live_count && live_stop==128000 && !strcmp(live_stop_reason,"LEASE_EXPIRED"));
    /* Owner restart must not inherit an old streak. Simulate parent exit clamp. */
    set_actuator("ESTOP","PROCESS_EXIT");
    live_pid=PID-1;g_hb_armed=0;
    step(BEAT,129000,0);
    assert(live_pid==PID && live_seq==0);
    prepare(GOOD,130000);step(GOOD,130000,0);
    assert(response==1 && live_count==1);
    init(3,110000,115000);live_seq=UINT32_MAX;
    prepare(GOOD,100000);step(GOOD,100000,0);
    assert(response==0 && !live_count);
    /* Offer valid at receive, itself stale when processed on a fresh heartbeat. */
    init(0,130000,110000);
    prepare(GOOD,100000);step(GOOD,100000,26000);
    assert(response==0 && !live_count);
    puts("PASS sequential rearm, expiry, restart, rollover and delayed validation");
}
