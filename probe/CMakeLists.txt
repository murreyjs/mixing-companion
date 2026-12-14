cmake_minimum_required(VERSION 3.22)

# Universal binary so the probe also loads when Live runs under Rosetta (F1 Decision 5).
set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "macOS architectures")
set(CMAKE_OSX_DEPLOYMENT_TARGET "10.13" CACHE STRING "Minimum macOS version")

project(MixingCompanionProbe VERSION 0.1.1 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(PROBE_BUILD_PLUGIN "Build the plug-in and its JUCE tests. OFF builds only the contract tests." ON)

include(FetchContent)
enable_testing()

# Test-only dependencies: Catch2 and nlohmann/json are never linked into the plug-in.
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

# Strict warnings for the tests that build without JUCE.
function(probe_strict_warnings target)
    if(MSVC)
        target_compile_options(${target} PRIVATE /W4 /WX)
    else()
        target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Werror)
    endif()
endfunction()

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

    set(PROBE_SOURCES src/PluginProcessor.cpp src/ProbeMessages.cpp src/Sender.cpp)
    # NOMINMAX: Sender.cpp includes <winsock2.h>, whose min and max macros break std::min.
    set(PROBE_DEFINITIONS JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0 NOMINMAX)

    target_sources(MCProbe PRIVATE ${PROBE_SOURCES})
    target_compile_definitions(MCProbe PUBLIC ${PROBE_DEFINITIONS})
    target_link_libraries(MCProbe
        PRIVATE juce::juce_audio_processors
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags
               juce::juce_recommended_warning_flags)

    # Processor tests: a Catch2 console app that compiles the processor with its own copy of
    # the JUCE modules. AllocationCounter.cpp replaces the global operator new for this program
    # only, to check that processBlock never allocates.
    # The harness host's script and play head (F3 Phase 5), shared by the harness and its tests.
    set(HARNESS_SOURCES harness/HarnessScript.cpp harness/ScriptedPlayHead.cpp)
    set(HOSTED_DEFINITIONS ${PROBE_DEFINITIONS} JucePlugin_Name="MC Probe"
        JucePlugin_VersionString="${PROJECT_VERSION}")

    juce_add_console_app(ProbeTests PRODUCT_NAME "ProbeTests")
    target_sources(ProbeTests PRIVATE
        tests/AllocationCounter.cpp
        tests/IdentityTest.cpp
        tests/MessagesTest.cpp
        tests/PassThroughTest.cpp
        tests/ProcessorCaptureTest.cpp
        tests/SenderTest.cpp
        tests/harness/HarnessScriptTest.cpp
        tests/harness/ScriptedPlayHeadTest.cpp
        ${PROBE_SOURCES}
        ${HARNESS_SOURCES})
    target_include_directories(ProbeTests PRIVATE src tests harness)
    target_compile_definitions(ProbeTests PRIVATE ${HOSTED_DEFINITIONS}
        MC_FIXTURES_DIR="${CMAKE_CURRENT_SOURCE_DIR}/../schemas/fixtures"
        MC_E2E_SCRIPTS_DIR="${CMAKE_CURRENT_SOURCE_DIR}/../tests/e2e/scripts")
    target_link_libraries(ProbeTests
        PRIVATE juce::juce_audio_processors Catch2::Catch2WithMain nlohmann_json::nlohmann_json
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_warning_flags)
    # The tests compare samples and stamps exactly, on purpose. Set per source so the flag
    # comes after JUCE's -Wfloat-equal.
    if(NOT MSVC)
        set_source_files_properties(tests/IdentityTest.cpp tests/PassThroughTest.cpp
            tests/MessagesTest.cpp tests/ProcessorCaptureTest.cpp tests/SenderTest.cpp
            tests/harness/HarnessScriptTest.cpp tests/harness/ScriptedPlayHeadTest.cpp
            TARGET_DIRECTORY ProbeTests
            PROPERTIES COMPILE_OPTIONS -Wno-float-equal)
    endif()
    # MC_PROBE_PORT=0 keeps the sender from connecting, so a running analyzer can't take part.
    # The sender tests set their own port.
    add_test(NAME ProbeProcessor COMMAND ProbeTests)
    set_tests_properties(ProbeProcessor PROPERTIES ENVIRONMENT MC_PROBE_PORT=0)

    # Harness host (F3 Phase 5, goals.md Decision 10): hosts the processor directly, with a
    # scripted play head, and streams to a real analyzer. tests/e2e/capture.sh drives it.
    juce_add_console_app(ProbeHarness PRODUCT_NAME "ProbeHarness")
    target_sources(ProbeHarness PRIVATE harness/Main.cpp ${PROBE_SOURCES} ${HARNESS_SOURCES})
    target_include_directories(ProbeHarness PRIVATE src harness)
    target_compile_definitions(ProbeHarness PRIVATE ${HOSTED_DEFINITIONS})
    target_link_libraries(ProbeHarness
        PRIVATE juce::juce_audio_processors juce::juce_audio_formats
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_warning_flags)
endif()

# Contract tests (F2): Protocol.h against the shared probe frame fixtures. No JUCE, so they build
# quickly and on any OS.
add_executable(ProbeContractTests tests/contracts/ProbeFrameTest.cpp)
target_include_directories(ProbeContractTests PRIVATE src)
target_link_libraries(ProbeContractTests PRIVATE Catch2::Catch2WithMain nlohmann_json::nlohmann_json)
target_compile_definitions(ProbeContractTests
    PRIVATE MC_FIXTURES_DIR="${CMAKE_CURRENT_SOURCE_DIR}/../schemas/fixtures")
probe_strict_warnings(ProbeContractTests)
if(APPLE)
    # std::filesystem needs macOS 10.15. Only this test program needs it; the plug-in stays at 10.13.
    target_compile_options(ProbeContractTests PRIVATE -mmacosx-version-min=10.15)
    target_link_options(ProbeContractTests PRIVATE -mmacosx-version-min=10.15)
endif()
add_test(NAME ProbeFrameContract COMMAND ProbeContractTests)

# Core tests (F3): the JUCE-free capture code, such as the ring buffer.
add_executable(ProbeCoreTests tests/core/AudioFrameWriterTest.cpp tests/core/CaptureRingTest.cpp)
target_include_directories(ProbeCoreTests PRIVATE src)
target_link_libraries(ProbeCoreTests PRIVATE Catch2::Catch2WithMain)
probe_strict_warnings(ProbeCoreTests)
add_test(NAME ProbeCore COMMAND ProbeCoreTests)
