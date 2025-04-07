LLVM_CONFIG ?= llvm-config

ifndef VERBOSE
QUIET := @
endif

SRC_DIR ?= $(PWD)/src
OBJS_DIR ?= $(PWD)/build
SOURCES := $(wildcard $(SRC_DIR)/*.cpp)
OBJS := $(patsubst $(SRC_DIR)/%.cpp,$(OBJS_DIR)/%.o,$(SOURCES))

LDFLAGS += $(shell $(LLVM_CONFIG) --ldflags)
COMMON_FLAGS = -Wall -Wextra -lz3 -g
CXXFLAGS += $(COMMON_FLAGS) $(shell $(LLVM_CONFIG) --cxxflags)
CPPFLAGS += $(shell $(LLVM_CONFIG) --cppflags) -I$(SRC_DIR)

MAIN = main

default: $(MAIN)

$(OBJS_DIR)/%.o: $(SRC_DIR)/%.cpp
	@echo "CXX $@"
	$(QUIET)$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(MAIN): $(OBJS)
	@echo "LD $@"
	$(QUIET)$(CXX) -o $@ $(CXXFLAGS) $(LDFLAGS) $(OBJS) `$(LLVM_CONFIG) --libs bitreader core support irreader`

clean:
	@echo "CLEAN"
	$(QUIET)rm -f $(MAIN) $(OBJS)