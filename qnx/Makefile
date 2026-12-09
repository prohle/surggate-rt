# SurgGate-RT Dual-Target Makefile (QNX 8.0 qcc + Linux gcc from exact same C source)
ARCH ?= x86_64
QCC  ?= qcc
VARIANT := gcc_nto$(ARCH)

.PHONY: all qnx linux clean

all: qnx linux

qnx:
	mkdir -p build/qnx_$(ARCH)
	$(QCC) -V$(VARIANT) -O2 -Wall -Wextra -o build/qnx_$(ARCH)/surggate_rt src/surggate_rt.c -V$(VARIANT) -lsocket -lm

linux:
	mkdir -p build/linux
	gcc -O2 -Wall -Wextra -o build/linux/surggate_rt_linux src/surggate_rt.c -lpthread -lm

clean:
	rm -rf build
