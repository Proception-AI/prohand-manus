// manus-bridge: streams Manus glove ergonomics data to stdout as JSON lines.
// Powered by Manus.
//
// Uses the Manus SDK through its API. The Manus SDK is not part of this
// software; see NOTICE and THIRD_PARTY_NOTICES.md.
//
// Copyright (c) 2026 Proception Inc. See LICENSE.

#include "ManusSDK.h"

#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

namespace {

enum class Mode { Integrated, Local, Remote };

struct Options {
  Mode mode = Mode::Local;
  std::optional<uint32_t> host_index;
  bool list = false;
  bool help = false;
};

enum class ConnectResult { Connected, Failed, Stopped };

using Clock = std::chrono::steady_clock;

constexpr auto kConnectTimeout = std::chrono::seconds(10);
constexpr auto kRetryDelay = std::chrono::milliseconds(500);
constexpr auto kHandshakeTimeout = std::chrono::seconds(5);
constexpr auto kListTimeout = std::chrono::seconds(10);
constexpr auto kPollInterval = std::chrono::milliseconds(50);
constexpr uint32_t kHostWaitSeconds = 1;
constexpr size_t kValuesPerSide = 20;
constexpr size_t kLeftBase = ErgonomicsDataType_LeftFingerThumbCMCSpread;
constexpr size_t kRightBase = ErgonomicsDataType_RightFingerThumbCMCSpread;
static_assert(kRightBase - kLeftBase == kValuesPerSide);
static_assert(ErgonomicsDataType_MAX_SIZE == kRightBase + kValuesPerSide);

volatile std::sig_atomic_t g_stop_signal = 0;
std::atomic<bool> g_connected{false};
std::atomic<bool> g_connection_lost{false};
std::atomic<bool> g_emit_stream{false};
std::atomic<bool> g_landscape_seen{false};
std::atomic<bool> g_output_broken{false};
std::atomic<bool> g_warned_non_finite{false};

std::FILE *g_out = nullptr;
std::mutex g_out_mutex;

std::mutex g_gloves_mutex;
std::vector<std::pair<uint32_t, Side>> g_gloves;
std::unordered_map<uint32_t, Side> g_glove_sides;

const char *kUsage =
    "usage: manus-bridge [--mode integrated|local|remote] [--host-index N] "
    "[--list] [--help]\n"
    "Powered by Manus\n";

const char *kHelp =
    "Stream Manus glove ergonomics data to stdout as JSON lines.\n"
    "Powered by Manus\n"
    "\n"
    "usage: manus-bridge [--mode integrated|local|remote] [--host-index N] "
    "[--list] [--help]\n"
    "\n"
    "  --mode MODE     local: Manus Core on this PC (default)\n"
    "                  remote: Manus Core on the network\n"
    "                  integrated: no Manus Core\n"
    "  --host-index N  the Manus Core host to use, local and remote mode "
    "(default 0)\n"
    "  --list          print the gloves, then exit\n"
    "  -h, --help      print this help, then exit\n"
    "\n"
    "Uses the Manus SDK, which you get from Manus.\n";

void on_stop_signal(int) { g_stop_signal = 1; }

bool stop_requested() { return g_stop_signal != 0 || g_output_broken.load(); }

const char *side_name(Side side) {
  switch (side) {
  case Side::Side_Left:
    return "left";
  case Side::Side_Right:
    return "right";
  default:
    return nullptr;
  }
}

const char *mode_name(Mode mode) {
  switch (mode) {
  case Mode::Integrated:
    return "integrated";
  case Mode::Local:
    return "local";
  case Mode::Remote:
    return "remote";
  }
  return "?";
}

void write_line(const std::string &line) {
  std::lock_guard<std::mutex> lock(g_out_mutex);
  if (g_output_broken.load())
    return;
  if (std::fputs(line.c_str(), g_out) == EOF ||
      std::fputc('\n', g_out) == EOF || std::fflush(g_out) == EOF)
    g_output_broken.store(true);
}

std::optional<Side> glove_side(uint32_t glove_id) {
  std::lock_guard<std::mutex> lock(g_gloves_mutex);
  const auto it = g_glove_sides.find(glove_id);
  if (it == g_glove_sides.end())
    return std::nullopt;
  return it->second;
}

void on_connected(const ManusHost *const) {
  g_connected.store(true);
  if (g_emit_stream.load())
    write_line(R"({"event":"connected"})");
}

void on_disconnected(const ManusHost *const) {
  if (!g_connected.exchange(false))
    return;
  std::cerr << "manus-bridge: disconnected from Manus Core\n";
  if (g_emit_stream.load()) {
    write_line(R"({"event":"disconnected"})");
    g_connection_lost.store(true);
  }
}

void on_landscape(const Landscape *const landscape) {
  if (!landscape)
    return;
  std::vector<std::pair<uint32_t, Side>> gloves;
  std::unordered_map<uint32_t, Side> sides;

  const DeviceLandscape &devices = landscape->gloveDevices;
  const uint32_t glove_count =
      std::min<uint32_t>(devices.gloveCount, MAX_NUMBER_OF_GLOVES);
  for (uint32_t i = 0; i < glove_count; ++i) {
    const GloveLandscapeData &glove = devices.gloves[i];
    gloves.emplace_back(glove.id, glove.side);
    if (glove.id != 0 && side_name(glove.side))
      sides[glove.id] = glove.side;
  }

  const UserLandscape &users = landscape->users;
  const uint32_t user_count = std::min<uint32_t>(users.userCount, MAX_USERS);
  for (uint32_t i = 0; i < user_count; ++i) {
    const UserLandscapeData &user = users.users[i];
    if (user.leftGloveID != 0)
      sides.emplace(user.leftGloveID, Side::Side_Left);
    if (user.rightGloveID != 0)
      sides.emplace(user.rightGloveID, Side::Side_Right);
  }

  {
    std::lock_guard<std::mutex> lock(g_gloves_mutex);
    g_gloves = std::move(gloves);
    g_glove_sides = std::move(sides);
  }
  g_landscape_seen.store(true);
}

// Values per side: ErgonomicsData::data[base + i] for i = 0..19, with base 0
// for a left glove and 20 for a right glove. The order is ErgonomicsDataType:
// the thumb as CMC spread, CMC stretch, MCP stretch, IP stretch, then index,
// middle, ring, pinky, each as MCP spread, MCP stretch, PIP stretch, DIP
// stretch. Units are degrees. The other half of the 40-value array holds no
// live data for that glove.
void on_ergonomics(const ErgonomicsStream *const stream) {
  if (!stream || !g_emit_stream.load())
    return;
  const uint32_t count =
      std::min<uint32_t>(stream->dataCount, MAX_NUMBER_OF_ERGONOMICS_DATA);
  for (uint32_t i = 0; i < count; ++i) {
    const ErgonomicsData &data = stream->data[i];
    if (data.isUserID || data.id == 0)
      continue;
    const std::optional<Side> side = glove_side(data.id);
    if (!side)
      continue;

    const size_t base = (*side == Side::Side_Right) ? kRightBase : kLeftBase;
    const float *values = data.data + base;
    if (!std::all_of(values, values + kValuesPerSide,
                     [](float v) { return std::isfinite(v); })) {
      if (!g_warned_non_finite.exchange(true))
        std::cerr << "manus-bridge: dropped an ergonomics frame with a "
                     "non-finite value (glove "
                  << data.id << "); later drops are not reported\n";
      continue;
    }

    std::string line = "{\"side\":\"";
    line += side_name(*side);
    line += "\",\"glove_id\":";
    line += std::to_string(data.id);
    line += ",\"ergonomics_deg\":[";
    char number[32];
    for (size_t j = 0; j < kValuesPerSide; ++j) {
      std::snprintf(number, sizeof(number), "%.9g",
                    static_cast<double>(values[j]));
      if (j > 0)
        line += ',';
      line += number;
    }
    line += "]}";
    write_line(line);
  }
}

std::optional<Options> parse_options(int argc, char **argv) {
  Options options;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    const bool has_value = i + 1 < argc;
    if (arg == "--list") {
      options.list = true;
    } else if (arg == "-h" || arg == "--help") {
      options.help = true;
    } else if (arg == "--mode" && has_value) {
      const std::string value = argv[++i];
      if (value == "integrated")
        options.mode = Mode::Integrated;
      else if (value == "local")
        options.mode = Mode::Local;
      else if (value == "remote")
        options.mode = Mode::Remote;
      else {
        std::cerr << "manus-bridge: unknown mode '" << value
                  << "' (use integrated, local or remote)\n";
        return std::nullopt;
      }
    } else if (arg == "--host-index" && has_value) {
      const std::string value = argv[++i];
      char *end = nullptr;
      const unsigned long index = std::strtoul(value.c_str(), &end, 10);
      if (value.empty() || value[0] == '-' || *end != '\0' ||
          index > UINT32_MAX) {
        std::cerr << "manus-bridge: --host-index needs a number >= 0, got '"
                  << value << "'\n";
        return std::nullopt;
      }
      options.host_index = static_cast<uint32_t>(index);
    } else {
      std::cerr << "manus-bridge: unknown or incomplete argument '" << arg
                << "'\n";
      return std::nullopt;
    }
  }
  return options;
}

bool check_mode(const Options &options) {
  if (options.mode == Mode::Integrated && options.host_index) {
    std::cerr << "manus-bridge: --host-index is not used in integrated mode\n";
    return false;
  }
  return true;
}

bool init_sdk(Mode mode) {
  const SDKReturnCode rc = (mode == Mode::Integrated)
                               ? CoreSdk_InitializeIntegrated()
                               : CoreSdk_InitializeCore();
  if (rc != SDKReturnCode::SDKReturnCode_Success) {
    std::cerr << "manus-bridge: Manus SDK init failed (code "
              << static_cast<int>(rc) << ")\n";
    return false;
  }

  const std::pair<const char *, SDKReturnCode> registrations[] = {
      {"connect", CoreSdk_RegisterCallbackForOnConnect(on_connected)},
      {"disconnect", CoreSdk_RegisterCallbackForOnDisconnect(on_disconnected)},
      {"landscape", CoreSdk_RegisterCallbackForLandscapeStream(on_landscape)},
      {"ergonomics",
       CoreSdk_RegisterCallbackForErgonomicsStream(on_ergonomics)},
  };
  for (const auto &[name, code] : registrations) {
    if (code != SDKReturnCode::SDKReturnCode_Success) {
      std::cerr << "manus-bridge: cannot register the " << name
                << " callback (code " << static_cast<int>(code) << ")\n";
      return false;
    }
  }

  CoordinateSystemVUH vuh{};
  CoordinateSystemVUH_Init(&vuh);
  vuh.handedness = Side::Side_Right;
  vuh.up = AxisPolarity::AxisPolarity_PositiveZ;
  vuh.view = AxisView::AxisView_XFromViewer;
  vuh.unitScale = 1.0f;
  const SDKReturnCode coord_rc =
      CoreSdk_InitializeCoordinateSystemWithVUH(vuh, true);
  if (coord_rc != SDKReturnCode::SDKReturnCode_Success) {
    std::cerr << "manus-bridge: coordinate system setup failed (code "
              << static_cast<int>(coord_rc)
              << "); Manus Core rejects a connection without it\n";
    return false;
  }
  return true;
}

bool connect_to_host(const Options &options, std::string &last_reason) {
  const auto report = [&last_reason](const std::string &reason) {
    if (reason != last_reason)
      std::cerr << "manus-bridge: " << reason << "; retrying\n";
    last_reason = reason;
  };

  if (options.mode == Mode::Integrated) {
    ManusHost host{};
    ManusHost_Init(&host);
    const SDKReturnCode rc = CoreSdk_ConnectToHost(host);
    if (rc != SDKReturnCode::SDKReturnCode_Success)
      report("integrated connect rejected (code " +
             std::to_string(static_cast<int>(rc)) + ")");
    return rc == SDKReturnCode::SDKReturnCode_Success;
  }

  const bool loopback = options.mode == Mode::Local;
  const SDKReturnCode look_rc =
      CoreSdk_LookForHosts(kHostWaitSeconds, loopback);
  if (look_rc != SDKReturnCode::SDKReturnCode_Success) {
    report("host discovery failed (code " +
           std::to_string(static_cast<int>(look_rc)) + ")");
    return false;
  }

  uint32_t count = 0;
  CoreSdk_GetNumberOfAvailableHostsFound(&count);
  if (count == 0) {
    report(loopback ? "no Manus Core found on this PC"
                    : "no Manus Core found on the network");
    return false;
  }

  const uint32_t index = options.host_index.value_or(0);
  if (index >= count) {
    report("host index " + std::to_string(index) + " not found (" +
           std::to_string(count) + " host(s) found)");
    return false;
  }

  std::vector<ManusHost> hosts(count);
  CoreSdk_GetAvailableHostsFound(hosts.data(), count);
  const ManusHost &host = hosts[index];
  std::cerr << "manus-bridge: connecting to host " << index << ": "
            << host.hostName << " (" << host.ipAddress << "), Manus Core "
            << host.manusCoreVersion.major << "." << host.manusCoreVersion.minor
            << "." << host.manusCoreVersion.patch << "\n";

  const SDKReturnCode rc = CoreSdk_ConnectToHost(host);
  if (rc != SDKReturnCode::SDKReturnCode_Success)
    report("connect rejected (code " + std::to_string(static_cast<int>(rc)) +
           ")");
  return rc == SDKReturnCode::SDKReturnCode_Success;
}

template <typename Done>
bool wait_until(const Clock::time_point deadline, const Done &done) {
  while (!done()) {
    if (stop_requested() || Clock::now() >= deadline)
      return false;
    std::this_thread::sleep_for(kPollInterval);
  }
  return true;
}

ConnectResult connect_with_retry(const Options &options) {
  const Clock::time_point deadline = Clock::now() + kConnectTimeout;
  std::string last_reason;
  while (!stop_requested() && Clock::now() < deadline) {
    if (!connect_to_host(options, last_reason)) {
      wait_until(std::min(deadline, Clock::now() + kRetryDelay),
                 [] { return false; });
      continue;
    }

    const Clock::time_point handshake_deadline =
        std::min(deadline, Clock::now() + kHandshakeTimeout);
    if (wait_until(handshake_deadline, [] { return g_connected.load(); }))
      return ConnectResult::Connected;
    if (stop_requested())
      break;

    std::cerr << "manus-bridge: connect accepted, but the session did not "
                 "start; restarting the SDK\n";
    CoreSdk_ShutDown();
    g_connected.store(false);
    g_connection_lost.store(false);
    if (!init_sdk(options.mode))
      return ConnectResult::Failed;
  }
  if (stop_requested())
    return ConnectResult::Stopped;

  std::cerr << "manus-bridge: cannot connect within " << kConnectTimeout.count()
            << " s in " << mode_name(options.mode) << " mode";
  if (!last_reason.empty())
    std::cerr << " (last error: " << last_reason << ")";
  std::cerr << ". "
            << (options.mode == Mode::Integrated
                    ? "Check that the Manus dongle is plugged in and that "
                      "this user has USB access to it."
                    : "Check that Manus Core runs and is reachable.")
            << "\n";
  return ConnectResult::Failed;
}

std::vector<std::pair<uint32_t, Side>> listed_gloves() {
  std::lock_guard<std::mutex> lock(g_gloves_mutex);
  std::vector<std::pair<uint32_t, Side>> gloves;
  for (const auto &[id, side] : g_gloves) {
    const auto it = g_glove_sides.find(id);
    gloves.emplace_back(id, it == g_glove_sides.end() ? side : it->second);
  }
  return gloves;
}

bool has_both_sides(const std::vector<std::pair<uint32_t, Side>> &gloves) {
  const auto has_side = [&gloves](Side wanted) {
    return std::any_of(
        gloves.begin(), gloves.end(),
        [wanted](const auto &glove) { return glove.second == wanted; });
  };
  return has_side(Side::Side_Left) && has_side(Side::Side_Right);
}

int run_list() {
  wait_until(Clock::now() + kListTimeout,
             [] { return has_both_sides(listed_gloves()); });
  if (stop_requested())
    return 0;
  if (!g_landscape_seen.load()) {
    std::cerr << "manus-bridge: no glove landscape received within "
              << kListTimeout.count() << " s\n";
    return 1;
  }

  const std::vector<std::pair<uint32_t, Side>> gloves = listed_gloves();
  if (gloves.empty())
    std::cerr << "manus-bridge: no gloves found\n";
  for (const auto &[id, side] : gloves) {
    const char *name = side_name(side);
    if (!name) {
      std::cerr << "manus-bridge: glove " << id << " has no known side\n";
      continue;
    }
    write_line("{\"event\":\"glove\",\"glove_id\":" + std::to_string(id) +
               ",\"side\":\"" + name + "\"}");
  }
  return g_output_broken.load() ? 1 : 0;
}

int run_stream() {
  wait_until(Clock::time_point::max(), [] { return g_connection_lost.load(); });
  if (g_connection_lost.load()) {
    std::cerr << "manus-bridge: lost the connection to Manus; stopping\n";
    return 3;
  }
  if (g_output_broken.load()) {
    std::cerr << "manus-bridge: stdout is closed; stopping\n";
    return 1;
  }
  return 0;
}

bool redirect_stdout_to_stderr() {
  const int protocol_fd = dup(STDOUT_FILENO);
  if (protocol_fd < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0)
    return false;
  g_out = fdopen(protocol_fd, "w");
  return g_out != nullptr;
}

} // namespace

int main(int argc, char **argv) {
  if (!redirect_stdout_to_stderr()) {
    std::cerr << "manus-bridge: cannot set up stdout\n";
    return 1;
  }

  const std::optional<Options> options = parse_options(argc, argv);
  if (!options) {
    std::cerr << kUsage;
    return 2;
  }
  if (options->help) {
    std::fputs(kHelp, g_out);
    std::fflush(g_out);
    return 0;
  }
  if (!check_mode(*options))
    return 2;

  std::signal(SIGINT, on_stop_signal);
  std::signal(SIGTERM, on_stop_signal);
  std::signal(SIGPIPE, SIG_IGN);

  g_emit_stream.store(!options->list);
  if (!init_sdk(options->mode)) {
    CoreSdk_ShutDown();
    return 1;
  }

  int exit_code = 1;
  switch (connect_with_retry(*options)) {
  case ConnectResult::Connected:
    exit_code = options->list ? run_list() : run_stream();
    break;
  case ConnectResult::Stopped:
    exit_code = 0;
    break;
  case ConnectResult::Failed:
    exit_code = 1;
    break;
  }

  g_emit_stream.store(false);
  CoreSdk_ShutDown();
  return exit_code;
}
