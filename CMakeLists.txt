cmake_minimum_required(VERSION 3.25)
project(weartube C)

set(CMAKE_C_STANDARD 11)
set(DEV ${CMAKE_SOURCE_DIR}/third_party/efm32pg12b)

add_library(device OBJECT ${DEV}/source/startup_efm32pg12b.c ${DEV}/source/system_efm32pg12b.c)
target_include_directories(device SYSTEM PUBLIC ${DEV}/include ${CMAKE_SOURCE_DIR}/third_party/cmsis)
target_compile_definitions(device PUBLIC EFM32PG12B500F1024GL125 PRIVATE __START=main)
target_compile_options(device PRIVATE -ffunction-sections -fdata-sections)

set(EML ${CMAKE_SOURCE_DIR}/third_party/emlib)
target_sources(device PRIVATE ${EML}/src/em_acmp.c ${EML}/src/em_cmu.c ${EML}/src/em_core.c ${EML}/src/em_emu.c
  ${EML}/src/em_gpio.c ${EML}/src/em_msc.c ${EML}/src/em_system.c)
target_include_directories(device SYSTEM PUBLIC ${EML}/inc)

add_executable(weartube
  firmware/src/main.c
  firmware/src/clip.c
  firmware/src/loader.c
  firmware/src/games/tetris.c
  firmware/port/pg12/crc.c
  firmware/port/pg12/flash.c
  firmware/port/pg12/input.c
  firmware/port/pg12/memlcd.c
  firmware/port/pg12/power.c
  firmware/port/pg12/serial.c
  firmware/port/pg12/ticks.c)
target_include_directories(weartube PRIVATE firmware/src firmware/port/pg12)
set_target_properties(weartube PROPERTIES SUFFIX .elf)
target_link_libraries(weartube PRIVATE device)
target_compile_options(weartube PRIVATE -Wall -Wextra -Wshadow -g -ffunction-sections -fdata-sections)
target_link_options(weartube PRIVATE -T${CMAKE_SOURCE_DIR}/firmware/port/pg12/weartube.ld -nostartfiles
  --specs=nano.specs -Wl,--gc-sections -Wl,-Map=weartube.map -Wl,--no-warn-rwx-segments)
set_target_properties(weartube PROPERTIES LINK_DEPENDS ${CMAKE_SOURCE_DIR}/firmware/port/pg12/weartube.ld)
add_custom_command(TARGET weartube POST_BUILD
  COMMAND ${CMAKE_OBJCOPY} -O ihex $<TARGET_FILE:weartube> weartube.hex
  COMMAND ${CMAKE_SIZE} $<TARGET_FILE:weartube> VERBATIM)

# Simplicity Commander. Set WEARTUBE_SERIAL if several boards are connected.
find_program(COMMANDER commander)
set(WEARTUBE_SERIAL "" CACHE STRING "J-Link serial number (optional)")
if(COMMANDER)
  set(CMDR ${CMAKE_COMMAND} -E env QT_QPA_PLATFORM=offscreen ${COMMANDER})
  if(WEARTUBE_SERIAL)
    set(SEL --serialno ${WEARTUBE_SERIAL})
  endif()
  add_custom_target(flash COMMAND ${CMDR} flash weartube.hex ${SEL} DEPENDS weartube USES_TERMINAL)
  add_custom_target(power COMMAND ${CMDR} aem measure --windowlength 5000 ${SEL} USES_TERMINAL)
endif()
