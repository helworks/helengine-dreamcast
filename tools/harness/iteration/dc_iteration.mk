# Preserve the final generated-extra inventory while compiling the engine separately.
override GENERATED_UNITY_SOURCE := $(CURDIR)/dc_engine.cpp
override GENERATED_UNITY_INCLUDES := $(shell tr -d '\r' < generated/helengine_core_unity.cpp | sed -n 's/^#include "\(.*\.cpp\)".*/\1/p')
include Makefile

CXXFLAGS += -pipe -g0
CFLAGS += -pipe -g0
GAME := out/gameplay.o
comma := ,

.PHONY: fixed gameplay
fixed: $(OBJECTS)
	@printf '%s\n' $(OBJECTS) > out/objects.txt

gameplay:
	@echo '[CXX] dc_gameplay.cpp'
	@awk '{print $$1}' /proc/uptime > phases
	kos-c++ $(filter-out -O2,$(CXXFLAGS)) -O0 $(GENERATED_WARNING_FLAGS) $(CPPFLAGS) \
	    -c dc_gameplay.cpp -o $(GAME)
	@awk '{print $$1}' /proc/uptime >> phases
	@echo '[LD] helengine_dc.elf'
	kos-c++ -g $(if $(filter 1,$(DEBUG_PRODUCTS)),-Wl$(comma)-Map$(comma)$(MAP)) -o $(ELF) $(OBJECTS) $(GAME)
	@awk '{print $$1}' /proc/uptime >> phases
	sh-elf-objcopy --strip-debug $(ELF) out/helengine_dc.runtime.elf
	@awk '{print $$1}' /proc/uptime >> phases
