"""Refute the negation of each requirement over exact mathematical domains."""
import z3 as z


def prove(name, assumptions, conclusion):
    s = z.Solver()
    s.set(timeout=15000)
    s.add(*assumptions)
    if s.check() != z.sat:
        raise RuntimeError(f'{name}: inconsistent or unconfirmed premises')
    s.add(z.Not(conclusion))
    status = s.check()
    if status != z.unsat:
        raise RuntimeError(f'{name}: {s.model() if status == z.sat else s.reason_unknown()}')
    print('PROVED', name)


def witness(name, *constraints):
    s = z.Solver()
    s.set(timeout=15000)
    s.add(*constraints)
    if s.check() != z.sat:
        raise RuntimeError(f'{name}: negative control failed')
    print('WITNESS', name)


# Integer guest microseconds, per held command. Stop means software withdrawal.
a,h,b,now,stop,halt = z.Ints('accept horizon pulse now stop halt')
end = a+h
geo = end-8000
wd = b+30000
due = z.If(wd<geo,wd,geo)
base = [a>0, h>8000, h<=60000, b>0, now>=a, now>=b, now<due]
prove('T1 earlier deadline',[*base],z.And(due<=geo,due<=wd,z.Or(due==geo,due==wd)))
prove('T2 modeled halt within horizon',
      base+[stop>=now,stop<=due+5000,halt>=stop,halt<=stop+3000],halt<=end)
later = z.Int('later_pulse')
prove('T3 heartbeat cannot extend geometric authority',
      base+[later>=now,later<due],z.If(later+30000<geo,later+30000,geo)<=geo)
# Explicit examples make it impossible to mistake the theorem for a physical bound.
example = [a==100000,h==34000,b==120000,now==120000]
witness('T2 equality possible',*base,*example,stop==due+5000,halt==stop+3000,halt==end)
witness('T2 extra microsecond breaks guarantee',*base,*example,
        stop==due+5001,halt==stop+3000,halt>end)
witness('T3 heartbeat only can outlive horizon',*base,*example,wd>end)

# A single serialized authority event. prior counts current consecutive approvals
# saturated at three. A boundary event first invalidates all earlier approvals.
n = z.Int('prior_count')
tick,good,bad,reset,owner,fresh,reply = z.Bools('idle valid invalid reset owner fresh reply')
inputs = [n>=0,n<=3,z.PbEq([(v,1) for v in (tick,good,bad,reset)],1)]
prior = z.If(fresh,n,0)
grant = z.And(good,owner,reply)
clear = z.Or(reset,z.And(owner,z.Or(bad,z.And(good,z.Not(reply)))))
count = z.If(clear,0,z.If(grant,z.If(prior<3,prior+1,3),prior))
prove('A1 reset and denial',inputs+[clear],count==0)
prove('A2 no rearm from fewer than two prior approvals',inputs+[prior<2],count<3)
prove('A3 no escalation without valid owner grant',inputs+[z.Not(grant)],count<=prior)
prove('A4 third approval reaches RUN',inputs+[prior==2,grant],count==3)
prove('A5 approval count invariant',inputs,z.And(count>=0,count<=3))
prove('A6 boundary cannot retain RUN',inputs+[z.Not(fresh)],count<3)
# Bit-vector model of the actual uint32_t successor check.
prev,seq = z.BitVecs('prev seq',32)
prove('A7 no sequence rollover grant',[seq!=0,seq==prev+1],z.UGT(seq,prev))
witness('A7 missing zero guard',prev==0xffffffff,seq==prev+1,seq==0)

# Segment distance decomposes into axial and perpendicular squared distances.
# x,z are relative to (-11,0,10) mm. The unit axis is (-4/5,0,3/5).
x,y,v,u,lo,hi,p,r2 = z.Reals('x y z position low high projected perpendicular_squared')
prove('G1 orthogonal decomposition',[],
      (x+4*u/5)**2+y*y+(v-3*u/5)**2 ==
      ((-4*x+3*v)/5-u)**2+((3*x+4*v)/5)**2+y*y)
clamped = z.If(p<lo,lo,z.If(p>hi,hi,p))
segment = [lo<=u,u<=hi,r2>=0]
prove('G2 segment lower bound',segment,
      (p-u)**2+r2 >= (p-clamped)**2+r2)
# Micrometers. Reverse triangle inequality supplies the perturbation premise.
nominal,actual,error = z.Reals('nominal_distance actual_distance total_error')
prove('G3 robust static clearance',
      [nominal>=6010,error>=0,error<=10,actual>=nominal-error],actual-4000>=2000)
witness('G3 excess displacement can violate margin',
        nominal==6010,error==11,actual==nominal-error,actual-4000<2000)

# Constructed paired protocol, same constant from acceptance at both poses.
# An earlier independent input clamp would prevent the far objective as well.
timeout = z.Real('constant_authority_us')
prove('P1 no single fixed age meets both objectives',
      [timeout>=0],z.Not(z.And(timeout+8000<=34000,timeout>40000)))
prove('P2 pose-specific budgets meet scheduled objectives',[],
      z.And(z.RealVal(34000)-8000<=26000,z.RealVal(60000)-8000>40000))
