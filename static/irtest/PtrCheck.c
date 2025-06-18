#include <stdio.h>
#include <stdlib.h>

int main() {
    int* a = (int*)malloc(sizeof(int) * 2);
    if (a) {
        free(a);
    } else {
        printf("Memory allocation failed\n");
    }
    int* b = NULL;
    int* c;
}