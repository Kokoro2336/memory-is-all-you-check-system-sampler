#include "include/sampler.hpp"

int main() {
    // Set the current process as the target process for sampling
    if (set_target_process() != 0) {
        std::cerr << "Failed to set the target process." << std::endl;
        return 1;
    }

    // Start the sampling process
    std::cout << "Target process set successfully. Starting running test2..." << std::endl;

    // testing
    void* m1 = malloc(128);
    void* m2 = malloc(128);
    void* m3 = malloc(128);

    void* r1 = realloc(m1, 1000);
    void* r2 = realloc(m2, 1000);
    void* r3 = realloc(m3, 1000);

    free(r1);
    free(r2);
    free(r3);

    std::cout << "test completed." << std::endl;

    return 0;
}