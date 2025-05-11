#include <stdlib.h>

// 简单固定次数 for 循环
int test_for_fixed() {
    int sum = 0;
    for (int i = 0; i < 10; ++i) {
        sum += i;
    }
    return sum;  // 期望 0+1+…+9 = 45
}

// 参数化 for 循环（符号执行时 n 可任意）
int test_for_symbolic(int n) {
    int sum = 0;
    for (int i = 0; i < n; ++i) {
        sum += i;
    }
    return sum;
}

// 简单固定次数 while 循环
int test_while_fixed() {
    int i = 0;
    int prod = 1;
    while (i < 5) {
        prod *= (i + 1);
        ++i;
    }
    return prod;  // 1*2*3*4*5 = 120
}

// 参数化 while 循环（符号执行时 n 可任意）
int test_while_symbolic(int n) {
    int i = 0;
    int cnt = 0;
    while (i < n) {
        ++cnt;
        i += 2;
    }
    return cnt;
}

// 嵌套循环
void test_nested(int a[3][2]) {
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 2; ++j) {
            a[i][j] = i * j;
        }
    }
}

int main() {
    int a[3][2] = {{0}};
    int r1 = test_for_fixed();
    int r2 = test_for_symbolic(7);
    int r3 = test_while_fixed();
    int r4 = test_while_symbolic(8);
    test_nested(a);
    // 防止优化掉
    return r1 + r2 + r3 + r4 + a[2][1];
}