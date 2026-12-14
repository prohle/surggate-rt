/* Every live TCP offer passes through the same geometric horizon checker
 * as the archived joint benchmark. A device suffix encodes phase 00..99. */
static Offer live_offer;
static int64_t live_grant;
static int live_failure(const char *site, int line, int err) {
    fprintf(stderr,"EVT CONTROLLER_FAILURE site=%s line=%d errno_snapshot=%d\n",site,line,err);
    return 2;
}
static int64_t live_clock(void) {
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts)) {perror("controller clock");exit(73);}
    return (int64_t)ts.tv_sec*1000000+ts.tv_nsec/1000;
}
static int submit_live(const uint8_t *buf,const double joints[3],const double center[3]) {
    if(memcmp(buf+14,"SG_NAGHAVI:",11) || buf[25]<'0'||buf[25]>'9'||
       buf[26]<'0'||buf[26]>'9'||memcmp(buf+27,"\0\0\0\0\0\0",7))return 0;
    Offer next={.kind=COMMAND,.version=1,.seq=live_offer.seq+1,
                .phase=10*(buf[25]-'0')+(buf[26]-'0')};
    memcpy(next.joints,joints,sizeof next.joints);
    memcpy(next.center,center,sizeof next.center);
    int h=horizon((Config){REPLAY,HEART,2,0},&next,.01);
    if(h<=RESERVE || g_wd_coid<0)return 0;
    /* A fresh progress pulse is still required. Offers cannot refresh it. */
    if(MsgSendPulse(g_wd_coid,62,PULSE_CODE_HEARTBEAT,(int)getpid())) {
        perror("lease heartbeat"); exit(77);
    }
    g_pulses_sent++;
    next.accepted=live_clock();next.valid_until=next.accepted+h;
    int count=MsgSend(g_wd_coid,&next,sizeof next,&live_grant,sizeof live_grant);
    if(count<0){perror("lease MsgSend");exit(74);}
    if(count>0)live_offer=next;
    if(live_clock()>=next.valid_until-RESERVE)return 0;
    return count;
}
