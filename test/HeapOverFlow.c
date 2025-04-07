#include "stdio.h"
#include "stdlib.h"

void test0() {
  int *x = (int *)malloc(sizeof(int) * 2);
  x[1] = 1;
  free(x);
}

void test1() {
  int *x = (int *)malloc(sizeof(int) * 2);
  // error
  x[2] = 1;
  free(x);
}

void test2() {
  // 二维数组
  int x[2][2];
  x[1][1] = 1;
  // error
  x[2][2] = 1;
}

void test3() {
  // 二维数组
  int **x = (int **)malloc(sizeof(int *) * 2);
  for (int i = 0; i < 2; i++) {
    x[i] = (int *)malloc(sizeof(int) * 2);
  }
  x[1][1] = 1;
  // error
  x[2][2] = 1;
  for (int i = 0; i < 2; i++) {
    free(x[i]);
  }
  free(x);
}

void test4() {
  int n = 3;
  int *x = (int *)malloc(sizeof(int) * n);
  // error
  x[n + 1] = 1;
  free(x);
}

void test5() {
  int n = 4;
  int *x = (int *)malloc(sizeof(int) * n);

  // error
  for (int i = 0; i <= n; i++) {
    x[i] = i;
  }
  free(x);
}

void (*testList[])() = {test0, test1, test2, test3, test4, test5};

int main() {
  for (unsigned long i = 0; i < sizeof(testList) / sizeof(testList[0]); i++) {
    printf("test %ld\n", i);
    testList[i]();
  }
  return 0;
}