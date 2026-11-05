# SPE-261: Edge AI Inference Accelerator as a Queueing Network

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/205Asura/SPE-261/blob/main/docs/design/SPE_AI_Accelerator_Design.ipynb)

This is our assignment for **System Performance Evaluation** (HCMUT, HK261), *The Queuing Systems-based Performance Evaluation Project*. We model an edge AI inference accelerator (an NPU on a PCIe card) as an open queueing network. We will evaluate it with a simulator built on the lecturer's `bkitevsim` framework.

**Status:** Phase 1 (system design, steps 1–7) is written in the notebook. Phase 2 (implementation, experiments and validation) has not started.

## The model

| Component | Queue model |
|---|---|
| Input DMA (2 engines, 16-entry staging ring) | M/M/c/K. Rejects requests when full and drops stale real-time requests. |
| Job slots (10) | M/M/n/n. A request that finds no free slot is lost. |
| Tensor engine (2 cores) | M/M/c |
| Vector unit | M/M/1 |
| SFU (4-entry FIFO) | M/M/1/K. Runs an approximate op when full. |
| Inter-layer stage | M/M/∞ |
| Output DMA | M/M/1 |

Jobs move between the tensor engine, vector unit and SFU according to the transition matrix Δ. After the inter-layer stage, a job starts another layer group with probability δ_back = 0.75; otherwise it goes to the output DMA. Times are in ms, and the baseline arrival rate is λ = 0.2 requests/ms. All parameters are in notebook §2.4.

## Working on the notebook

- **Open:** use the Colab badge above. The repo is private, so allow Colab to access private GitHub repos when it asks.
- **Save:** in Colab, use **File → Save a copy in GitHub** and choose this repo and `main`. Alternatively, download the `.ipynb` and commit it.
- **Live co-editing:** a notebook opened from GitHub is a private copy for each person. To edit at the same time, share one Drive copy of the notebook (Colab **Share** button), and have a single person save it back to this repo.

