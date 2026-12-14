#include <time.h>
#define PROBE (_PULSE_CODE_MINAVAIL+6)
#define TICK (_PULSE_CODE_MINAVAIL+7)
static inline int64_t clock_us(void) {
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts))abort();
    return (int64_t)ts.tv_sec*1000000+ts.tv_nsec/1000;
}
int control(Config,int,int,const char*,int);
