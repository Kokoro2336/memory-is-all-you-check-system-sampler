#include <stdlib.h>
#include <string.h>

int main(int argc, char** argv) {
    char* s = argv[argc - 1];
    s[2] = 'a';
    return 0;
}