#include <stdlib.h>

int main() {
    int a = 1;
    int* p = &a;
    p = NULL;
    int b = *p;
    int c = *(int*)a;
    return 0;
}