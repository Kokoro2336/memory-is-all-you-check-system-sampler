#include <stdio.h>
#include <stdlib.h>

// 测试DoubleFree的各种检测情况
// alias DoubleFree DF

// case 0 : 正常的malloc和free
void test0() {
    int* x = (int*)malloc(sizeof(int));
    *x = 1;
    free(x);
}

// case 1 : 最简单的DF
void test1() {
    int* x = (int*)malloc(sizeof(int));
    *x = 1;
    free(x);
    // error
    free(x);
    // error Use After Free
    *x = 2;
}

// case 2 : 在分支中的DF
void test2() {
    int* x = (int*)malloc(sizeof(int));
    *x = 1;
    free(x);
    int n;
    scanf("%d", &n);
    if (n > 0) {
        // error
        free(x);
    }
    // error Use After Free
    *x = 2;
}

// case 3 : 在循环中的DF
void test3() {
    int* x = (int*)malloc(sizeof(int));
    int* y = (int*)malloc(sizeof(int));
    *y = 2;
    *x = 1;
    free(x);
    for (int i = 0; i < 1000; i++) {
        // error
        free(x);
    }
    free(y);
    // error Use After Free
    *x = 2;
    *y = 4;
}

// case 4 : 在函数中的DF

void _free(int* x) {
    free(x);
}
void test4() {
    int* x = (int*)malloc(sizeof(int));
    *x = 1;
    free(x);
    // error
    _free(x);
    *x = 4;
}

// case 5 : 经过赋值等操作后改变了指针再DF
void test5() {
    int* x = (int*)malloc(sizeof(int));
    *x = 1;
    int* y = x;
    free(x);
    // 打乱指针图
    int* z = (int*)malloc(sizeof(int));
    *z = 2;
    int* w = (int*)malloc(sizeof(int));
    *w = 3;
    x = z;
    z = w;
    w = y;
    // error
    free(y);
}

// case 6 : 经过了store load等操作后改变了指针再DF
void test6() {
    int* x = (int*)malloc(sizeof(int));
    *x = 1;
    int** y = &x;
    free(x);
    // 打乱指针图
    int* z = (int*)malloc(sizeof(int));
    *z = 2;
    int* w = (int*)malloc(sizeof(int));
    *w = 3;
    x = z;
    z = w;
    w = *y;
    free(*y);
    // error
    free(w);
    free(z);
}

void test7() {
    int n;
    scanf("%d", &n);
    int* x = (int*)malloc(sizeof(int) * n);
    free(x);
    // error
    free(x);
}

void test8() {
    int* x = (int*)malloc(sizeof(int) * 10);
    // error
    free(&x[1]);
    // error
    free(x + 1);
    // should be ok
    _free(x);
    // error
    _free(x);
}

// 测试列表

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

    return 0;
}