# SurgGate-RT Dual-Target Makefile (QNX 8.0 qcc + Linux gcc from exact same C sources)
ARCH ?= x86_64
QCC  ?= qcc
VARIANT := gcc_nto$(ARCH)

.PHONY: all qnx linux clean

all: qnx linux

qnx:
	mkdir -p build/qnx_$(ARCH)
	$(QCC) -V$(VARIANT) -O2 -Wall -Wextra -o build/qnx_$(ARCH)/surggate_rt src/surggate_rt.c -V$(VARIANT) -lsocket -lm
	$(QCC) -V$(VARIANT) -O2 -Wall -Wextra -o build/qnx_$(ARCH)/surggate_supervisor src/surggate_supervisor.c -V$(VARIANT) -lsocket -lm
	$(QCC) -V$(VARIANT) -O2 -Wall -Wextra -o build/qnx_$(ARCH)/rt_jitter_bench src/rt_jitter_bench.c -V$(VARIANT) -lm

linux:
	mkdir -p build/linux
	gcc -O2 -Wall -Wextra -o build/linux/surggate_rt_linux src/surggate_rt.c -lpthread -lm
	gcc -O2 -Wall -Wextra -o build/linux/surggate_supervisor_linux src/surggate_supervisor.c -lpthread
	gcc -O2 -Wall -Wextra -o build/linux/rt_jitter_bench_linux src/rt_jitter_bench.c -lpthread -lm

clean:
	rm -rf build
