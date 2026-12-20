# R00 evidence · initial local qualification

On the development Linux environment (Python 3.12.16), the CPU-only deterministic generation and independent scalar verification produced the following request-pinned receipts (64×36, 12 fps, seed 369).

| Duration | Frames | Receipt body SHA-256 |
|---|---:|---|
| 3 s | 36 | `59fcde49867ee9d3ee2f70ec700207ba7f77a41769c95030d8db320a5806e7f2` |
| 6 s | 72 | `3328668feb7f8cc8f3e63b45286b19694d53fcb6788e747e9073aa74d6061603` |

Two fresh 3-second CLI runs produced byte-identical entire output directories. The reference digests are locked into regression tests. Run `python -m unittest discover -s tests -v` and the CLI commands in README to reproduce. All frames are procedural CPU RGB patterns, not model output or encoded media. Windows CI and WaveLab hardware execution are separate acceptance scopes. No GPU, model weights, external inference, downloads, paid services, or private assets were used in testing. No production deployment.
