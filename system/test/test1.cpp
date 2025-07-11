#include "include/sampler.hpp"

int main() {
    // Set the current process as the target process for sampling
    if (set_target_process() != 0) {
        std::cerr << "Failed to set the target process." << std::endl;
        return 1;
    }

    // Start the sampling process
    std::cout << "Target process set successfully. Starting running test1..." << std::endl;

    // testing
    void* m1 = malloc(100);
    void* m2 = malloc(200);
    void* m3 = malloc(300);

    void* c1 = calloc(2, 50); // 2 * 50 = 100
    void* c2 = calloc(3, 60); // 3 * 66
    void* c3 = calloc(4, 70); // 4 * 75 = 300

    free(m1);
    free(m2);
    free(m3);
    free(c1);
    free(c2);
    free(c3);

    std::cout << "test completed." << std::endl;

    return 0;
}