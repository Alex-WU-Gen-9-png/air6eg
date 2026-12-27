# The default target contains only the probe and synthetic loopback.
CC ?= cc
PYTHON ?= python3
CFLAGS ?= -O2
WARN = -std=c11 -Wall -Wextra -Werror
DL_LIB ?= -ldl
HOST_LIB = $(shell pkg-config --variable=libdir opus 2>/dev/null)
ifeq ($(shell uname -s),Darwin)
HOST_OPUS ?= $(HOST_LIB)/libopus.0.dylib
else
HOST_OPUS ?= libopus.so.0
endif
.PHONY: all check live
all: .build/air6opus
.build/air6opus: bridge.c
	mkdir -p .build
	$(CC) $(CFLAGS) $(WARN) -DAIR6_LIVE=0 -DOPUS_LIBRARY='"$(HOST_OPUS)"' $< -o $@ $(DL_LIB)
check: .build/air6opus
	$< --probe
	OPUS_LIBRARY="$(HOST_OPUS)" $(PYTHON) loopcheck.py $<
# This builds a separate executable and never deploys or runs it.
live: .build/air6opus-live
.build/air6opus-live: bridge.c
	mkdir -p .build
	$(CC) $(CFLAGS) $(WARN) -DAIR6_LIVE=1 $< -o $@ $(DL_LIB)
