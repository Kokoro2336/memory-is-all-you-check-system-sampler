#include "config.h"
#include <iostream>  // For potential warnings/errors
#include "stdexcept"
#include "toml.hpp"

// Helper to get value from TOML table or return current value (acting as default)
namespace {
template <typename T>
T get_value_or_current(const toml::node_view<const toml::node>& node,
                       T current_value) {
    return node.value_or(current_value);
}
}  // namespace

// test version of config
void Config::apply_preset(const std::string& preset_name) {
    if (preset_name == "L1") {  // Most Strict Mode
        // MetadataRuleConfig - L1
        metadata_rule_config.error_dangerous_threshold_ratio = 0.1;
        metadata_rule_config.error_dubious_first_n_times = 3;
        metadata_rule_config.warning_dangerous_threshold_ratio = 0.5;
        metadata_rule_config.warning_dubious_first_n_min_ratio = 0.1;
        metadata_rule_config.warning_dubious_first_n_times = 1;

        // ProgramConfig - L1
        program_config.treat_warnings_as_errors = true;
        program_config.max_loop_times = 11;
        program_config.max_function_depth = 3;
        program_config.log_path =
            "logs/app_L1.log";  // Example: preset specific log path
    } else if (
        preset_name ==
        "L2") {  // Balanced (could be same as C++ defaults or slightly different)
        // MetadataRuleConfig - L2
        metadata_rule_config.error_dangerous_threshold_ratio = 0.2;
        metadata_rule_config.error_dubious_first_n_times = 3;
        metadata_rule_config.warning_dangerous_threshold_ratio = 0.7;
        metadata_rule_config.warning_dubious_first_n_min_ratio = 0.2;
        metadata_rule_config.warning_dubious_first_n_times = 2;

        // ProgramConfig - L2
        program_config.treat_warnings_as_errors = false;
        program_config.max_loop_times = 51;
        program_config.max_function_depth = 5;
        program_config.log_path = "logs/app_L2.log";
    } else if (preset_name == "L3") {  // Permissive/Deep Analysis
        // MetadataRuleConfig - L3
        metadata_rule_config.error_dangerous_threshold_ratio = 0.35;
        metadata_rule_config.error_dubious_first_n_times = 5;
        metadata_rule_config.warning_dangerous_threshold_ratio = 0.85;
        metadata_rule_config.warning_dubious_first_n_min_ratio = 0.3;
        metadata_rule_config.warning_dubious_first_n_times = 4;

        // ProgramConfig - L3
        program_config.treat_warnings_as_errors = false;
        program_config.max_loop_times = 101;
        program_config.max_function_depth = 8;
        program_config.log_path = "logs/app_L3.log";
    } else {
        std::cerr << "Warning: Unknown preset level '" << preset_name
                  << "' specified in config. Presets not applied." << std::endl;
    }
}

void Config::parse(const std::string& config_file_path) {
    // C++ defaults are already set by member initializers in Config's constructor.

    if (config_file_path.empty()) {
        std::cout << "No config file path provided. Use defaults config."
                  << std::endl;
        return;  // No config file provided, use defaults
    }

    toml::table parsed_toml;
    try {
        parsed_toml = toml::parse_file(config_file_path);
    } catch (const toml::parse_error& err) {
        throw std::runtime_error("Failed to parse config file: " +
                                 std::string(err.description()));
    }

    // Apply preset if specified
    if (auto preset_node = parsed_toml["preset_level"]) {
        if (auto preset_str = preset_node.value<std::string>()) {
            apply_preset(*preset_str);
        }
    }

    // Load MetadataRuleConfig, overriding presets/defaults
    if (auto meta_table_node = parsed_toml["metadata_rule_config"]) {
        if (const auto* meta_table = meta_table_node.as_table()) {
            metadata_rule_config.error_dangerous_threshold_ratio =
                get_value_or_current(
                    (*meta_table)["error_dangerous_threshold_ratio"],
                    metadata_rule_config.error_dangerous_threshold_ratio);
            metadata_rule_config.error_dubious_first_n_times =
                get_value_or_current(
                    (*meta_table)["error_dubious_first_n_times"],
                    metadata_rule_config.error_dubious_first_n_times);
            metadata_rule_config.warning_dangerous_threshold_ratio =
                get_value_or_current(
                    (*meta_table)["warning_dangerous_threshold_ratio"],
                    metadata_rule_config.warning_dangerous_threshold_ratio);
            metadata_rule_config.warning_dubious_first_n_min_ratio =
                get_value_or_current(
                    (*meta_table)["warning_dubious_first_n_min_ratio"],
                    metadata_rule_config.warning_dubious_first_n_min_ratio);
            metadata_rule_config.warning_dubious_first_n_times =
                get_value_or_current(
                    (*meta_table)["warning_dubious_first_n_times"],
                    metadata_rule_config.warning_dubious_first_n_times);
        }
    }

    // Load ProgramConfig, overriding presets/defaults
    if (auto prog_table_node = parsed_toml["program_config"]) {
        if (const auto* prog_table = prog_table_node.as_table()) {
            program_config.treat_warnings_as_errors =
                get_value_or_current((*prog_table)["treat_warnings_as_errors"],
                                     program_config.treat_warnings_as_errors);
            program_config.max_loop_times = get_value_or_current(
                (*prog_table)["max_loop_times"], program_config.max_loop_times);
            program_config.max_function_depth =
                get_value_or_current((*prog_table)["max_function_depth"],
                                     program_config.max_function_depth);
            program_config.log_path = get_value_or_current(
                (*prog_table)["log_path"], program_config.log_path);
        }
    }
}