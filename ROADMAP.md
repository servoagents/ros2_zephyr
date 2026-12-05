# Project status

`ros2_zephyr` supports fixed-size ROS 2 C pub/sub deployments on the targets
listed in the README. The default Cyclone integration uses POSIX DDSRT
services. Zephyr-native synchronization is opt-in and retains POSIX threads.

## Known limits

- The tested ESP32-S3 compiler TLS implementation aliases storage across
  threads. Native DDSRT threading is unsupported on that toolchain; see
  [the hardware probe](docs/compiler-tls.md).
- The native reader/writer lock prefers waiting writers and has not been
  qualified for nested reads behind a queued writer.
- Services, actions, general variable-size messages, DDS Security and
  extended graph APIs are outside the current embedded profile.
- Static resource admission does not replace runtime stack and heap
  measurements on each board and workload.

## Planned work

1. Keep fresh builds working. A5 has passed ten graceful peer restarts on C6;
   see the [measurements and restart procedure](docs/esp32c6-a5.md).
2. Test abrupt peer termination and actual Wi-Fi loss separately. Measure
   recovery, stack margins and heap fragmentation before changing reservations.
3. Prepare independent upstream correctness fixes, starting with Cyclone's
   truncated log termination. Treat partial-magazine reuse as a measured
   memory/locking trade-off, not an unconditional performance improvement.
4. Once recovery works, compare A5 with micro-ROS on the same board, workload
   and network. Report command freshness, recovery time and memory alongside
   latency. Other backends follow when they answer a concrete user question.

Native DDSRT threading remains exploratory. Any replacement for the current
POSIX workers needs isolated compiler TLS, explicit ownership and join behavior,
and a measured benefit. The S3 TLS investigation is separate from the C6 path.
