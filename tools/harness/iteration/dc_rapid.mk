# Experimental fixed includes alongside the standard (unsplit) gameplay TU.
prefix := $(CURDIR)/dc_fast.hpp
implicit := -fno-implicit-templates -fno-implicit-inline-templates
OBJECTS += out/templates.o
prefix_flags := $(filter-out -O2,$(CXXFLAGS)) -O0 $(GENERATED_WARNING_FLAGS) $(CPPFLAGS)

.PHONY: warm
warm:
	sed '/^#include "HarnessSceneComponent.hpp"/,$$d' generated/GeneratedRuntimeHarnessSceneComponentDeserializer.cpp > $(prefix)
	grep -q 'runtime/finally.hpp' $(prefix)
	grep -h '^#include ' generated/HarnessSceneComponent.hpp generated/HarnessSceneComponent.cpp generated/HarnessState.cpp | grep -v Harness >> $(prefix)
	kos-c++ $(prefix_flags) -include $(prefix) -c /slot/templates.cpp -o out/templates.o
	kos-c++ $(prefix_flags) $(implicit) -c -x c++-header -MMD -MF prefix.d $(prefix) -o $(prefix).gch
	! grep -E 'generated/(HarnessSceneComponent|HarnessState)\.(cpp|hpp)' prefix.d

gameplay: CXXFLAGS += $(implicit) -include $(prefix) -Werror=invalid-pch -H
