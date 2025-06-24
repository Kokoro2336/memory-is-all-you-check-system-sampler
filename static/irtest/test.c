#include <stdlib.h>
typedef void (*free_func_t)(void*);
void do_nothing(void* p) { /* Does nothing */ }
void do_free2(void* p) {
    free(p);
}

void df_conditional_function_pointer(int condition) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    free_func_t func_array[2];
    func_array[0] = do_nothing;
    func_array[1] = do_free2;
    // Based on the condition, we might free the pointer here.
    free_func_t selected_func =
        (condition > 10) ? func_array[1] : func_array[0];
    selected_func(p);

    // If condition > 10, the pointer was already freed.
    // ERROR: Double Free. This is the second free on that specific path.
    free(p);
}

int main(int argc, char* argv[]) {
    df_conditional_function_pointer(argc);
}