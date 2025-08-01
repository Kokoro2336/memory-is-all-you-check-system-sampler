#include <stdlib.h>
#include <string.h>

// 测试新的函数调用机制

// 测试函数参数里有指针
void hof_strcpy() {
    const char* src = "This string is too long";  // 23 chars + null
    // Allocate a buffer that is too small.
    char* dest = (char*)malloc(10);
    if (!dest)
        return;
    // ERROR: Heap Overflow. strcpy does not check buffer sizes and will write past the end of 'dest'.
    strcpy(dest, src);
    free(dest);
}

int main() {
    hof_strcpy();
}