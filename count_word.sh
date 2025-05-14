#/bin/bash
# 用来数一数写了多少行代码了

find ./static ./utils -name "*.cpp" -o -name "*.h" -o -name "*.c"| xargs wc -l