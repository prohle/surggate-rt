/* Included by the Studio supervisor, after the Resource Manager helpers.
 * The pulse loop alone receives leases. g_act_mx serializes withdrawal
 * with controller-originated ESTOP, status snapshots and child exit. */
static int64_t live_us(void) {
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts)) { perror("authority clock"); exit(71); }
    return (int64_t)ts.tv_sec*1000000+ts.tv_nsec/1000;
}
static int64_t live_deadline(void) {
    int64_t wd=live_progress+WD;
    return live_expiry && live_expiry-RESERVE<wd ? live_expiry-RESERVE : wd;
}
static void withdraw_locked(const char *why, int64_t now) {
    if(live_count>=3) {
        live_stop=now;
        live_stop_seq=live_seq;
        live_stop_limit=live_deadline();
        live_stop_pid=live_pid;
        snprintf(live_stop_reason,sizeof live_stop_reason,"%s",why);
        if(g_t_inject>0 && g_t_estop<0)g_t_estop=now/1000.;
    }
    live_count=0;
    live_expiry=0;
    strcpy(g_act_state,"ESTOP");
    snprintf(g_act_reason,sizeof g_act_reason,"%s",why);
}

static void live_loop(int chid) {
    const Config cfg={REPLAY,HEART,2,0};
    pid_t retired=0;
    for(;;){
        union {struct _pulse pulse;Offer offer;} packet={0};
        struct _msg_info info={0};
        int id=MsgReceive(chid,&packet,sizeof packet,&info);
        if(id<0) {
            if(errno==EINTR)continue;
            perror("authority MsgReceive"); exit(72);
        }
        pid_t pid=g_child;
        int sender=id>0 && pid>0 && info.pid==pid;
        int ping=0;
        if(!id && packet.pulse.code==PULSE_CODE_HEARTBEAT && pid>0 &&
           packet.pulse.value.sival_int==pid) {
            struct _client_info client;
            ping=ConnectClientInfo(packet.pulse.scoid,&client,0)==0 && client.pid==pid;
        }
        Offer *m=&packet.offer;
        int64_t received=live_us();
        int valid=sender && info.srcmsglen==sizeof *m && info.msglen==sizeof *m &&
            valid_offer(cfg,m,sizeof *m,1,live_pid==pid?live_seq:0,
                        live_pid==pid?live_accepted:0,received);
        int trip=0,expired=0,reply=-1;
        pthread_mutex_lock(&g_act_mx);
        int64_t now=live_us();
        if(pid!=g_child || !pid || retired==pid) {
            pthread_mutex_unlock(&g_act_mx);
            if(id>0)MsgError(id,EPERM);
            continue;
        }
        if(live_pid!=pid){
            live_pid=pid; live_seq=0; live_accepted=live_progress=0;
            live_count=0;live_expiry=0;
        }
        if(live_expiry && now>=live_expiry-RESERVE && live_expiry-RESERVE<=live_progress+WD) {
            expired=1;
            withdraw_locked("LEASE_EXPIRED",now);
        }
        if(live_progress && now>=live_progress+WD) {
            trip=1; retired=pid; g_hb_armed=0; g_wd_trips++;
            if(g_t_inject>0 && g_t_detect<0)g_t_detect=now/1000.;
            withdraw_locked("WATCHDOG_PULSE_TIMEOUT",now);
        } else {
            if(ping) {
                live_progress=now;g_last_hb_ms=now/1000.;g_hb_armed=1;g_hb_pulses++;
            }
            if(sender) {
                if(valid && g_hb_armed && live_progress && now<m->valid_until-RESERVE) {
                    live_seq=m->seq;live_accepted=m->accepted;live_expiry=m->valid_until;
                    if(live_count<3)live_count++;
                    reply=live_count;
                    strcpy(g_act_state,reply==3?"RUN":"ESTOP");
                    strcpy(g_act_reason,reply==3?"VERIFIED_3_FRAMES":"REARMING");
                } else {
                    withdraw_locked("LEASE_DENIED",now);
                    reply=0;
                }
            }
        }
        pthread_mutex_unlock(&g_act_mx);
        if(id>0){
            if(reply<0)MsgError(id,EPERM);
            else if(MsgReply(id,reply,&now,sizeof now)<0) {
                set_actuator("ESTOP","REPLY_LOST");
                slog("EVT REPLY_LOST pid=%d errno=%d",pid,errno);
            }
        }
        if(trip) {
            kill(pid,SIGKILL);
            slog("EVT WATCHDOG_TIMEOUT pid=%d gap_us=%lld seq=%u detected_us=%lld",
                 pid,(long long)(now-live_progress),live_seq,(long long)now);
        } else if(expired) {
            slog("EVT LEASE_EXPIRED pid=%d stop_us=%lld",pid,(long long)now);
        }
    }
}
