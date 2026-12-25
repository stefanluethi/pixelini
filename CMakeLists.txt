cmake_minimum_required(VERSION 3.25)
project(weartube C)

set(CMAKE_C_STANDARD 11)
set(PORT pg12 CACHE STRING "pg12: starter kit STK3402, bg22: our own board")

# Vendor files for the chip
set(EML ${CMAKE_SOURCE_DIR}/third_party/emlib)
set(EML_SOURCES cmu core emu gpio msc system)
if(PORT STREQUAL "pg12")
  set(DEV ${CMAKE_SOURCE_DIR}/third_party/efm32pg12b)
  set(DEV_SOURCES ${DEV}/source/startup_efm32pg12b.c ${DEV}/source/system_efm32pg12b.c)
  set(DEV_PART EFM32PG12B500F1024GL125)
  list(APPEND EML_SOURCES acmp)
elseif(PORT STREQUAL "bg22")
  set(DEV ${CMAKE_SOURCE_DIR}/third_party/efr32bg22)
  set(DEV_SOURCES ${DEV}/source/startup_efr32bg22.c ${DEV}/source/system_efr32bg22.c)
  set(DEV_PART EFR32BG22C224F512GM32 SL_LEGACY_LINKER) # the linker script copies RAM functions with .data
  list(APPEND EML_SOURCES eusart gpcrc i2c ldma letimer rtcc usart wdog)
else()
  message(FATAL_ERROR "PORT must be pg12 or bg22")
endif()
list(TRANSFORM EML_SOURCES REPLACE "(.+)" "${EML}/src/em_\\1.c")

add_library(device OBJECT ${DEV_SOURCES} ${EML_SOURCES})
target_include_directories(device SYSTEM PUBLIC ${DEV}/include ${CMAKE_SOURCE_DIR}/third_party/cmsis ${EML}/inc)
target_compile_definitions(device PUBLIC ${DEV_PART} PRIVATE __START=main)
target_compile_options(device PRIVATE -ffunction-sections -fdata-sections)

set(PORT_DIR ${CMAKE_SOURCE_DIR}/firmware/port/${PORT})
add_executable(weartube
  firmware/src/main.c
  firmware/src/clip.c
  firmware/src/frame.c
  firmware/src/gesture.c
  firmware/src/loader.c
  firmware/src/games/tetris.c
  ${PORT_DIR}/crc.c
  ${PORT_DIR}/flash.c
  ${PORT_DIR}/input.c
  ${PORT_DIR}/memlcd.c
  ${PORT_DIR}/power.c
  ${PORT_DIR}/serial.c
  ${PORT_DIR}/ticks.c)
if(PORT STREQUAL "bg22")
  target_sources(weartube PRIVATE
    firmware/src/lis2dw12.c
    firmware/src/flashplan.c
    firmware/src/motion.c
    ${PORT_DIR}/i2c.c)
endif()
target_include_directories(weartube PRIVATE firmware/src ${PORT_DIR})
set_target_properties(weartube PROPERTIES SUFFIX .elf)
target_link_libraries(weartube PRIVATE device)
target_compile_options(weartube PRIVATE -Wall -Wextra -Wshadow -g -ffunction-sections -fdata-sections)
target_link_options(weartube PRIVATE -T${PORT_DIR}/weartube.ld -nostartfiles
  --specs=nano.specs -Wl,--gc-sections -Wl,-Map=weartube.map -Wl,--no-warn-rwx-segments)
set_target_properties(weartube PROPERTIES LINK_DEPENDS ${PORT_DIR}/weartube.ld)
add_custom_command(TARGET weartube POST_BUILD
  COMMAND ${CMAKE_OBJCOPY} -O ihex $<TARGET_FILE:weartube> weartube.hex
  COMMAND ${CMAKE_SIZE} $<TARGET_FILE:weartube> VERBATIM)

# Simplicity Commander, for the starter kit only: with the other firmware these would overwrite a kit that
# happens to be connected. Set WEARTUBE_SERIAL if several boards are connected.
find_program(COMMANDER commander)
set(WEARTUBE_SERIAL "" CACHE STRING "J-Link serial number (optional)")
if(COMMANDER AND PORT STREQUAL "pg12")
  set(CMDR ${CMAKE_COMMAND} -E env QT_QPA_PLATFORM=offscreen ${COMMANDER})
  if(WEARTUBE_SERIAL)
    set(SEL --serialno ${WEARTUBE_SERIAL})
  endif()
  add_custom_target(flash COMMAND ${CMDR} flash weartube.hex ${SEL} DEPENDS weartube USES_TERMINAL)
  add_custom_target(power COMMAND ${CMDR} aem measure --windowlength 5000 ${SEL} USES_TERMINAL)
endif()
