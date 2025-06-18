#include <string.h>
#include "stdio.h"
#include "stdlib.h"

#define TEST_STR "HeapOverFlow.c"

void test0() {
    int* x = (int*)malloc(sizeof(int) * 2);
    x[1] = 1;
    free(x);
}

void test1() {
    int* x = (int*)malloc(sizeof(int) * 2);
    // error
    x[2] = 1;
    free(x);
}

void test2() {
    // 二维数组
    int x[2][2];
    x[1][1] = 1;
    // error
    x[2][2] = 1;
}

void test3() {
    // 二维数组
    int** x = (int**)malloc(sizeof(int*) * 2);
    for (int i = 0; i < 2; i++) {
        x[i] = (int*)malloc(sizeof(int) * 2);
    }
    x[0][1] = 1;
    x[1][1] = 1;
    // error
    x[2][2] = 1;
    for (int i = 0; i < 2; i++) {
        free(x[i]);
    }
    free(x);
}

void test4() {
    int n = 3;
    int* x = (int*)malloc(sizeof(int) * n);
    // error
    x[n + 1] = 1;
    free(x);
}

void test5() {
    int n = 4;
    int* x = (int*)malloc(sizeof(int) * n);

    // error
    for (int i = 0; i <= n; i++) {
        x[i] = i;
    }
    free(x);
}

// in branch
void test6() {
    int n = 4;
    int b = 1;
    int* x = (int*)malloc(sizeof(int) * n);
    if (n > b) {
        // error
        x[n + 1] = 1;
    } else {
        x[0] = 1;
    }
    free(x);
}

void test7() {
    int n = 4;
    int b = 1;
    int* x = (int*)malloc(sizeof(int) * n);
    int t = 0;
    if (n > b) {
        // error
        t = n + 1;
    } else {
        t += 4;
    }
    x[t] = 1;
    free(x);
}

void test8() {
    int a[2] = {1, 1};
    int x;
    if (x != 2) {
        return;
    }
    a[x] = 1;
    int y = 10;
    if (y != 1) {
        return;
    }
    // should not error
    a[y] = 1;
}

void test9() {
    void* str = (void*)TEST_STR;
    char* charFirst = (char*)malloc(5 * sizeof(char));
    // error
    strcpy(charFirst, (char*)str);
}

int main() {
    test0();
    test1();
    test2();
    test3();
    test4();
    test5();
    test6();
    test7();
    test8();
    test9();
}