#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void test0() {
    int i;
    int data = 2;
    int* buffer = (int*)malloc(10 * sizeof(int));
    if (buffer == NULL) {
        exit(-1);
    }
    /* initialize buffer */
    for (i = 0; i < 10; i++) {
        buffer[i] = 0;
    }
    /* FIX: Properly validate the array index and prevent a buffer overflow */
    if (data >= 0 && data < (10)) {
        buffer[data] = 1;
        /* Print the array values */
        for (i = 0; i < 10; i++) {
            printf("1");
        }
    } else {
        printf("ERROR: Array index is out-of-bounds\n");
    }
    free(buffer);
}

// 产生八条符号执行路径
void make_path() {
    int n;
    scanf("%d", &n);
    if (n > 0) {
        printf("Path exists\n");
    }
    if (n > 1) {
        printf("Path exists\n");
    }
    if (n > 2) {
        printf("Path exists\n");
    }
}

void test0_5() {
    int i;
    int data = 2;
    int* buffer = (int*)malloc(10 * sizeof(int));
    if (buffer == NULL) {
        exit(-1);
    }
    make_path();
    /* initialize buffer */
    for (i = 0; i < 10; i++) {
        buffer[i] = 0;
    }
    /* FIX: Properly validate the array index and prevent a buffer overflow */
    if (data >= 0 && data < (10)) {
        buffer[data] = 1;
        /* Print the array values */
        for (i = 0; i < 10; i++) {
            printf("1");
        }
    } else {
        printf("ERROR: Array index is out-of-bounds\n");
    }
    free(buffer);
}

int main() {
    test0_5();
    test0();
}