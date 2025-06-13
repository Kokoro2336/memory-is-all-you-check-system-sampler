#/bin/bash
# 用来数一数写了多少行代码了

find ./static/include ./static/src ./static/irtest ./static/main.cpp -name "*.cpp" -o -name "*.h" -o -name "*.c"| xargs wc -l