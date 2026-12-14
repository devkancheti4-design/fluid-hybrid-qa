# Query-Ready Hybrid Compression (FluidGraph + FluidCompressor)

Zero-GPU neuro-symbolic knowledge distillation: compressing 1 GB of raw Wikipedia (enwik9) into a 5.7 MB deterministic relational-and-vector Map + indexed 64 KB .flz cold blocks that answers structural, multi-hop, and granular factual questions with 95%–100% accuracy.

## Verified Benchmark Scorecard (enwik9 — 958 MB)

| Architecture | Storage Footprint | Topology Latency | Overall Accuracy (20 Tasks) | Granular Date/Quote Recall |
| :--- | :--- | :--- | :--- | :--- |
| Raw enwik9 Scan | 958 MB | 1,760.2 ms | 20 / 20 (100%) | 10 / 10 (100%) |
| Map-Only (skeleton.flz) | 5.7 MB (168x smaller) | 0.04 – 0.34 ms | 9 / 20 (45%) | 0 / 10 (0%) |
| Hybrid (5.7 MB Map + .flz Lookup) | 5.7 MB Map + cold .flz | 0.04 – 0.34 ms + block read | 19 / 20 (95%) | 10 / 10 (100%) |

## One-Command Reproduction

```bash
pip install fluidgraph
python3 benchmark.py --dataset enwik9
```
Use `--dataset enwik8` for a fast 30-second run on the 100 MB slice.
