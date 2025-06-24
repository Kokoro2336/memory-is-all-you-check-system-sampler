#include <stdio.h>
#include <stdlib.h>

// --- Positive Test Cases (Code that SHOULD trigger an error) UAF-1: The simplest case of a use-after-free (write).
void uaf_simple_write() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    // ERROR: Use After Free. Writing to the pointer 'x' after it has been freed.
    *x = 100;
}

// UAF-2: Use-after-free inside a conditional branch.
void uaf_in_branch(int condition) {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    if (condition > 0) {
        // ERROR: Use After Free. 'x' is used after being freed in this path.
        *x = 1;
    }
}

// UAF-3: Use-after-free inside a loop.
void uaf_in_loop() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    for (int i = 0; i < 5; ++i) {
        // ERROR: Use After Free. 'x' is repeatedly used inside the loop after being freed.
        x[i] = i;  // This is also a heap overflow, but the root cause is UAF.
    }
}

// UAF-4: A helper function is used to perform the use-after-free.
void _uaf_helper_write(int* ptr) {
    // This function uses the pointer, unaware it might have been freed by the caller.
    *ptr = 42;
}

void uaf_through_function_call() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    // ERROR: Use After Free. The helper function uses the already-freed pointer 'x'.
    _uaf_helper_write(x);
}

// UAF-5: Use-after-free through an aliased pointer.
void uaf_with_aliasing() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    int* y = x;  // 'y' is an alias for 'x'.
    free(x);
    // ERROR: Use After Free. 'y' points to the same memory as 'x', which was just freed.
    *y = 1;
}

// UAF-6: Use-after-free through a pointer stored in memory (pointer to pointer).
void uaf_with_pointer_to_pointer() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    int** y = &x;
    free(x);
    // ERROR: Use After Free. *y still holds the address of the freed memory.
    **y = 1;
}

// UAF-7: Pointer is freed in both branches, then used outside.
void uaf_in_both_branches(int condition) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    if (condition) {
        free(p);
    } else {
        free(p);
    }
    // ERROR: Use After Free. 'p' is guaranteed to be freed before this point.
    *p = 1;
}

// UAF-8: Pointer is set to NULL, but its alias is used after free.
void uaf_reassigned_to_null_alias_used() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    int* y = x;
    free(x);
    x = NULL;  // This reassignment does not affect the alias 'y'.
    // ERROR: Use After Free. 'y' still points to the original freed memory.
    *y = 1;
}

// UAF-9: Use-after-free of a pointer stored inside a struct.
typedef struct {
    int* ptr;
} Node;

void uaf_with_struct() {
    Node n;
    n.ptr = (int*)malloc(sizeof(int));
    if (!n.ptr)
        return;
    free(n.ptr);
    // ERROR: Use After Free. The pointer member of the struct is used after being freed.
    *(n.ptr) = 1;
}

// --- EXPERT-LEVEL POSITIVE CASES ---

// UAF-10: Pointer is freed inside a loop on a specific condition, then used after the loop.
void uaf_conditional_free_in_loop(int n) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    for (int i = 0; i < n; ++i) {
        if (i == 7) {
            free(p);
        }
    }
    // ERROR: Use After Free. If n > 7, 'p' will be freed inside the loop and used here.
    *p = 1;
}

// UAF-11: Use-after-free using a global pointer to share state between functions.
int* g_uaf_ptr = NULL;
void _uaf_global_helper() {
    // This function uses the global pointer, unaware it might have been freed already.
    *g_uaf_ptr = 1;
}
void uaf_with_global_pointer() {
    g_uaf_ptr = (int*)malloc(sizeof(int));
    if (!g_uaf_ptr)
        return;
    free(g_uaf_ptr);
    // ERROR: Use After Free. The helper function uses the global pointer which was just freed.
    _uaf_global_helper();
}

// UAF-12: Use-after-free within a linked list manipulation.
typedef struct LinkedListNode {
    int data;
    struct LinkedListNode* next;
} LinkedListNode;

void uaf_with_linked_list() {
    LinkedListNode* head = (LinkedListNode*)malloc(sizeof(LinkedListNode));
    if (!head)
        return;
    LinkedListNode* second = (LinkedListNode*)malloc(sizeof(LinkedListNode));
    if (!second) {
        free(head);
        return;
    }

    head->next = second;
    second->next = NULL;

    free(second);  // The second node is freed.
    // ERROR: Use After Free. Attempting to access the same node via the head's next pointer.
    head->next->data = 42;

    free(head);
}

// UAF-13: Use-after-free due to incorrect handling of realloc.
void uaf_realloc_misuse() {
    int* x = (int*)malloc(10 * sizeof(int));
    if (!x)
        return;
    int* y = (int*)realloc(x, 20 * sizeof(int));
    if (y) {
        // If realloc succeeds and moves the memory, 'x' is now a dangling pointer.
        // ERROR: Use After Free. 'x' is invalid if realloc moved the memory block.
        x[0] = 1;
        free(y);
    } else {
        free(x);
    }
}

// UAF-14: Use-after-free via a generic container with a destructor callback.
typedef void (*uaf_free_func_t)(void*);
void uaf_do_free(void* p) {
    free(p);
}
typedef struct {
    void* data;
} UAFElement;
typedef struct {
    UAFElement* elements;
    int count;
} UAFContainer;

void uaf_container_destroy(UAFContainer* c, uaf_free_func_t free_cb) {
    for (int i = 0; i < c->count; ++i) {
        if (c->elements[i].data) {
            free_cb(c->elements[i].data);
        }
    }
    free(c->elements);
    free(c);
}

void uaf_generic_container_callback() {
    int* shared_data = (int*)malloc(sizeof(int));
    if (!shared_data)
        return;

    UAFContainer* c = (UAFContainer*)malloc(sizeof(UAFContainer));
    if (!c) {
        free(shared_data);
        return;
    }
    c->elements = (UAFElement*)malloc(sizeof(UAFElement));
    if (!c->elements) {
        free(shared_data);
        free(c);
        return;
    }

    c->elements[0].data = shared_data;
    c->count = 1;

    // The container is destroyed, freeing the data it holds.
    uaf_container_destroy(c, uaf_do_free);

    // ERROR: Use After Free. The original pointer `shared_data` is now dangling but is used here.
    *shared_data = 123;
}

// --- Negative Test Cases (Correct code that should NOT trigger an error) ---

// NEG-1: Pointer is freed, then immediately re-assigned to a new allocation before use.
void uaf_correct_realloc_pattern() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    free(p);

    // Re-allocate memory for the same pointer variable.
    p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    // CORRECT: This is a valid use of the *new* memory allocation.
    *p = 1;
    free(p);
}

// NEG-2: A function safely frees a pointer passed by reference and sets it to NULL.
void _uaf_safe_free(int** ptr_addr) {
    if (ptr_addr && *ptr_addr) {
        free(*ptr_addr);
        *ptr_addr = NULL;  // The original pointer in the caller is set to NULL.
    }
}
void uaf_correct_free_and_null_by_ref() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    _uaf_safe_free(&p);
    // CORRECT: Accessing p would be a NULL pointer dereference, but not a UAF.
    // A smart analyzer should distinguish between these. We don't access it here.
}

// NEG-3: Correct handling of realloc failure.
void uaf_correct_realloc_fail_handling() {
    int* x = (int*)malloc(10 * sizeof(int));
    if (!x)
        return;
    int* y = (int*)realloc(x, 20 * sizeof(int));
    if (y) {
        // CORRECT: 'y' is now the valid pointer. We use 'y'.
        y[15] = 1;
        free(y);
    } else {
        // CORRECT: realloc failed, 'x' is still the valid pointer. We use 'x'.
        x[5] = 1;
        free(x);
    }
}

int main(int argc, char* argv[]) {
    printf("Running comprehensive Use-After-Free test suite...\n");

    // Positive cases
    uaf_simple_write();
    uaf_in_branch(argc);
    uaf_in_loop();
    uaf_through_function_call();
    uaf_with_aliasing();
    uaf_with_pointer_to_pointer();
    uaf_in_both_branches(argc);
    uaf_reassigned_to_null_alias_used();
    uaf_with_struct();
    uaf_conditional_free_in_loop(10);
    uaf_with_global_pointer();
    uaf_with_linked_list();
    uaf_realloc_misuse();
    uaf_generic_container_callback();

    // Negative cases
    uaf_correct_realloc_pattern();
    uaf_correct_free_and_null_by_ref();
    uaf_correct_realloc_fail_handling();

    printf("Test suite finished.\n");
    return 0;
}