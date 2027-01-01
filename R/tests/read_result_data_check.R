#!/usr/bin/env Rscript
#
# Check that read_result_data loads results files, old and new, with the
# new driving time metric column names: distance and distance_type.
#
# Run manually from the repository root, inside the dev container:
#   Rscript R/tests/read_result_data_check.R
#
# It reads local CSV files only. It does not connect to the database, and it
# does not upload to cloud storage.
#
# Cases:
#   1. New files (datasets/results/testing_results/): distance and
#      distance_type, and no warning.
#   2. Old files (Tarrant_County_TX_original_configs): distance_m and source
#      are renamed, with a warning that names the files.
#   3. An old driving_time run (Monongalia_County_WV_driving_original_configs):
#      its distance_type says driving time. Its results file is tracked only on
#      the delivery/Monongalia_County branch, so the case is skipped when the
#      file is missing.
#
# The script stops at the first check that fails.

library(data.table)
library(here)

setwd(here())
source("R/result_analysis/utility_functions/graph_functions.R")

# Globals that graph_functions.R reads, by these names.
# Basic_analysis.r sets them from its config file.
READ_FROM_CSV <- TRUE
HISTORICAL_FLAG <- FALSE
DESCRIPTOR_DICT <- NULL
POLLING_CON <- NULL

old_columns <- c("distance_m", "source")
dropped_results_columns <- c("weighted_dist", "kp_factor", "duration_s")
monongalia_time_results <- paste0(
  "datasets/results/Monongalia_County_WV_results/",
  "Monongalia_County_WV_driving_original_configs.",
  "Monongalia_County_WV_metric_driving_time_results.csv"
)

check <- function(condition, message) {
  # Stops with message when condition is not TRUE; prints it otherwise
  if (!isTRUE(condition)) {
    stop(paste("FAILED:", message), call. = FALSE)
  }
  cat("  ok:", message, "\n")
}

read_one_config <- function(config_folder, file_name) {
  # Builds the config data.table of one config file,
  # as load_config_data does for a whole folder
  folder_path <- paste0("datasets/configs/", config_folder)
  config_list <- list(config_to_list(folder_path, file_name))
  config_dt <- convert_configs_to_dt(config_list)
  config_dt[, config_set := config_folder]
  fill_missing_metric(config_dt)
}

read_with_warnings <- function(config_dt, field_of_interest = "") {
  # Runs read_result_data, and returns its tables with the warnings it gave
  warnings_given <- character()
  tables <- withCallingHandlers(
    read_result_data(config_dt, field_of_interest = field_of_interest),
    warning = function(warning_condition) {
      warnings_given <<- c(warnings_given, conditionMessage(warning_condition))
      invokeRestart("muffleWarning")
    }
  )
  list(tables = tables, warnings = warnings_given)
}

check_column_names <- function(tables) {
  # The four tables have distance_type and no old name.
  # results also has distance, and no dropped column.
  for (table_name in names(tables)) {
    column_names <- names(tables[[table_name]])
    check(
      "distance_type" %in% column_names,
      paste(table_name, "has distance_type")
    )
    check(
      !any(old_columns %in% column_names),
      paste(table_name, "has no distance_m or source")
    )
  }
  results_columns <- names(tables$results)
  check("distance" %in% results_columns, "results has distance")
  check(
    !any(dropped_results_columns %in% results_columns),
    "results has no weighted_dist, kp_factor or duration_s"
  )
}

distance_types_by_config <- function(tables) {
  # The distance_type values of each config, across the four tables
  all_types <- rbindlist(lapply(tables, function(dt) {
    unique(dt[, .(config_name, distance_type = as.character(distance_type))])
  }))
  unique(all_types)
}

check_distance_types <- function(tables, expected_types) {
  # Each config has exactly its expected distance_type, in every table
  found_types <- distance_types_by_config(tables)
  for (config_to_check in names(expected_types)) {
    expected_type <- expected_types[[config_to_check]]
    types_of_config <- found_types[config_name == config_to_check,
                                   distance_type]
    check(
      identical(types_of_config, expected_type),
      paste0(config_to_check, " has distance_type '", expected_type,
             "' (found: ", paste(types_of_config, collapse = ", "), ")")
    )
  }
}

cat("Case 1: new results files\n")
new_file_cases <- c(
  testing_config_no_bg = "haversine distance",
  testing_config_driving = "driving distance"
)
for (config_to_read in names(new_file_cases)) {
  config_dt <- read_one_config("testing", paste0(config_to_read, ".yaml"))
  loaded <- read_with_warnings(config_dt, field_of_interest = "precincts_open")
  check_column_names(loaded$tables)
  check(
    length(loaded$warnings) == 0,
    paste(config_to_read, "loads with no warning")
  )
  check_distance_types(loaded$tables, new_file_cases[config_to_read])
}

cat("Case 2: old results files\n")
tarrant_config_dt <- load_config_data(
  "Tarrant_County_TX", "Tarrant_County_TX_original_configs"
)
loaded <- read_with_warnings(tarrant_config_dt)
check_column_names(loaded$tables)
check(
  any(grepl("old column names", loaded$warnings, fixed = TRUE)),
  "a warning says that the files use the old column names"
)
check(
  any(grepl(
    "Tarrant_County_TX_original_configs.Tarrant_County_TX_year_2024_results",
    loaded$warnings,
    fixed = TRUE
  )),
  "the warning names the old results file"
)
check_distance_types(loaded$tables, c(
  Tarrant_County_TX_year_2024 = "log haversine distance",
  Tarrant_County_TX_year_2025 = "log haversine distance"
))

cat("Case 3: an old driving_time run\n")
if (!file.exists(monongalia_time_results)) {
  cat("  skipped: no file", monongalia_time_results, "\n")
  cat("  It is tracked on delivery/Monongalia_County. To copy it here:\n")
  cat("    git restore --source=delivery/Monongalia_County --",
      monongalia_time_results, "\n")
} else {
  monongalia_config_dt <- load_config_data(
    "Monongalia_County_WV", "Monongalia_County_WV_driving_original_configs"
  )
  loaded <- read_with_warnings(monongalia_config_dt)
  check_column_names(loaded$tables)
  check(
    any(grepl("old column names", loaded$warnings, fixed = TRUE)),
    "a warning says that the files use the old column names"
  )
  check_distance_types(loaded$tables, c(
    Monongalia_County_WV_metric_driving_distance = "log driving distance",
    Monongalia_County_WV_metric_driving_time = "log driving time"
  ))
}

cat("All checks passed.\n")
