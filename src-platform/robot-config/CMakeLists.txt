cmake_minimum_required(VERSION 3.8)
project(robot_config)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(Python3 REQUIRED COMPONENTS Interpreter)

# The config that gets turned into code. Override with -DROBOT_CONFIG_FILE=<path>.
set(ROBOT_CONFIG_FILE
    "${CMAKE_CURRENT_SOURCE_DIR}/config/robot.toml"
    CACHE FILEPATH "TOML file the robot config is generated from")
set(ROBOT_CONFIG_GENERATOR "${CMAKE_CURRENT_SOURCE_DIR}/robot-config/toml.py")

set(GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
set(GENERATED_HEADER "${GENERATED_DIR}/include/robot_config/robot_config.hpp")
set(GENERATED_PYTHON_DIR "${GENERATED_DIR}/python/robot_config")

# Generate at configure time: ament_python_install_package() needs the Python
# package to exist when it is called. Changing the TOML file or the generator
# makes the next build re-run CMake, which regenerates both files.
set_property(
  DIRECTORY
  APPEND
  PROPERTY CMAKE_CONFIGURE_DEPENDS
  "${ROBOT_CONFIG_FILE}" "${ROBOT_CONFIG_GENERATOR}")
execute_process(
  COMMAND
    "${Python3_EXECUTABLE}" "${ROBOT_CONFIG_GENERATOR}" "${ROBOT_CONFIG_FILE}"
    --cpp "${GENERATED_HEADER}" --python "${GENERATED_PYTHON_DIR}/__init__.py"
  RESULT_VARIABLE generate_result
  ERROR_VARIABLE generate_error)
if(NOT generate_result EQUAL 0)
  message(
    FATAL_ERROR
      "Failed to generate the robot config from ${ROBOT_CONFIG_FILE}:\n"
      "${generate_error}")
endif()

# C++: header only target, used downstream as robot_config::robot_config
add_library(${PROJECT_NAME} INTERFACE)
target_include_directories(
  ${PROJECT_NAME} INTERFACE $<BUILD_INTERFACE:${GENERATED_DIR}/include>
                            $<INSTALL_INTERFACE:include>)
target_compile_features(${PROJECT_NAME} INTERFACE cxx_std_17)

install(DIRECTORY "${GENERATED_DIR}/include/" DESTINATION include)
install(
  TARGETS ${PROJECT_NAME}
  EXPORT ${PROJECT_NAME}Targets
  INCLUDES
  DESTINATION include)

# Python: installed as the `robot_config` package
ament_python_install_package(
  ${PROJECT_NAME} PACKAGE_DIR "${GENERATED_PYTHON_DIR}")

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  # Python is linted by ruff (see pyproject.toml and the CI workflow). ament's
  # flake8 and pep257 enforce ROS's own style, which contradicts ruff's (single
  # vs double quotes, docstring layout), so running both can never pass.
  list(APPEND AMENT_LINT_AUTO_EXCLUDE ament_cmake_flake8 ament_cmake_pep257)
  # the following line skips the linter which checks for copyrights comment the
  # line when a copyright and license is added to all source files
  set(ament_cmake_copyright_FOUND TRUE)
  # the following line skips cpplint (only works in a git repo) comment the line
  # when this package is in a git repo and when a copyright and license is added
  # to all source files
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
endif()

ament_export_targets(${PROJECT_NAME}Targets)
ament_package()
