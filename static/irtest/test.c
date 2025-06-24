#include <stdlib.h>

void memory_leak() {
    // 模拟内存泄漏
    int* leak = (int*)malloc(sizeof(int) * 100);
    // 忘记释放内存
}

int main(int argc, char* argv[]) {
    // 调用内存泄漏函数
    memory_leak();
    // 这里可以添加更多代码来模拟其他内存操作
    // 例如，分配内存、释放内存等

    // 注意：在实际应用中，应该使用智能指针或RAII来管理内存，
    // 以避免内存泄漏。
    return 0;
}