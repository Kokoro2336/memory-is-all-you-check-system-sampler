#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/**
 * @file MemoryLeak.c
 * @brief A comprehensive test suite for detecting Memory Leak vulnerabilities.
 *
 * This file contains various scenarios where a memory leak can occur,
 * designed to test the capabilities of a static analysis tool.
 * The scenarios cover simple cases, lost references, conditional paths, loops,
 * complex data structures, and important negative test cases.
 */

// --- Positive Test Cases (Code that SHOULD trigger an error) ---

// ML-1: The simplest case of a memory leak.
void ml_simple() {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    *x = 1;
    // ERROR: Memory Leak. 'x' is not freed before the function returns.
}

// ML-2: Pointer is reassigned, losing the reference to the original allocation.
void ml_lost_in_reassignment() {
    int* x = (int*)malloc(sizeof(int));  // First allocation
    if (!x)
        return;
    *x = 1;
    // ERROR: Memory Leak. The memory from the first malloc is lost when 'x' is reassigned.
    x = (int*)malloc(sizeof(int));  // Second allocation
    if (!x)
        return;
    free(x);  // Only the second allocation is freed.
}

// ML-3: Memory is allocated inside a loop but never freed.
void ml_in_loop() {
    for (int i = 0; i < 5; ++i) {
        int* x = (int*)malloc(sizeof(int));
        if (!x)
            continue;
        *x = i;
        // ERROR: Memory Leak. A new allocation is created in each iteration and never freed.
    }
}

// ML-4: Memory is leaked only on a specific conditional path.
void ml_in_conditional_path(int condition) {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    if (condition > 0) {
        // This path is safe.
        free(x);
    }
    // ERROR: Memory Leak. If condition <= 0, this path is taken and 'x' is not freed.
}

// ML-5: Memory is leaked due to an early return.
void ml_on_early_return(int condition) {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    if (condition < 10) {
        // ERROR: Memory Leak. The function returns here without freeing 'x'.
        return;
    }
    free(x);
}

// ML-6: A function allocates memory, but the caller fails to free it.
int* _ml_factory_function() {
    return (int*)malloc(sizeof(int));
}
void ml_caller_fails_to_free() {
    int* p = _ml_factory_function();
    if (!p)
        return;
    *p = 1;
    // ERROR: Memory Leak. The pointer 'p' returned by the factory is not freed.
}

// ML-7: Leaking a member of a struct.
typedef struct {
    char* name;
    int id;
} User;
void ml_struct_member() {
    User u;
    u.name = (char*)malloc(20);
    u.id = 1;
    // ERROR: Memory Leak. The 'name' member is not freed.
}

// ML-8: Leaking the tail of a linked list.
typedef struct LinkedListNode {
    int data;
    struct LinkedListNode* next;
} LinkedListNode;
void ml_linked_list_tail() {
    LinkedListNode* head = (LinkedListNode*)malloc(sizeof(LinkedListNode));
    if (!head)
        return;
    head->next = (LinkedListNode*)malloc(sizeof(LinkedListNode));
    if (!head->next) {
        free(head);
        return;
    }

    // Only the head is freed, the rest of the list is leaked.
    free(head);
    // ERROR: Memory Leak. The node pointed to by head->next is leaked.
}

// ML-9: Leaking memory through a global pointer reassignment.
char* g_ml_ptr = NULL;
void ml_global_pointer() {
    g_ml_ptr = (char*)malloc(10);  // First allocation.
    // ... some work ...
    // ERROR: Memory Leak. The first allocation is lost when g_ml_ptr is reassigned.
    g_ml_ptr = (char*)malloc(20);  // Second allocation.
}

// ML-10: Incomplete cleanup of a tree data structure.
typedef struct TreeNode {
    int data;
    struct TreeNode *left, *right;
} TreeNode;

void _ml_cleanup_tree_buggy(TreeNode* node) {
    if (!node)
        return;
    // Bug: The recursive call to clean up the right child is missing.
    _ml_cleanup_tree_buggy(node->left);
    free(node);
}

void ml_incomplete_tree_cleanup() {
    TreeNode* root = (TreeNode*)malloc(sizeof(TreeNode));
    if (!root)
        return;
    root->left = (TreeNode*)malloc(sizeof(TreeNode));
    root->right = (TreeNode*)malloc(sizeof(
        TreeNode));  // This node and its potential children will be leaked.

    _ml_cleanup_tree_buggy(root);
    // ERROR: Memory Leak. The right subtree is not freed.
}

// ML-11: Leaking the container struct, but not its content.
typedef struct {
    char* buffer;
    int size;
} BufferContainer;

void ml_container_leak() {
    BufferContainer* bc = (BufferContainer*)malloc(sizeof(BufferContainer));
    if (!bc)
        return;
    bc->size = 1024;
    bc->buffer = (char*)malloc(bc->size);
    if (!bc->buffer) {
        free(bc);
        return;
    }

    // The content is freed, but the container itself is not.
    free(bc->buffer);
    // ERROR: Memory Leak. The 'bc' struct itself is leaked.
}

// ML-13: Leak via incorrect function pointer for cleanup.
void _ml_do_nothing_cleanup(void* data) { /* This function does nothing. */ }
void _ml_real_cleanup(void* data) {
    free(data);
}

void ml_bad_function_pointer_cleanup(int use_bad_cleanup) {
    void (*cleanup_func)(void*);
    char* data = (char*)malloc(50);
    if (!data)
        return;

    if (use_bad_cleanup) {
        cleanup_func = _ml_do_nothing_cleanup;
    } else {
        cleanup_func = _ml_real_cleanup;
    }

    // If use_bad_cleanup is true, the wrong (no-op) function is called.
    cleanup_func(data);
    // ERROR: Memory Leak. If the 'do_nothing' path is taken, 'data' is leaked.
}

// --- Negative Test Cases (Correct code that should NOT trigger an error) ---

// NEG-1: Pointer is correctly freed on all paths.
void ml_correct_all_paths(int condition) {
    int* x = (int*)malloc(sizeof(int));
    if (!x)
        return;
    if (condition > 0) {
        *x = 1;
    } else {
        *x = 2;
    }
    free(x);  // Correctly freed regardless of path.
}

// NEG-2: Ownership is correctly transferred to the caller, who frees the memory.
void ml_correct_caller_frees() {
    int* p = _ml_factory_function();
    if (!p)
        return;
    *p = 1;
    free(p);  // Caller correctly frees the memory.
}

// NEG-3: A whole linked list is correctly deallocated.
void ml_correct_linked_list_cleanup() {
    LinkedListNode* head = (LinkedListNode*)malloc(sizeof(LinkedListNode));
    if (!head)
        return;
    head->next = (LinkedListNode*)malloc(sizeof(LinkedListNode));
    if (!head->next) {
        free(head);
        return;
    }
    head->next->next = NULL;

    LinkedListNode* current = head;
    while (current != NULL) {
        LinkedListNode* temp = current;
        current = current->next;
        free(temp);  // Each node is freed in turn.
    }
}

// NEG-4: Correctly handling a failed realloc.
void ml_correct_realloc_handling() {
    char* buffer = (char*)malloc(10);
    if (!buffer)
        return;
    char* new_buffer = (char*)realloc(buffer, -1);
    if (!new_buffer) {
        // CORRECT: The original buffer is freed upon realloc failure.
        free(buffer);
        return;
    }
    free(new_buffer);
}

// NEG-5: Correct recursive cleanup of a tree data structure.
void _ml_cleanup_tree_correct(TreeNode* node) {
    if (!node)
        return;
    _ml_cleanup_tree_correct(node->left);
    _ml_cleanup_tree_correct(node->right);
    free(node);
}
void ml_correct_tree_cleanup() {
    TreeNode* root = (TreeNode*)malloc(sizeof(TreeNode));
    if (!root)
        return;
    root->left = (TreeNode*)malloc(sizeof(TreeNode));
    root->right = (TreeNode*)malloc(sizeof(TreeNode));
    _ml_cleanup_tree_correct(root);  // All nodes are freed correctly.
}

// NEG-6: Pointer is stored in a global variable, which is a valid way to extend its lifetime.
// The analyzer should not report a leak here, as the memory is still reachable.
void ml_correct_store_in_global() {
    if (g_ml_ptr == NULL) {
        g_ml_ptr = (char*)malloc(100);
    }
    // The memory is not freed, but it's stored in a global pointer,
    // so it's not considered a leak in this context.
    // The cleanup would happen at program exit.
}

int main(int argc, char* argv[]) {
    printf("Running Memory Leak test suite...\n");

    // Positive cases
    ml_simple();
    ml_lost_in_reassignment();
    ml_in_loop();
    ml_in_conditional_path(argc - 2);
    ml_on_early_return(argc);
    ml_caller_fails_to_free();
    ml_struct_member();
    ml_linked_list_tail();
    ml_global_pointer();  // This will leak the first allocation

    // Expert positive cases
    ml_incomplete_tree_cleanup();
    ml_container_leak();
    ml_bad_function_pointer_cleanup(1);  // Trigger the leak path

    // Negative cases
    ml_correct_all_paths(argc);
    ml_correct_caller_frees();
    ml_correct_linked_list_cleanup();
    ml_correct_realloc_handling();
    ml_correct_tree_cleanup();
    ml_correct_store_in_global();
    ml_bad_function_pointer_cleanup(0);  // Trigger the correct path

    // Cleanup for the global pointer tests
    if (g_ml_ptr) {
        free(g_ml_ptr);
    }

    printf("Test suite finished.\n");
    return 0;
}