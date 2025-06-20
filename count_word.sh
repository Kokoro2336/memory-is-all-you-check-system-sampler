#/bin/bash
# 用来数一数写了多少行代码了

echo "Counting lines of C/C++ code in the project..."
find ./static/include ./static/src ./static/irtest ./static/main.cpp  -name "*.cpp" -o -name "*.h" -o -name "*.c"  | xargs wc -l

echo "Counting lines of Python code in the project..."
find static/test/juliet-test/changes/*.py static/test/juliet-test/*.py | xargs wc -l