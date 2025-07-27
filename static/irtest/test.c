#include <stdlib.h>

// 测试ir分析中为函数添加初始值的功能
void test1(int* a, int b, int c) {
    if (a != NULL) {
        *a = b;  // not report error
    }
    *a = b;  // not report error
    if (c > 0) {
        a[c] = b;  // report error : may out of bounds
    }
    if (c < 0) {
        a[b] = c;  // report error : may out of bounds
    }
    if (b == 0) {
        a[b] = c;  // not report error
    }
}

struct S {
    int a;
    int b;
};

void test_struct(struct S* s, int c) {
    s->a = c;  // not report error
    if (c > 0) {
        s->b = c;
    }
    if (c < 0) {
        s->b = c;
    }
    if (c == 0) {
        s->b = c;  // not report error
    }
}

void test_array(int a[10], int b) {
    if (b > 0) {
        a[b] = b;  // report error : may out of bounds
    }
    if (b < 9 && b >= 0) {
        a[b] = b;  // not report error
    }
}
