cmake_minimum_required(VERSION 3.22)

# Universal binary so the probe also loads when Live runs under Rosetta (F1 Decision 5).
set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "macOS architectures")
set(CMAKE_OSX_DEPLOYMENT_TARGET "10.13" CACHE STRING "Minimum macOS version")

project(MixingCompanionProbe VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(PROBE_BUILD_PLUGIN "Build the plug-in and its JUCE tests. OFF builds only the contract tests." ON)

include(FetchContent)
enable_testing()

if(PROBE_BUILD_PLUGIN)
    # JUCE 8, pinned by tag and hash (F1 Decision 3). Set FETCHCONTENT_BASE_DIR to cache it.
    FetchContent_Declare(
        JUCE
        URL https://github.com/juce-framework/JUCE/archive/refs/tags/8.0.17-security.tar.gz
        URL_HASH SHA256=d37bab9f2330c50f42ba979575f6b55d5d3b23fa94221c2e57cac3abb69ac6d9
        DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
    FetchContent_MakeAvailable(JUCE)

    # Identity must not change once a Live set uses the probe (F1 Decision 4).
    juce_add_plugin(MCProbe
        PRODUCT_NAME "MC Probe"
        COMPANY_NAME "Mixing Companion"
        BUNDLE_ID com.mixingcompanion.probe
        PLUGIN_MANUFACTURER_CODE Mxcp
        PLUGIN_CODE Mcpb
        FORMATS VST3 AU
        IS_SYNTH FALSE
        NEEDS_MIDI_INPUT FALSE
        NEEDS_MIDI_OUTPUT FALSE
        IS_MIDI_EFFECT FALSE
        EDITOR_WANTS_KEYBOARD_FOCUS FALSE
        COPY_PLUGIN_AFTER_BUILD FALSE
        VST3_CATEGORIES Fx Analyzer
        AU_MAIN_TYPE kAudioUnitType_Effect)

    set(PROBE_SOURCES src/PluginProcessor.cpp)
    set(PROBE_DEFINITIONS JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)

    target_sources(MCProbe PRIVATE ${PROBE_SOURCES})
    target_compile_definitions(MCProbe PUBLIC ${PROBE_DEFINITIONS})
    target_link_libraries(MCProbe
        PRIVATE juce::juce_audio_processors
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags
               juce::juce_recommended_warning_flags)

    # Tests: a console app that compiles the processor with its own copy of the JUCE modules.
    juce_add_console_app(ProbeTests PRODUCT_NAME "ProbeTests")
    target_sources(ProbeTests PRIVATE tests/PassThroughTest.cpp ${PROBE_SOURCES})
    target_include_directories(ProbeTests PRIVATE src)
    target_compile_definitions(ProbeTests PRIVATE ${PROBE_DEFINITIONS} JucePlugin_Name="MC Probe")
    target_link_libraries(ProbeTests
        PRIVATE juce::juce_audio_processors
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_warning_flags)
    add_test(NAME PassThroughIsBitExact COMMAND ProbeTests)
endif()

# Contract tests (F2): Protocol.h against the shared probe frame fixtures. No JUCE, so they build
# quickly and on any OS. Catch2 and nlohmann/json are test-only and never linked into the plug-in.
FetchContent_Declare(
    Catch2
    URL https://github.com/catchorg/Catch2/archive/refs/tags/v3.16.1.tar.gz
    URL_HASH SHA256=d16bd1b8b2364918bd472cb216394acb93bde6784890df0d91bccfb3f28d777d
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
FetchContent_Declare(
    nlohmann_json
    URL https://github.com/nlohmann/json/releases/download/v3.12.0/json.tar.xz
    URL_HASH SHA256=42f6e95cad6ec532fd372391373363b62a14af6d771056dbfc86160e6dfff7aa
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
FetchContent_MakeAvailable(Catch2 nlohmann_json)

add_executable(ProbeContractTests tests/contracts/ProbeFrameTest.cpp)
target_include_directories(ProbeContractTests PRIVATE src)
target_link_libraries(ProbeContractTests PRIVATE Catch2::Catch2WithMain nlohmann_json::nlohmann_json)
target_compile_definitions(ProbeContractTests
    PRIVATE MC_FIXTURES_DIR="${CMAKE_CURRENT_SOURCE_DIR}/../schemas/fixtures")
if(MSVC)
    target_compile_options(ProbeContractTests PRIVATE /W4 /WX)
else()
    target_compile_options(ProbeContractTests PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Werror)
endif()
if(APPLE)
    # std::filesystem needs macOS 10.15. Only this test program needs it; the plug-in stays at 10.13.
    target_compile_options(ProbeContractTests PRIVATE -mmacosx-version-min=10.15)
    target_link_options(ProbeContractTests PRIVATE -mmacosx-version-min=10.15)
endif()
add_test(NAME ProbeFrameContract COMMAND ProbeContractTests)
