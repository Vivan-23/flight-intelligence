# Recovery experiment

These experiments run in a disposable container using a deterministic fake V5 predictor. They do not modify the running simulation or prove live crash recovery.

`test_recovery_experiment.py` restores a rolling V5-like state, replays a saved tick with a deterministic event ID and compares the next output with an uninterrupted run. `test_checkpoint.py` covers atomic replacement and restoration, and `test_replay_events.py` checks stable message IDs.

On the local machine a single 200-flight synthetic snapshot was 1.31 MiB, with 0.8 ms capture, 77.3 ms write and 54.0 ms read. These figures are indicative only, not a throughput guarantee or a benchmark of 4,000 active flights.

The live worker is not integrated. Command/database transactions, replay after partial publication, model RNG state, storage persistence and graceful shutdown require further design and integration tests before deployment. Existing runs have no checkpoint and cannot be restored exactly from database telemetry alone.

A separate CPU run loaded the real V5 notebook and GRU model with TabPFN training reduced from 5,000 to 200 examples. After one real prediction, the checkpoint restored the next cached-prediction tick exactly for latitude, longitude, altitude, speed, vertical rate and heading (absolute differences 0.0). This is a one-flight, one-tick check using the same loaded model instances; it does not validate full-sized training, model reload across processes, a fresh TabPFN inference after restore, or the database and queue recovery protocol.

