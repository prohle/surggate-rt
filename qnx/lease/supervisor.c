#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>
#include <sched.h>
#include <signal.h>
#include <spawn.h>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include "geometry.h"
#include "runtime.h"
extern char **environ;

typedef struct {
    pid_t pid;
    int scoid,run;
    uint32_t seq;
    int64_t accepted,heartbeat,expiry;
} Authority;

static int64_t limit(Config cfg,Authority s) {
    int64_t wd=s.heartbeat+WD;
    return cfg.fixed || wd<s.expiry-RESERVE ? wd : s.expiry-RESERVE;
}
static void die(const char *where) {perror(where);exit(2);}
static void priority(int p) {
    struct sched_param sp={.sched_priority=p};
    if(sched_setscheduler(0,SCHED_FIFO,&sp)<0)die("FIFO");
}
static void retire(pid_t pid) {
    if(kill(pid,SIGKILL)<0 && errno!=ESRCH)die("retire");
    int st;
    while(waitpid(pid,&st,0)<0)if(errno!=EINTR)die("waitpid");
    printf("EXIT %d %d %d\n",pid,WIFEXITED(st)?WEXITSTATUS(st):-1,WIFSIGNALED(st)?WTERMSIG(st):0);
}

static int run(char **av,Config cfg,int recovery) {
    int ch=ChannelCreate(_NTO_CHF_DISCONNECT | _NTO_CHF_FIXED_PRIORITY);
    if(ch<0)die("ChannelCreate");
    int coid=ConnectAttach(0,0,ch,_NTO_SIDE_CHANNEL,0);
    if(coid<0)die("timer attach");
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev,coid,63,TICK,0);
    struct itimerspec tick={{0,1000000},{0,1000000}};
    timer_t timer;
    if(timer_create(CLOCK_MONOTONIC,&ev,&timer)||timer_settime(timer,0,&tick,NULL))die("timer");
    char channel[24];snprintf(channel,sizeof channel,"%d",ch);
    char *args[]={av[0],av[1],av[2],av[3],av[4],av[5],av[6],av[7],channel,recovery?"1":"0",NULL};
    Authority s={.scoid=-1};
    int e=posix_spawn(&s.pid,av[0],NULL,NULL,args,environ);
    if(e){errno=e;die("spawn controller");}
    printf("START %d %d\n",recovery,s.pid);
    int64_t start=clock_us(), inject=0,first_run=0;
    int ok=0, probes=0;
    const char *reason="incomplete";
    for(;;){
        union { Offer offer; struct _pulse pulse; } buf={0};
        struct _msg_info info;
        int id=MsgReceive(ch,&buf,sizeof buf,&info);
        int64_t now=clock_us();
        if(id<0){if(errno==EINTR)continue;die("receive");}
        /* Check expiry before looking at a late heartbeat or renewal. */
        if(s.seq && now>=limit(cfg,s)){
            reason=limit(cfg,s)==s.heartbeat+WD?"heartbeat":"lease";
            ok=!recovery && s.run && (inject || !strcmp(reason,"lease"));
            break;
        }
        if(now-start>3000000){reason="timeout";break;}
        if(!id){
            if(buf.pulse.code==_PULSE_CODE_DISCONNECT){
                if(buf.pulse.scoid==s.scoid){reason="disconnect";ok=inject && !recovery;break;}
                ConnectDetach(buf.pulse.scoid);
            }else if(buf.pulse.code==PROBE && buf.pulse.scoid==s.scoid)probes++;
            continue;
        }
        if(info.pid!=s.pid || (s.scoid!=-1 && info.scoid!=s.scoid)){
            MsgError(id,EPERM);continue;
        }
        s.scoid=info.scoid;
        Offer *m=&buf.offer;
        int full=info.srcmsglen==sizeof *m && info.msglen==sizeof *m;
        if(full && m->version==1 && (m->kind==PING || m->kind==FAULT) &&
           s.run && m->seq==s.seq) {
            s.heartbeat=now;
            if(m->kind==FAULT){
                inject=now;
                if(!strcmp(av[5],"freeze") && kill(s.pid,SIGSTOP))die("freeze");
                printf("INJECT %" PRId64 "\n",inject);
            } else printf("HB %" PRId64 "\n",now);
        } else {
            if(!full || !valid_offer(cfg,m,sizeof *m,1,s.seq,s.accepted,now)){
                reason=!full?"malformed":m->seq<=s.seq?"sequence":"invalid";
                ok=inject && !recovery && s.run;
                printf("DENY %d %u %d\n",(int)info.srcmsglen,m->seq,info.pid);
                MsgError(id,EINVAL);
                break;
            }
            now=clock_us();
            if((s.seq && now>=limit(cfg,s)) || now>=m->valid_until-RESERVE) {
                reason="late"; break;
            }
            s.accepted=m->accepted;s.expiry=m->valid_until;s.heartbeat=now;
            s.seq=m->seq;s.run=s.seq>=3;
            if(s.seq==3)first_run=now;
            printf("CMD %u %u %" PRId64 " %" PRId64 " %" PRId64 " %d %.17g %.17g %.17g %.17g %.17g %.17g\n",
                   s.seq,m->phase,s.accepted,now,s.expiry,s.run,
                   m->joints[0],m->joints[1],m->joints[2],m->center[0],m->center[1],m->center[2]);
        }
        if(MsgReply(id,s.run,NULL,0)<0){reason="reply";break;}
        if(recovery && s.seq==63){
            ok=now-first_run>=500000;
            reason="complete";break;
        }
    }
    s.run=0;
    int64_t stopped=clock_us();
    printf("STOP %s %" PRId64 " %" PRId64 " %d\n",reason,stopped,limit(cfg,s),probes);
    fflush(stdout);
    timer_delete(timer);retire(s.pid);ConnectDetach(coid);ChannelDestroy(ch);
    return ok;
}

int main(int argc,char **av){
    if(argc==2 && !strcmp(av[1],"load")){
        priority(10);
        for(;;){} /* One additional runnable guest thread. */
    }
    if(argc!=8 && argc!=10)return 2;
    Config cfg={.policy=!strcmp(av[2],"sphere")?SPHERE:!strcmp(av[2],"capsule")?CAPSULE:REPLAY,
                .provider=!strcmp(av[3],"linear")?LINEAR:HEART,.rate=atoi(av[4]),.fixed=!strcmp(av[1],"fixed")};
    if((!cfg.fixed && strcmp(av[1],"lease")) ||
       (!cfg.policy && strcmp(av[2],"replay")) || (!cfg.provider && strcmp(av[3],"heart")) ||
       (strcmp(av[4],"1") && strcmp(av[4],"2")))return 2;
    if(argc==10){priority(62);return control(cfg,atoi(av[8]),atoi(av[9]),av[5],atoi(av[6]));}
    priority(63);
    static char buffer[32768];
    setvbuf(stdout,buffer,_IOFBF,sizeof buffer);
    pid_t load=0;
    if(atoi(av[7])){
        char *args[]={av[0],"load",NULL};
        if(posix_spawn(&load,av[0],NULL,NULL,args,environ))die("load");
    }
    printf("CONFIG %s %s-v1 %s-v1 %d %s %s %s\n",av[1],av[2],av[3],cfg.rate,av[5],av[6],av[7]);
    int ok=run(av,cfg,0);
    if(!run(av,cfg,1))ok=0;
    if(load)retire(load);
    return ok?0:1;
}
