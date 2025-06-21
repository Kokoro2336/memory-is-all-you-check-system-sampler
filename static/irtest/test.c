#include "stdio.h"

int main() {
    int a;
    scanf("%d", &a);

    int buf[4];
    if (a >= 0 && a < 4) {
        buf[a] = 1;
    } else {
        printf("ERROR: Array index is out-of-bounds\n");
    }
}