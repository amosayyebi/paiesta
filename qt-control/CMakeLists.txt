cmake_minimum_required(VERSION 3.24)
project(PaiestaControl LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Qt6 6.8 REQUIRED COMPONENTS Core Widgets Network Test)

add_library(paiesta_core STATIC
  src/core/StatusRecord.h src/core/StatusRecord.cpp
  src/core/Notifier.h src/core/Notifier.cpp
  src/core/ProcessInspector.h src/core/ProcessInspector.cpp
  src/core/ServiceRegistry.h src/core/ServiceRegistry.cpp
  src/core/TelemetrySampler.h src/core/TelemetrySampler.cpp
  src/core/ModelInventory.h src/core/ModelInventory.cpp
  src/core/ModelLibrary.h src/core/ModelLibrary.cpp
  src/core/BackendBench.h src/core/BackendBench.cpp
  src/core/ConfigStore.h src/core/ConfigStore.cpp
  src/core/TaskBridge.h src/core/TaskBridge.cpp
  src/core/MindBridge.h src/core/MindBridge.cpp
  src/core/SelfTestBridge.h src/core/SelfTestBridge.cpp
  src/core/TaskCatalog.h src/core/TaskCatalog.cpp
  src/core/PreferencesCatalog.h src/core/PreferencesCatalog.cpp
  src/core/ModuleSupervisor.h src/core/ModuleSupervisor.cpp
  src/core/SimulatedService.h src/core/SimulatedService.cpp
  src/core/ServiceController.h src/core/ServiceController.cpp
  src/core/ModelSettings.h src/core/ModelSettings.cpp
  src/core/AgentCatalog.h src/core/AgentCatalog.cpp
  src/core/ClientAdapters.h src/core/ClientAdapters.cpp
  src/core/ToolPackages.h src/core/ToolPackages.cpp
  src/core/HomeCatalog.h src/core/HomeCatalog.cpp
)
target_include_directories(paiesta_core PUBLIC src src/core)
target_link_libraries(paiesta_core PUBLIC Qt6::Core Qt6::Network)
if(WIN32)
  target_link_libraries(paiesta_core PUBLIC psapi)
endif()

add_executable(paiesta-control WIN32
  src/ui/MainWindow.h src/ui/MainWindow.cpp
  src/ui/main.cpp
)
target_link_libraries(paiesta-control PRIVATE paiesta_core Qt6::Widgets Qt6::Network)

add_executable(tst_core
  tests/tst_core.cpp
)
target_link_libraries(tst_core PRIVATE paiesta_core Qt6::Test)

enable_testing()
add_test(NAME tst_core COMMAND tst_core)
