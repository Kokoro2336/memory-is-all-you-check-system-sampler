#include <stdio.h>
#include <stdlib.h>

/**
 * @file DoubleFree.c
 * @brief A comprehensive test suite for detecting Double Free vulnerabilities.
 *
 * This file contains various scenarios where a double free can occur,
 * designed to test the capabilities of a static analysis tool.
 * The scenarios cover simple cases, branches, loops, function calls,
 * pointer aliasing, data structures, and important negative test cases.
 */

// --- Positive Test Cases (Code that SHOULD trigger an error) ---

// DF-1: The simplest case of a double free.
void df_simple() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    // ERROR: Double Free. The pointer 'x' has already been freed.
    free(x);
}

// DF-2: Double free inside a conditional branch.
void df_in_branch(int condition) {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    if (condition > 0) {
        // ERROR: Double Free. 'x' is freed again in this path.
        free(x);
    }
}

// DF-3: Double free inside a loop.
void df_in_loop() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    for (int i = 0; i < 5; ++i) {
        // ERROR: Double Free. 'x' is repeatedly freed inside the loop.
        free(x);
    }
}

// DF-4: A helper function is used to perform the second free.
void _df_helper_free(int* ptr) {
    // This free is the second free when called from df_through_function_call.
    free(ptr);
}

void df_through_function_call() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
    // ERROR: Double Free. The helper function frees the already-freed pointer 'x'.
    _df_helper_free(x);
}

// DF-5: Double free through an aliased pointer.
void df_with_aliasing() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    int* y = x;  // 'y' is an alias for 'x'.
    free(x);
    // ERROR: Double Free. 'y' points to the same memory as 'x', which was just freed.
    free(y);
}

// DF-6: Double free through a pointer stored in memory (pointer to pointer).
void df_with_pointer_to_pointer() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    int** y = &x;
    free(x);
    // ERROR: Double Free. *y still holds the address of the freed memory.
    free(*y);
}

// DF-7: Pointer is freed in both branches, then freed again outside.
void df_in_both_branches(int condition) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    if (condition) {
        free(p);
    } else {
        free(p);
    }
    // ERROR: Double Free. 'p' is guaranteed to be freed before this point, regardless of the branch taken.
    free(p);
}

// DF-8: Pointer is set to NULL, but its alias is used for the second free.
void df_reassigned_to_null_alias_freed() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    int* y = x;
    free(x);
    x = NULL;  // This reassignment does not affect the alias 'y'.
    // ERROR: Double Free. 'y' still points to the original freed memory.
    free(y);
}

// DF-9: Double free of a pointer stored inside a struct.
typedef struct {
    int* ptr;
} Node;

void df_with_struct() {
    Node n;
    n.ptr = (int*)malloc(sizeof(int));
    if (!n.ptr)
        return;
    free(n.ptr);
    // ERROR: Double Free. The pointer member of the struct is freed again.
    free(n.ptr);
}

// --- NEW: More Complex Scenarios ---

// DF-10: Pointer is freed inside a loop on a specific condition, then freed again after the loop.
void df_conditional_free_in_loop(int n) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    for (int i = 0; i < n; ++i) {
        if (i == 7) {
            free(p);
        }
    }
    // ERROR: Double Free. If n >= 5, 'p' will be freed inside the loop and again here.
    free(p);
}

// DF-11: Double free using a global pointer to share state between functions.
int* g_ptr = NULL;
void _df_global_helper() {
    // This function frees the global pointer, unaware it might have been freed already.
    free(g_ptr);
}
void df_with_global_pointer() {
    g_ptr = (int*)malloc(sizeof(int));
    if (!g_ptr)
        return;
    free(g_ptr);
    // ERROR: Double Free. The helper function frees the global pointer which was just freed.
    _df_global_helper();
}

// DF-12: Double free within a linked list manipulation.
typedef struct LinkedListNode {
    int data;
    struct LinkedListNode* next;
} LinkedListNode;

void df_with_linked_list() {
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
    // ERROR: Double Free. Attempting to free the same node via the head's next pointer.
    free(head->next);

    free(head);
}

// DF-13: Double free via a function pointer.
typedef void (*free_func_t)(void*);
void do_free(void* p) {
    free(p);
}

void df_through_function_pointer() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    free_func_t my_free = do_free;
    my_free(p);  // First free via function pointer.

    // ERROR: Double Free. The same function pointer is used to free the memory again.
    my_free(p);
}

// DF-14: Double free obfuscated by global state and control flow.
// This tests the analyzer's ability to track interprocedural state.
int* g_stateful_ptr = NULL;
int g_is_freed_flag = 0;

void _df_stateful_free() {
    if (g_stateful_ptr) {
        free(g_stateful_ptr);
        g_is_freed_flag = 1;  // Set a flag indicating the pointer was freed.
    }
}

void _df_stateful_action() {
    // This function might free the pointer again, based on a seemingly unrelated condition.
    // An analyzer must understand that g_is_freed_flag=1 implies g_stateful_ptr is invalid.
    if (g_is_freed_flag) {
        // ERROR: Double Free. g_stateful_ptr is freed again because the flag was set.
        free(g_stateful_ptr);
    }
}

void df_obfuscated_by_global_state() {
    g_stateful_ptr = (int*)malloc(sizeof(int));
    if (!g_stateful_ptr)
        return;

    _df_stateful_free();    // First free.
    _df_stateful_action();  // Second free, triggered by the global flag.
}

// DF-15: Double free where the pointer is stored inside another heap allocation.
// This tests the analyzer's ability to reason about pointers stored on the heap.
typedef struct {
    int** ptr_holder;
} Container;

void df_pointer_in_heap_container() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    Container c;
    c.ptr_holder = (int**)malloc(sizeof(int*));
    if (!c.ptr_holder) {
        free(p);
        return;
    }

    *(c.ptr_holder) = p;  // Store p on the heap inside the container.

    free(p);  // First free.

    // ERROR: Double Free. The pointer is fetched from the heap container and freed again.
    free(*(c.ptr_holder));

    free(c.ptr_holder);
}

// DF-16: Double free via a conditionally selected function pointer from an array.
// This tests path sensitivity combined with indirect call resolution.
void do_nothing(void* p) { /* Does nothing */ }
void do_free2(void* p) {
    free(p);
}

void df_conditional_function_pointer(int condition) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    free_func_t func_array[2];
    func_array[0] = do_free2;
    func_array[1] = do_nothing;
    // Based on the condition, we might free the pointer here.
    free_func_t selected_func =
        (condition > 10) ? func_array[1] : func_array[0];
    selected_func(p);

    // If condition > 10, the pointer was already freed.
    // ERROR: Double Free. This is the second free on that specific path.
    free(p);
}

// DF-17: Double free due to incorrect handling of realloc.
// `realloc` may return a new pointer, leaving the old one invalid. Freeing the old one is a bug.
void df_realloc_misuse() {
    int* x = (int*)malloc(10 * sizeof(int));
    if (!x)
        return;
    int* y = (int*)realloc(x, 20 * sizeof(int));
    if (y) {
        // If realloc succeeds, 'x' is now a dangling pointer and must not be used.
        // ERROR: Double Free. 'x' is invalid if realloc moved the memory block.
        free(x);
        free(y);
    } else {
        // If realloc fails, 'x' is still valid and must be freed.
        free(x);
    }
}

// DF-18: Double free via a generic container with a destructor callback.
void do_free3(void* p) {
    free(p);
}
typedef struct {
    void* data;
} Element;
typedef struct {
    Element* elements;
    int count;
} Container1;
void container_destroy(Container1* c, free_func_t free_cb) {
    for (int i = 0; i < c->count; ++i) {
        if (c->elements[i].data) {
            free_cb(c->elements[i].data);
        }
    }
    free(c->elements);
    free(c);
}
void df_generic_container_callback() {
    int* shared_data = (int*)malloc(sizeof(int));
    if (!shared_data)
        return;

    Container1* c = (Container1*)malloc(sizeof(Container1));
    if (!c) {
        free(shared_data);
        return;
    }
    c->elements = (Element*)malloc(2 * sizeof(Element));
    if (!c->elements) {
        free(shared_data);
        free(c);
        return;
    }

    // Two elements in the container point to the SAME data.
    c->elements[0].data = shared_data;
    c->elements[1].data = shared_data;
    c->count = 2;

    // The generic destructor doesn't know about the aliasing and will call free() twice on the same pointer.
    // ERROR: Double Free. The callback `do_free` will be called twice on `shared_data`.
    container_destroy(c, do_free3);
}

// --- Negative Test Cases (Correct code that should NOT trigger an error) ---

// NEG-1: A simple, correct allocation and deallocation.
void df_correct_simple() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    free(x);
}

// NEG-2: Freeing a NULL pointer is a well-defined no-op.
void df_correct_free_null() {
    // CORRECT: free(NULL) is safe. No error should be reported.
    free(NULL);
}

// NEG-3: Pointer is freed, set to NULL, and freed again. This is safe.
void df_correct_free_then_null_then_free() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    free(p);
    p = NULL;
    // CORRECT: This is equivalent to free(NULL) and should not be an error.
    free(p);
}

// NEG-4: Pointer is freed and then immediately re-assigned to a new allocation.
// This is a very common and important pattern to handle correctly.
void df_correct_realloc_pattern() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    free(p);

    // Re-allocate memory for the same pointer variable.
    p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    // CORRECT: This is a valid free of the *new* memory allocation.
    free(p);
}

// NEG-5: NEW - A function safely frees a pointer passed by reference and sets it to NULL.
void _df_safe_free(int** ptr_addr) {
    if (ptr_addr && *ptr_addr) {
        free(*ptr_addr);
        *ptr_addr = NULL;  // The original pointer in the caller is set to NULL.
    }
}
void df_correct_free_and_null_by_ref() {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;
    _df_safe_free(&p);
    // CORRECT: This is now free(NULL), which is safe. Your analyzer must
    // correctly track the modification of 'p' through the double pointer.
    free(p);
}
// NEG-6: Pointer value is "laundered" through a function return.
// This tests for false positives where an analyzer might confuse two different
// pointers because they are associated with the same variable 'p'.
int* g_sentinel = NULL;

int* _df_free_and_return_sentinel(int* ptr) {
    if (ptr) {
        free(ptr);
    }
    // Return a different, valid pointer.
    return g_sentinel;
}

void df_correct_laundering_through_return() {
    g_sentinel = (int*)malloc(sizeof(int));  // A valid global object.
    if (!g_sentinel)
        return;

    int* p = (int*)malloc(sizeof(int));
    if (!p) {
        free(g_sentinel);
        return;
    }

    // p is freed inside the function, and the variable 'p' now holds the address of g_sentinel.
    p = _df_free_and_return_sentinel(p);

    // CORRECT: This is a valid free of the g_sentinel pointer, NOT a double free of the original p.
    // An analyzer must correctly track the return value assignment.
    free(p);
}

// NEG-7: Correct handling of realloc failure.
void df_correct_realloc_fail_handling() {
    int* x = (int*)malloc(10 * sizeof(int));
    if (!x)
        return;
    int* y = (int*)realloc(x, 20 * sizeof(int));
    if (y) {
        // CORRECT: 'y' is now the valid pointer, 'x' is invalid. We only free 'y'.
        free(y);
    } else {
        // CORRECT: realloc failed, 'x' is still the valid pointer. We free 'x'.
        free(x);
    }
}

int main(int argc, char* argv[]) {
    printf("Running comprehensive Double Free test suite...\n");

    // Positive cases
    df_simple();
    df_in_branch(argc);
    df_in_loop();
    df_through_function_call();
    df_with_aliasing();
    df_with_pointer_to_pointer();
    df_in_both_branches(argc);
    df_reassigned_to_null_alias_freed();
    df_with_struct();
    df_conditional_free_in_loop(10);
    df_with_global_pointer();
    df_with_linked_list();
    df_through_function_pointer();

    // Expert positive cases
    df_obfuscated_by_global_state();
    df_pointer_in_heap_container();
    df_conditional_function_pointer(
        argc);  // Use argc to make the path non-deterministic
    df_realloc_misuse();
    df_generic_container_callback();

    // Negative cases (should not produce errors)
    df_correct_simple();
    df_correct_free_null();
    df_correct_free_then_null_then_free();
    df_correct_realloc_pattern();
    df_correct_free_and_null_by_ref();
    df_correct_laundering_through_return();
    df_correct_realloc_fail_handling();

    printf("Test suite finished.\n");
    return 0;
}