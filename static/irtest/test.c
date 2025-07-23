#include <stdlib.h>

void test1_1(int* p, int a) {
    // may error
    p[1] = a;
}
void test1_0(int* p, int a) {
    *p = a;
    test1_1(p, a);
}
void test2_1(int* p, int a) {
    p[0] = a;
}

void test2_0(int* p, int a) {
    *p = a;
    test2_1(p, a);
}
