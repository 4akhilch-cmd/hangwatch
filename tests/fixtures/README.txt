Test fixtures for Hangwatch:

- broken_ifs.build: copy of samples/demo_live/ifs.build with libslog2 lines
  removed to verify missing DT_NEEDED library detection.
- hangwatchd_mutex.json: hand-written fixture following the hangwatchd JSON
  schema with a 2-thread pthread mutex deadlock cycle (worker_a <-> worker_b)
  for testing mutex deadlock detection until real on-target captures exist.
