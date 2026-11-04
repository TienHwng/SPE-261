# SPE-261: Edge AI Inference Accelerator as a Queueing Network

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/205Asura/SPE-261/blob/main/SPE_AI_Accelerator_Design.ipynb)

This is our assignment for **System Performance Evaluation** (HCMUT, HK261), *The Queuing Systems-based Performance Evaluation Project*. We model an edge AI inference accelerator (an NPU on a PCIe card) as an open queueing network. We will evaluate it with a simulator built on the lecturer's `bkitevsim` framework.

**Status:** Phase 1 (system design, steps 1–7) is written in the notebook. Phase 2 (implementation, experiments and validation) has not started.

## Files

| File | Contents |
|---|---|
| `SPE_AI_Accelerator_Design.ipynb` | The report. Sections 1–2 (team and system design) are written. Sections 3–5 are Phase 2 placeholders. |
| `SPE_AI_Accelerator_architecture.drawio` | Editable source of the architecture diagram (Figure 1). |
| `SPE_AI_Accelerator_architecture.png` | Rendered Figure 1, also embedded in the notebook. |
| `report/` | The LaTeX report for the Phase 1 submission (`Spe-Ass-Spec-<GroupName>.pdf`). It contains the same design as notebook §1–§3.1. |

## The Phase 1 report

- `report/main.tex` holds the preamble, the title page and the list of `\input` lines. Each section is a separate file in `report/section/`: `introduction`, `goals-system`, `services-outcomes`, `metrics`, `parameters`, `factors`, `evaluation-technique`, `workload`, `simulator-design` and `references`.
- `report/images/SPE_AI_Accelerator_architecture.png` is a copy of Figure 1. Copy the PNG again whenever the diagram changes.
- Before submitting, fill in the group name and the students on the title page (`main.tex`) and in the team tables (`section/introduction.tex`). Both places are marked with `TODO`.
- Build the PDF from inside `report/` with `latexmk -pdf main.tex`, then rename the PDF to `Spe-Ass-Spec-<GroupName>.pdf`.
- When the design in the notebook changes, change the matching section file as well, because the two are not linked.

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
- **Figure 1:** the image is stored inline as base64 in its own cell (`c02_fig`), because Colab doesn't display cell attachments. To change it:
  1. Edit the `.drawio` file in draw.io.
  2. Export the PNG.
  3. Replace the base64 in that cell.
