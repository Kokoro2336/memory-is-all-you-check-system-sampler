#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void test() {
    int* ptr = (int*)malloc(sizeof(int) * 10);
    int* ptr2 = (int*)malloc(sizeof(int) * 5);
    ptr[5] = 1;

    memcpy(ptr + 5, ptr2, sizeof(int) * 5);
}

int main() {
    int* a = (int*)malloc(sizeof(int) * 2);
    if (a) {
        free(a);
    } else {
        printf("Memory allocation failed\n");
    }
    int* b = NULL;
    int* c;
    *b = 1;
    *c = 2;
}