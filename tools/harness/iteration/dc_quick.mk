# Add a private precompiled header for the fixed beginning of the first unit.
prefix := $(CURDIR)/dc_prefix.hpp
prefix_flags := $(filter-out -O2,$(CXXFLAGS)) -O0 $(GENERATED_WARNING_FLAGS) $(CPPFLAGS)

.PHONY: warm
warm:
	sed '/^#include "HarnessSceneComponent.hpp"/,$$d' generated/GeneratedRuntimeHarnessSceneComponentDeserializer.cpp > $(prefix)
	grep -q 'runtime/finally.hpp' $(prefix)
	kos-c++ $(prefix_flags) -c -x c++-header -MMD -MF prefix.d $(prefix) -o $(prefix).gch
	! grep -E 'generated/(HarnessSceneComponent|HarnessState)\.(cpp|hpp)' prefix.d

gameplay: CXXFLAGS += -include $(prefix) -Werror=invalid-pch -H
