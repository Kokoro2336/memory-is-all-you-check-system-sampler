// Test Global variables

#include <stdlib.h>
int a;
int b = 3;

int* ap;
int* bp = &b;

typedef struct {
    int a;
    int b;
    int c;
} S;

S s = {1, 2, 3};
S s0;

const char* string = "hello world";
const int array[] = {1, 2, 3, 4, 5};

void error() {
    int* x;
    // error
    free(x);
}

void test_() {
    if (a != 1) {
        error();
    }
}

void test0() {
    // should be ok
    int x = a;
    a = 1;
    // should be ok
    test_();
    a = 2;
    // error
    test_();

    if (b != 3) {
        error();
    }
    a = 0;
}

void test2_() {
    *ap = 1;
}
void test2() {
    ap = (int*)malloc(sizeof(int));
    // should be ok
    test2_();
    free(ap);
    // error
    test2_();
}

void test3() {
    if (*bp != 3) {
        error();
    }
    bp = &a;
    if (*bp != 0) {
        error();
    }
}

void test4() {
    char* str = (char*)malloc(20);
    char str2[20] = "hello world";
    // error
    str[21] = 'a';
}

int main() {
    test0();
    test2();
    test3();
    test4();
    return 0;
}