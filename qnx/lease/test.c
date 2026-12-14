#include <stdio.h>
#include <assert.h>
#include <stdlib.h>
#include "geometry.h"
int main(void) {
    Config cfg={REPLAY,HEART,2,0};
    Offer m={.kind=COMMAND,.version=1,.seq=4,.phase=6,.accepted=100000};
    memcpy(m.joints,replay[3],sizeof(m.joints));
    center_xyz(center_at(cfg,6),m.center);
    int h=horizon(cfg,&m,.01);
    printf("Replay horizon %d us, revoke at %d us\n",h,h-RESERVE);
    m.valid_until=m.accepted+h;
    assert(h>RESERVE && valid_offer(cfg,&m,sizeof m,1,3,99000,100010));
    assert(!valid_offer(cfg,&m,sizeof m,0,3,99000,100010));
    assert(!valid_offer(cfg,&m,sizeof m,1,4,99000,100010));
    assert(!valid_offer(cfg,&m,sizeof m,1,3,99000,m.valid_until-RESERVE));
    for(size_t i=0;i<sizeof m;i++)assert(!valid_offer(cfg,&m,i,1,3,99000,100010));
    for(int i=0;i<3;i++){
        Offer x=m;x.center[i]+=.1;assert(!horizon(cfg,&x,.01));
        x=m;x.joints[i]=NAN;assert(!horizon(cfg,&x,.01));
    }
    for(int p=0;p<2;p++)for(int rate=1;rate<=2;rate++)for(int k=0;k<100;k++) {
        Config c={REPLAY,p,rate,0};Offer x=m;x.phase=k;
        center_xyz(center_at(c,k),x.center);
        assert(horizon(c,&x,.1)<=horizon(c,&x,.01));
    }
    srand(20261215);
    for(int i=0;i<50000;i++){
        Offer x=m;
        unsigned char *b=(unsigned char*)&x;
        b[rand()%sizeof x]^=1u<<(rand()%8);
        int ok=valid_offer(cfg,&x,sizeof x,1,3,99000,100010);
        if(ok)assert(x.valid_until==x.accepted+horizon(cfg,&x,.01));
    }
    puts("PASS 50000 one-bit mutations, truncation, identity, phase and uncertainty checks");
}
