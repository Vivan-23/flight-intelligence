# Recovery experiment

These experiments run in a disposable container using a deterministic fake V5 predictor. They do not modify the running simulation or prove live crash recovery.

`test_recovery_experiment.py` restores a rolling V5-like state, replays a saved tick with a deterministic event ID and compares the next output with an uninterrupted run. `test_checkpoint.py` covers atomic replacement and restoration, and `test_replay_events.py` checks stable message IDs.

On the local machine a single 200-flight synthetic snapshot was 1.31 MiB, with 0.8 ms capture, 77.3 ms write and 54.0 ms read. These figures are indicative only, not a throughput guarantee or a benchmark of 4,000 active flights.

The live worker is not integrated. Command/database transactions, replay after partial publication, model RNG state, storage persistence and graceful shutdown require further design and integration tests before deployment. Existing runs have no checkpoint and cannot be restored exactly from database telemetry alone.
