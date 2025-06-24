#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/**
 * @file HeapOverFlow.c
 * @brief A comprehensive test suite for detecting Heap Buffer Overflow vulnerabilities.
 *
 * This file contains various scenarios where a heap buffer overflow or underflow
 * can occur, designed to test the capabilities of a static analysis tool.
 * The scenarios cover simple cases, off-by-one errors in loops, branches,
 * pointer arithmetic, standard library function misuse, and complex data structures.
 */

#define BUFFER_SIZE 10

// --- Positive Test Cases (Code that SHOULD trigger an error) ---

// HOF-1: A simple write past the end of a heap-allocated buffer.
void hof_simple_write_overflow() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // ERROR: Heap Overflow. Accessing index 10, which is out of bounds for an array of size 10 (valid indices are 0-9).
    x[BUFFER_SIZE] = 1;
    free(x);
}

// HOF-2: A simple write before the beginning of a heap-allocated buffer.
void hof_simple_write_underflow() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // ERROR: Heap Underflow. Accessing a negative index.
    x[-1] = 1;
    free(x);
}

// HOF-3: A classic off-by-one error in a loop.
void hof_loop_off_by_one() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // The loop condition should be i < BUFFER_SIZE.
    for (int i = 0; i <= BUFFER_SIZE; i++) {
        // ERROR: Heap Overflow. On the last iteration (i=10), this access is out of bounds.
        x[i] = i;
    }
    free(x);
}

// HOF-4: An overflow that only occurs on a specific conditional path.
void hof_in_branch(int condition) {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    if (condition > 5) {
        // ERROR: Heap Overflow. This path leads to an out-of-bounds write.
        x[BUFFER_SIZE] = 1;
    } else {
        x[0] = 1;  // This path is safe.
    }
    free(x);
}

// HOF-5: An overflow caused by unsafe use of strcpy.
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

// HOF-6: An overflow caused by an incorrect size argument to memcpy.
void hof_memcpy() {
    char src[] = "1234567890";  // 11 bytes including null
    char* dest = (char*)malloc(5);
    if (!dest)
        return;
    // ERROR: Heap Overflow. Copying 10 bytes into a buffer of size 5.
    memcpy(dest, src, 10);
    free(dest);
}

// HOF-7: An overflow using explicit pointer arithmetic.
void hof_pointer_arithmetic() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    int* p =
        x +
        BUFFER_SIZE;  // p now points one element past the end of the buffer.
    // ERROR: Heap Overflow. Dereferencing this pointer is an out-of-bounds write.
    *p = 42;
    free(x);
}

// HOF-8: An overflow within a heap-allocated struct's member array.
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

// HOF-9: An overflow triggered via a helper function with a bad size argument.
void _hof_helper_write(int* buffer, int index) {
    // This function trusts its caller.
    buffer[index] = 1;
}

void hof_through_function_call() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // ERROR: Heap Overflow. We are telling the helper to write out of bounds.
    _hof_helper_write(x, BUFFER_SIZE);
    free(x);
}

// HOF-10: Overflow in a flexible array member of a struct.
typedef struct {
    size_t len;
    char data[];  // Flexible array member
} Packet;

void hof_flexible_array_member() {
    // Allocate space for the struct and 10 bytes for the data array.
    Packet* p = (Packet*)malloc(sizeof(Packet) + 10);
    if (!p)
        return;
    p->len = 10;

    // ERROR: Heap Overflow. Writing to index 10 of a 10-byte array (valid indices 0-9).
    p->data[10] = 'A';
    free(p);
}

// HOF-11: Overflow due to a signed/unsigned mismatch in loop condition.
void hof_signed_unsigned_mismatch(int size) {
    if (size < 0)
        return;  // Guard against negative size.
    char* buffer = (char*)malloc(size);
    if (!buffer)
        return;

    // A common pattern: read 'len' from a network packet (as unsigned).
    unsigned char len_from_net = 200;

    // The loop uses 'len_from_net', which can be larger than the allocated 'size'.
    for (unsigned int i = 0; i < len_from_net; i++) {
        // ERROR: Heap Overflow. If size is small (e.g., 10) and len_from_net is large (200), this will overflow.
        // An analyzer needs to handle the path where size < len_from_net.
        buffer[i] = 'X';
    }
    free(buffer);
}

// HOF-12: Overflow after a buffer is shrunk with realloc.
void hof_realloc_shrink_overflow() {
    int* buffer = (int*)malloc(sizeof(int) * 20);  // Start with a large buffer
    if (!buffer)
        return;

    // Now, shrink the buffer.
    int* smaller_buffer = (int*)realloc(buffer, sizeof(int) * 5);
    if (!smaller_buffer) {
        free(buffer);
        return;
    }

    // Code continues to use the old size for indexing, unaware the buffer was shrunk.
    // ERROR: Heap Overflow. Accessing index 15 in a buffer of size 5.
    smaller_buffer[15] = 100;

    free(smaller_buffer);
}
// HOF-13: Overflow in a custom data structure due to inconsistent state.
// This tests the analyzer's ability to track multiple related fields in a struct.
typedef struct {
    char* buffer;
    int capacity;
    int write_offset;  // An offset provided by a (buggy) parser.
} CustomBuffer;

void hof_custom_datastructure_bad_offset() {
    CustomBuffer cb;
    cb.capacity = 10;
    cb.buffer = (char*)malloc(cb.capacity);
    if (!cb.buffer)
        return;

    // Imagine a parser incorrectly calculates a large offset from input data.
    cb.write_offset = 20;

    // A later piece of code trusts this offset without validating it against capacity.
    // ERROR: Heap Overflow. The write offset is out of bounds.
    cb.buffer[cb.write_offset] = 'X';

    free(cb.buffer);
}

// --- Negative Test Cases (Correct code that should NOT trigger an error) ---

// NEG-1: Correctly accessing the last valid element of a buffer.
void hof_correct_boundary_access() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // CORRECT: Accessing the last valid index.
    x[BUFFER_SIZE - 1] = 1;
    free(x);
}

// NEG-2: A correctly bounded loop.
void hof_correct_loop() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // CORRECT: The loop condition `i < BUFFER_SIZE` is safe.
    for (int i = 0; i < BUFFER_SIZE; i++) {
        x[i] = i;
    }
    free(x);
}

// NEG-3: Safe use of strncpy, which respects buffer sizes.
void hof_correct_strncpy() {
    const char* src = "This string is too long";
    char* dest = (char*)malloc(BUFFER_SIZE);
    if (!dest)
        return;
    // CORRECT: strncpy will not write more than BUFFER_SIZE bytes.
    strncpy(dest, src, BUFFER_SIZE - 1);
    dest[BUFFER_SIZE - 1] = '\0';  // Ensure null termination.
    free(dest);
}

// NEG-4: A path with a potential overflow is made safe by a check.
void hof_correct_path_pruning(int index) {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // CORRECT: The write is guarded by a bounds check. An analyzer must
    // understand that the write only happens if 'index' is in a safe range.
    if (index >= 0 && index < BUFFER_SIZE) {
        x[index] = 1;
    }
    free(x);
}

// NEG-5: A loop that looks dangerous but is safe due to an internal break.
void hof_correct_loop_with_break() {
    int* x = (int*)malloc(sizeof(int) * BUFFER_SIZE);
    if (!x)
        return;
    // The loop condition `i <= BUFFER_SIZE` looks like an off-by-one error.
    for (int i = 0; i <= BUFFER_SIZE; i++) {
        if (i == BUFFER_SIZE) {
            break;  // However, this break prevents the out-of-bounds access.
        }
        x[i] = i;  // This line is safe.
    }
    free(x);
}

// NEG-6: Correctly uses the new size after a realloc shrink.
void hof_correct_realloc_shrink() {
    int* buffer = (int*)malloc(sizeof(int) * 20);
    if (!buffer)
        return;
    int new_size = 5;
    int* smaller_buffer = (int*)realloc(buffer, sizeof(int) * new_size);
    if (!smaller_buffer) {
        free(buffer);
        return;
    }

    // CORRECT: The loop correctly uses the new, smaller size.
    for (int i = 0; i < new_size; i++) {
        smaller_buffer[i] = i;
    }
    free(smaller_buffer);
}

int main(int argc, char* argv[]) {
    printf("Running Heap Overflow test suite...\n");

    // Positive cases
    hof_simple_write_overflow();
    hof_simple_write_underflow();
    hof_loop_off_by_one();
    hof_in_branch(argc);
    hof_strcpy();
    hof_memcpy();
    hof_pointer_arithmetic();
    hof_with_struct();
    hof_through_function_call();

    // Expert positive cases
    hof_flexible_array_member();
    hof_signed_unsigned_mismatch(10);  // size < len_from_net
    hof_realloc_shrink_overflow();
    hof_custom_datastructure_bad_offset();

    // Negative cases
    hof_correct_boundary_access();
    hof_correct_loop();
    hof_correct_strncpy();
    hof_correct_path_pruning(5);
    hof_correct_path_pruning(15);
    hof_correct_loop_with_break();
    hof_correct_realloc_shrink();

    printf("Test suite finished.\n");
    return 0;

    printf("Test suite finished.\n");
    return 0;
}