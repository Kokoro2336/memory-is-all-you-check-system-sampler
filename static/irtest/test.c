#include <stdlib.h>
#include <string.h>
typedef struct {
    char name[10];
    int id;
} User;

void hof_with_struct() {
    User* u = (User*)malloc(sizeof(User));
    if (!u)
        return;
    // ERROR: Heap Overflow. Writing 11 bytes (including null) into a 10-byte array.
    strcpy(u->name, "0123456789");
    free(u);
}

void hof_with_constraints(int val) {
    int* x = (int*)malloc(sizeof(int) * 10);
    if (!x)
        return;

    if (val < 7) {
        // error of down overflow
        x[val] = 1;
    }

    if (val > 0 && val < 8) {
        // safe
        x[val + 1] = 1;
    }

    if (val > 0 && val < 9) {
        // error of up overflow
        x[val + 2] = 1;
    }

    if (val > 0 && val < 7) {
        x[val * 3] = 1;  // error of up overflow
    }
}