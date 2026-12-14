/* A single policy registry for the controller and its independent authority
 * process. Units are mm and integer microseconds on CLOCK_MONOTONIC. */
#include <stdint.h>
#include <math.h>
#include <string.h>
#include "data.h"
enum { HEART, LINEAR };
enum { REPLAY, SPHERE, CAPSULE };
enum { COMMAND=1, PING, FAULT };
enum { WD=30000, REACTION=5000, BRAKE=3000, RESERVE=REACTION+BRAKE };
typedef struct { int policy, provider, rate, fixed; } Config;
typedef struct {
    uint32_t kind, version, seq, phase;
    int64_t accepted, valid_until;
    double joints[3], center[3];
} Offer;

static double shift(double v) { return cbrt(750*v/M_PI)-cbrt(750*75/M_PI); }
static double center_at(Config cfg, unsigned phase) {
    return cfg.provider==HEART ? shift(volume[phase]) : 1.0-.015*phase;
}
static double clip(double a, double lo, double hi) { return fmax(lo,fmin(a,hi)); }
static void center_xyz(double u,double *c) {
    c[0]=-11-.8*u; c[1]=0; c[2]=10+.6*u;
}
static double segment_gap(const double *tip,double lo,double hi) {
    double c[3], u=-.8*(tip[0]+11)+.6*(tip[2]-10);
    center_xyz(clip(u,lo,hi),c);
    return hypot(hypot(tip[0]-c[0],tip[1]),tip[2]-c[2]);
}
/* Independent forward reconstruction from the transmitted joints. */
static int horizon(Config cfg, const Offer *m, double uncertainty) {
    if (cfg.provider<HEART || cfg.provider>LINEAR || cfg.rate<1 || cfg.rate>2 ||
        cfg.policy<REPLAY || cfg.policy>CAPSULE || m->phase>=100 ||
        !isfinite(uncertainty) || uncertainty<.01 || uncertainty>1 ||
        (cfg.provider==LINEAR && cfg.policy!=REPLAY)) return 0;
    double u=center_at(cfg,m->phase), center[3];
    center_xyz(u,center);
    for(int i=0;i<3;i++)
        if(!isfinite(m->joints[i]) || !isfinite(m->center[i]) ||
           fabs(m->center[i]-center[i])>1e-6) return 0;
    double a=m->joints[0], b=m->joints[1], ins=m->joints[2], deg=hypot(a,b);
    if(deg>78 || ins < -14 || ins>22) return 0;
    double theta=deg*M_PI/180, tip[3]={0,0,6-ins};
    if(theta>=1e-6) {
        double rho=52*pow(sin(theta/2),2)/theta+ins*sin(theta);
        tip[0]=rho*a/deg; tip[1]=rho*b/deg;
        tip[2]=32-26*sin(theta)/theta-ins*cos(theta);
    }
    if(cfg.policy==SPHERE && segment_gap(tip,u,u)<11.70) return 0;
    if(cfg.policy==CAPSULE && segment_gap(tip,-2.976,2.717)<6.10) return 0;
    double lo=u, hi=u;
    for(int ms=1;ms<=60;ms++) {
        if(cfg.provider==HEART) {
            int j=ms*cfg.rate, k=(m->phase+j/10)%100;
            double v=volume[k]+(volume[(k+1)%100]-volume[k])*(j%10)/10.;
            lo=fmin(lo,shift(v)); hi=fmax(hi,shift(v));
        } else {
            /* All future paths on the axis with speed <= 40 mm/s per rate. */
            lo=u-.040*cfg.rate*ms; hi=u+.040*cfg.rate*ms;
        }
        if(!(segment_gap(tip,lo,hi)>=6+uncertainty+.000001)) return (ms-1)*1000;
    }
    return 60000;
}
static inline int valid_offer(Config cfg, const Offer *m, size_t bytes, int owner,
                       uint32_t previous, int64_t prior, int64_t now) {
    if(!owner || bytes!=sizeof(*m) || m->kind!=COMMAND || m->version!=1 ||
       !m->seq || m->seq!=previous+1 || m->accepted<=prior ||
       m->accepted>now || m->accepted<now-60000 || now>INT64_MAX-60000) return 0;
    int h=horizon(cfg,m,.01);
    return h>RESERVE && m->valid_until==m->accepted+h && now<m->valid_until-RESERVE;
}
