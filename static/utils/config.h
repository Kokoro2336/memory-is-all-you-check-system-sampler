#pragma once

#include <string>

struct MetadataRuleConfig {
    double error_dangerous_threshold_ratio = 0.2;
    int error_dubious_first_n_times = 3;
    double warning_dangerous_threshold_ratio = 0.7;
    double warning_dubious_first_n_min_ratio = 0.2;
    int warning_dubious_first_n_times = 2;
};

struct ProgramConfig {
    bool treat_warnings_as_errors = false;
    int max_loop_times = 10;
    int max_function_depth = 5;
    std::string log_path = "logs/app.log";
};

// 全局单例
class Config {
   public:
    static Config& getInstance() {
        static Config instance;
        return instance;
    }
    Config(const Config&) = delete;
    Config& operator=(const Config&) = delete;
    Config(Config&&) = delete;
    Config& operator=(Config&&) = delete;

    MetadataRuleConfig metadata_rule_config;
    ProgramConfig program_config;

    /**
     * @brief Parses the configuration file.
     *
     * The loading order is:
     * 1. C++ struct defaults.
     * 2. Preset values (if "preset_level" is specified in TOML), overriding C++ defaults.
     * 3. Specific TOML values, overriding any previous values.
     *
     * @param config_file_path Path to the TOML configuration file.
     * @throws std::runtime_error if parsing fails or the file cannot be read.
     */
    void parse(const std::string& config_file_path = "");

   private:
    Config() {}  // C++ defaults are applied here through member initialization

    /**
     * @brief Applies a predefined configuration preset.
     * @param preset_name The name of the preset (e.g., "L1", "L2", "L3").
     */
    void apply_preset(const std::string& preset_name);
};

#define CONFIG Config::getInstance()