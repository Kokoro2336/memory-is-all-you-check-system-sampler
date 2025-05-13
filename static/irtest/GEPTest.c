// GEP (GetElementPtr) Instruction Test
// This file tests various forms of GEP instructions

#include <stdio.h>
#include <stdlib.h>

// 测试结构体定义
typedef struct {
    int x;
    int y;
    char z;
} SimpleStruct;

typedef struct {
    int a;
    SimpleStruct nested;
    int c[3];
} NestedStruct;

// 基本数组索引测试
void test_basic_array_gep() {
    int array[5];

    array[0] = 1;
    array[1] = 2;
    array[2] = 3;
    array[3] = 4;
    array[4] = 5;

    // error
    array[5] = 6;  // 越界访问
}

void test_basic_call_array_gep(int array[5]) {
    array[0] = 1;
    array[2] = 1;
    int x = array[3];
    // error
    int y = array[4];  // 未初始化
}

int test_array_gep() {
    // 测试基本数组的GEP
    test_basic_array_gep();
    int test_array[5];
    test_array[3] = 2;
    test_array[0] = 1;
    // test_array[4] = 3;
    test_basic_call_array_gep(test_array);
    int x = test_array[2];  // should not error
    // 在循环情况下的测试
    int array[9];
    int sum = 0;

    for (int i = 0; i < 9; i++) {
        array[i] = i * 2;
    }

    // 通过索引访问（GEP）
    for (int i = 0; i < 10; i++) {
        // error (i = 9)
        sum += array[i];
    }

    return sum;  // 应该等于90 (0+2+4+...+18)
}

// 多维数组测试

void test_basic_multidim_array_gep() {
    int matrix[1][2];

    matrix[0][0] = 1;
    matrix[0][1] = 2;

    // error
    matrix[1][0] = 3;  // 越界访问
}

void test_basic_call_multidim_array_gep(int matrix[1][3]) {
    matrix[0][0] = 1;
    int x = matrix[0][1];
    // error
    int y = matrix[0][2];  // 未初始化
    matrix[1][0] = 3;      // 越界访问
}

int test_multidim_array_gep() {
    test_basic_multidim_array_gep();

    int matrix_test[1][3];
    matrix_test[0][1] = 2;
    test_basic_call_multidim_array_gep(matrix_test);

    // 循环情况下的测试
    int matrix[3][4];
    int sum = 0;

    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 4; j++) {
            matrix[i][j] = i + j;
        }
    }

    // 2D数组的GEP访问
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 4; j++) {
            sum += matrix[i][j];
            if (j == 3) {
                // error
                int x = matrix[i][j + 1];  // 越界访问
            }
        }
    }
    return sum;  // 应该等于30
}

// 结构体字段访问测试
int test_struct_gep() {
    SimpleStruct s;
    s.x = 10;
    s.y = 20;
    s.z = 'A';

    // 结构体字段的GEP访问
    int result = s.x + s.y + s.z;
    return result;  // 10 + 20 + 65 = 95
}

// 嵌套结构体测试
int test_nested_struct_gep() {
    NestedStruct ns;
    ns.nested.x = 10;
    ns.nested.y = 15;
    ns.nested.z = 'B';

    for (int i = 0; i < 3; i++) {
        ns.c[i] = i;
    }

    // 嵌套结构体字段访问的多个GEP操作
    // error
    int a = ns.a;
    int result =
        ns.nested.x + ns.nested.y + ns.nested.z + (ns.c[0] + ns.c[1] + ns.c[2]);
    return result;  // 5 + 10 + 15 + 66 + (0 + 3 + 6) = 105
}

// 指针GEP测试
int test_pointer_gep() {
    int* ptr = (int*)malloc(5 * sizeof(int));
    int sum = 0;

    for (int i = 0; i < 5; i++) {
        ptr[i] = i * 3;  // 使用数组下标（GEP）
    }

    // 使用指针算术（GEP）
    for (int i = 0; i < 6; i++) {
        // error (i = 5)
        sum += *(ptr + i);
    }

    free(ptr);
    return sum;  // 0 + 3 + 6 + 9 + 12 = 30
}

// 结构体数组测试
int test_struct_array_gep() {
    SimpleStruct arr[3];

    for (int i = 0; i < 3; i++) {
        arr[i].x = i * 5;
        arr[i].y = i * 2;
        arr[i].z = 'A' + i;
    }

    // 结构体数组的GEP访问
    int sum = 0;
    for (int i = 0; i < 3; i++) {
        sum += arr[i].x + arr[i].y + arr[i].z;
    }

    return sum;  // (0+0+65) + (5+2+66) + (10+5+67) = 220
}

// 通过结构体指针访问
int test_struct_pointer_gep() {
    SimpleStruct* ptr = (SimpleStruct*)malloc(sizeof(SimpleStruct));

    ptr->x = 42;
    ptr->y = 13;
    ptr->z = 'Z';

    // 通过指针的GEP访问
    int result = ptr->x + ptr->y + ptr->z;

    free(ptr);
    // error
    free(ptr);
    return result;  // 42 + 13 + 90 = 145
}

// 使用可变长度数组（VLA）
int test_vla_gep(int size) {
    int vla[size];
    int sum = 0;

    for (int i = 0; i < size; i++) {
        vla[i] = i;
    }

    // VLA的GEP访问
    for (int i = 0; i < size + 1; i++) {
        // error i = size
        sum += vla[i];
    }

    return sum;
}

int main() {
    // 调用所有测试函数
    int r1 = test_array_gep();
    int r2 = test_multidim_array_gep();
    int r3 = test_struct_gep();
    int r4 = test_nested_struct_gep();
    int r5 = test_pointer_gep();
    int r6 = test_struct_array_gep();
    int r7 = test_struct_pointer_gep();
    int r8 = test_vla_gep(5);  // 0+1+2+3+4 = 10

    // 防止编译器优化掉
    printf("GEP测试结果: %d\n", r1 + r2 + r3 + r4 + r5 + r6 + r7 + r8);
    return r1 + r2 + r3 + r4 + r5 + r6 + r7 + r8;
}