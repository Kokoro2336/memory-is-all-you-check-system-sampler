#include <stdio.h>
#include <stdlib.h>

int main() {
    int buffer[10] = {0};
    int data;
    scanf("%d", &data);
    if (data >= 0) {
        buffer[data] = 1;
        for (int i = 0; i < 10; i++) {
            int c = buffer[i];
        }
    }
    return 0;
}