#include "stdio.h"

int test0(int a) {
    int b;
    switch (a) {
        case 0:
            b = 1;
            break;
        case 1:
            b = 2;
            break;
        case 2:
            b = 3;
            break;
        default:
            b = 4;
            break;
    }
    return b;
}

int test1(int a) {
    int b;
    switch (a) {
        case 0:
        case 1:
        case 2:
            b = 3;
            break;
        case 3:
            b = 4;
            break;
        default:
            b = 5;
            break;
    }
    return b;
}

int main() {
    int a = 0;
    int result = test0(a);
    a = 1;
    result = test0(1);
    a = 2;
    result = test0(2);
    a = 3;
    result = test0(3);
    a = 4;
    result = test0(4);
    return 0;
}