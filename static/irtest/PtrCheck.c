#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void test0() {
    int* ptr = (int*)malloc(sizeof(int) * 2);
    if (ptr) {
        free(ptr);
    } else {
        printf("Memory allocation failed\n");
    }
    // error
    free(ptr);
}

void test1() {
    int* ptr = (int*)malloc(sizeof(int) * 2);
    if (!ptr) {
        free(ptr);
    }
    free(ptr);
}

void test1_5(int* ptr) {
    if (!ptr) {
        // error
        free(ptr);
    }
}

void test1_6(int* ptr) {
    if (ptr) {
        free(ptr);
    }
}

void test2() {
    int a = scanf("%d", NULL);
    switch (a) {
        case 0:
            printf("scanf failed\n");
            break;
        case 1:
            printf("scanf succeeded\n");
            break;
        case 2:
            printf("scanf read two values\n");
        default:
            printf("Unexpected scanf return value: %d\n", a);
    }

    int b;
}

int main() {
    // test0();
    // test1();
    int* a = (int*)malloc(sizeof(int) * 2);
    test1_5(a);
    a = NULL;
    test1_5(a);
    int* b = (int*)malloc(sizeof(int) * 2);
    b = 0;
    test1_6(b);
    // error
    free(b);
    test2();
    return 0;
}