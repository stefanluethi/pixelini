# Host tests for everything that needs no chip. Separate from the firmware build:
#   cmake -S firmware/test -B <build dir> && cmake --build <build dir> -j && ctest --test-dir <build dir> -j
cmake_minimum_required(VERSION 3.20)
project(pixelini_tests C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)
set(SRC ${CMAKE_CURRENT_SOURCE_DIR}/../src)

add_compile_options(-O1 -g -Wall -Wextra -Wshadow -Werror
                    -fsanitize=address,undefined -fno-sanitize-recover=all)
add_link_options(-fsanitize=address,undefined)
enable_testing()

# Both include tetris.c, to set up positions directly.
add_executable(test_tetris test_tetris.c)
add_executable(tetris_screenshots tetris_screenshots.c)
target_compile_options(test_tetris PRIVATE -Wconversion)
target_compile_options(tetris_screenshots PRIVATE -Wconversion)
add_test(NAME tetris COMMAND test_tetris)

add_executable(test_frame test_frame.c ${SRC}/frame.c)
add_executable(test_flashplan test_flashplan.c ${SRC}/flashplan.c)
add_executable(test_gesture test_gesture.c ${SRC}/gesture.c)
target_link_libraries(test_gesture PRIVATE m)
foreach(name frame flashplan gesture)
  target_include_directories(test_${name} PRIVATE sim ${SRC})
  target_compile_definitions(test_${name} PRIVATE SIM_WEARABLE=1)
  add_test(NAME ${name} COMMAND test_${name})
endforeach()

# The whole firmware in simulated time, and its loader for the PC tool's tests, for both boards
foreach(board stk wearable)
  set(app ${SRC}/main.c ${SRC}/clip.c ${SRC}/frame.c ${SRC}/gesture.c ${SRC}/loader.c ${SRC}/games/tetris.c
      ${SRC}/flashplan.c sim/chip.c)
  if(board STREQUAL "wearable")
    list(APPEND app ${SRC}/motion.c ${SRC}/lis2dw12.c)
  endif()
  add_executable(test_app_${board} test_app.c ${app})
  set_source_files_properties(${SRC}/main.c PROPERTIES COMPILE_DEFINITIONS "main=app_main;tetris_step=spy_step")
  target_link_libraries(test_app_${board} PRIVATE m)
  add_executable(loader_pty_${board} sim/loader_pty.c sim/chip.c ${SRC}/loader.c ${SRC}/clip.c ${SRC}/frame.c
                 ${SRC}/flashplan.c)
  foreach(target test_app_${board} loader_pty_${board})
    target_include_directories(${target} PRIVATE sim ${SRC})
    target_compile_definitions(${target} PRIVATE SIM_WEARABLE=$<STREQUAL:${board},wearable> _POSIX_C_SOURCE=200809L)
  endforeach()
  add_test(NAME app_${board} COMMAND test_app_${board})
endforeach()

# The chips' serial drivers with fake registers
foreach(port pg12 bg22)
  set(driver ${CMAKE_CURRENT_SOURCE_DIR}/../port/${port})
  add_executable(test_serial_${port} test_serial_stop.c ${driver}/serial.c)
  target_include_directories(test_serial_${port} PRIVATE fake ${SRC} ${driver} ${CMAKE_CURRENT_SOURCE_DIR}/../port/bg22)
  target_compile_definitions(test_serial_${port} PRIVATE _DEFAULT_SOURCE)
  add_test(NAME serial_${port} COMMAND test_serial_${port})
endforeach()

add_executable(test_i2c_bg22 test_i2c.c ${CMAKE_CURRENT_SOURCE_DIR}/../port/bg22/i2c.c)
target_include_directories(test_i2c_bg22 PRIVATE fake_i2c ${SRC} ${CMAKE_CURRENT_SOURCE_DIR}/../port/bg22)
add_test(NAME i2c_bg22 COMMAND test_i2c_bg22)
