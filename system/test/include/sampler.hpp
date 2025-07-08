#include <fstream>
#include <iostream>
#include <string>
#include <cstring>
#include <thread>
#include <sstream>
#include <unistd.h>
#include <vector>

using namespace std;

// set the current process as the target process for sampling
int set_target_process() {
    std::ofstream fifo;
    fifo.open("/tmp/new_added_processes_fifo", std::ios::app);

    if (!fifo.is_open()) {
        std::cerr << "Failed to open /tmp/new_added_processes_fifo for writing." << std::endl;
        return 1;
    }

    int pid = getpid(); // Get the current process ID
    std::string message = std::to_string(pid) + ' ' + '0' + '\n'; // Convert PID to string

    fifo.write(message.c_str(), sizeof(message.c_str()));
    fifo.close();

    while (true) {
        std::fstream fifo("/tmp/new_added_processes_fifo", std::ios::in | std::ios::out);
        std::string line;
        vector<std::string> new_added_list;
        while (getline(fifo, line, '\n')) {
            std::istringstream ss(line);
            std::string property;
            vector<std::string> properties;

            while (getline(ss, property, ' ')) {
                properties.push_back(property);
            }

            if (pid == stoi(properties[0]) && properties[1] == "1") {
                return 0; // Successfully set the target process, then return and start executing
            }

            //if not success, just write the added list back
            new_added_list.push_back(line);
        };

        for (const auto& item : new_added_list) {
            string str = item + '\n';
            fifo.write(str.c_str(), sizeof(item.c_str()));
        }

        fifo.close();
        // yield
        std::this_thread::yield();

    }
    return 0;
}