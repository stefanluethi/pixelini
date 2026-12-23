# Host tests for the games. Separate from the firmware build:
#   cmake -S firmware/test -B <build dir> && cmake --build <build dir> && ctest --test-dir <build dir>
cmake_minimum_required(VERSION 3.20)
project(weartube_game_tests C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

add_compile_options(-O1 -g -Wall -Wextra -Wshadow -Wconversion -Werror
                    -fsanitize=address,undefined -fno-sanitize-recover=all)
add_link_options(-fsanitize=address,undefined)

# Both include tetris.c, to set up positions directly.
add_executable(test_tetris test_tetris.c)
add_executable(tetris_screenshots tetris_screenshots.c)

enable_testing()
add_test(NAME tetris COMMAND test_tetris)
