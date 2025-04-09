LLVM_CONFIG ?= llvm-config

ifndef VERBOSE
QUIET := @
endif

SRC_DIR ?= $(PWD)/src
OBJS_DIR ?= $(PWD)/build

# 分别获取 src 目录和根目录中的 .cpp 文件
SRC_SOURCES := $(wildcard $(SRC_DIR)/*.cpp)
ROOT_SOURCES := $(wildcard $(PWD)/*.cpp)
SOURCES := $(SRC_SOURCES) $(ROOT_SOURCES)

# 分别生成目标文件，目标文件都放在 build 目录下，名字保持一致
SRC_OBJS := $(patsubst $(SRC_DIR)/%.cpp,$(OBJS_DIR)/%.o,$(SRC_SOURCES))
ROOT_OBJS := $(patsubst $(PWD)/%.cpp,$(OBJS_DIR)/%.o,$(ROOT_SOURCES))
OBJS := $(SRC_OBJS) $(ROOT_OBJS)

LDFLAGS += $(shell $(LLVM_CONFIG) --ldflags)
COMMON_FLAGS = -Wall -Wextra -lz3 -g
CXXFLAGS += $(COMMON_FLAGS) $(shell $(LLVM_CONFIG) --cxxflags)
CPPFLAGS += $(shell $(LLVM_CONFIG) --cppflags) -I$(SRC_DIR)

MAIN = main

default: $(MAIN)

# 编译 src 目录下的 .cpp 文件
$(OBJS_DIR)/%.o: $(SRC_DIR)/%.cpp
	@echo "CXX $@"
	$(QUIET)$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

# 编译根目录下的 .cpp 文件，例如 main.cpp
$(OBJS_DIR)/%.o: $(PWD)/%.cpp
	@echo "CXX $@"
	$(QUIET)$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(MAIN): $(OBJS)
	@echo "LD $@"
	$(QUIET)$(CXX) -o $@ $(CXXFLAGS) $(LDFLAGS) $(OBJS) `$(LLVM_CONFIG) --libs bitreader core support irreader`

clean:
	@echo "CLEAN"
	$(QUIET)rm -f $(MAIN) $(OBJS)