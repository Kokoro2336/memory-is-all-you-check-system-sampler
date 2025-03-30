LLVM_CONFIG?=llvm-config

ifndef VERBOSE
QUIET:=@
endif

SRC_DIR?=$(PWD)
LDFLAGS+=$(shell $(LLVM_CONFIG) --ldflags)
COMMON_FLAGS=-Wall -Wextra
CXXFLAGS+=$(COMMON_FLAGS) $(shell $(LLVM_CONFIG) --cxxflags)
CPPFLAGS+=$(shell $(LLVM_CONFIG) --cppflags) -I$(SRC_DIR)

HELLO=InFunctionAnalysis
HELLO_OBJS=$(HELLO).o
default: $(HELLO)

%.o : $(SRC_DIR)/%.cpp
	@echo "CXX $@"
	$(QUIET)$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(HELLO): $(HELLO_OBJS)
	@echo "LD $@"
	$(QUIET)$(CXX) -o $@ $(CXXFLAGS) $(LDFLAGS) $^ `$(LLVM_CONFIG) --libs bitreader core support irreader`



clean:
	@echo "CLEAN"
	$(QUIET)rm -f $(HELLO) $(HELLO_OBJS)