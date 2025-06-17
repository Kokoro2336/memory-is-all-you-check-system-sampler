#include <stdio.h>
#include <stdlib.h>

int compare(int a, int b) {
    return a == b;
}

int main() {
    int a = 0;
    int b = 5;
    while (compare(a, b) != 0) {
        a++;
    }
    return 0;
}