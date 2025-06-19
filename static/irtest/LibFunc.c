#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void testMalloc1() {
    void* x = malloc(12);
    free(x);
    //error
    free(x);
}

void free_(void* x) {
    free(x);
}

void testMalloc2(int n) {
    void* x;
    for (int i = 0; i < n; i++) {
        x = malloc(12);
        free_(x);
    }
    //error
    free_(x);
}

void testScanf() {
    int n;
    struct a {
        int x;
        int y;
    } a;
    int b[4];

    scanf("%d %d %d %d %d", &n, &a.x, &a.y, &b[0], (b + 1));

    int n_ = n;
    int a_x_ = a.x;
    int a_y_ = a.y;
    int b0 = b[0];
    int b1 = b[1];
    //error
    int b2 = b[2];
}

void testCalloc() {
    int* x = (int*)calloc(4, sizeof(int));
    x[0] = 1;
    x[1] = 2;
    x[3] = 5;
    // error
    x[4] = 0;
    // error
    free(x + 1);
}

void testRealloc() {
    int* x = (int*)malloc(4 * sizeof(int));
    int* z = (int*)realloc(x, 5 * sizeof(int));
    // error
    free(x);
    z[4] = 1;
    //error
    z[5] = 1;
}

void testMemcpy() {
    int* x = (int*)malloc(3 * sizeof(int));
    x[0] = 0;
    x[1] = 1;
    x[2] = 2;
    // error
    x[3] = 3;
    int* y = (int*)malloc(4 * sizeof(int));
    memcpy(y, x, 3 * sizeof(int));
    int y_ = y[1];
    y_ = y[0];
    // error
    y_ = y[3];
    // error
    memcpy(y, x, 4 * sizeof(int));
}

void testMemcpy2() {
    int* x = (int*)malloc(10 * sizeof(int));
    int* y = (int*)malloc(10 * sizeof(int));
    // error
    memcpy(x, y, 11 * sizeof(int));
    // error
    memcpy(x + 7, y + 1, 4 * sizeof(int));
    // safe
    memcpy(x + 6, y + 6, 3 * sizeof(int));
}

int main() {
    testMalloc1();
    testMalloc2(5);
    testScanf();
    testCalloc();
    testRealloc();
    testMemcpy();
    testMemcpy2();
}
