# Copyright (C) 2026 pdnguyen of HCMC University of Technology VNU-HCM
#
# BKsyspeEvsim release
# Source Code License Grant: The authors hereby grant to Licensee
# personal permission to use and modify the Licensed Source Code
# for the sole purpose of studying while attending the course CO3007.
#
# Makefile for BkSys - BkiTevSim Simulation Framework
#

# ---------------------------------------------------------------------------
# Cross-platform setup: the recipes below are POSIX shell, so make must run
# them with sh/bash on every OS.
#  - Linux/macOS: make uses /bin/sh by default, nothing to do.
#  - Windows inside Git Bash / MSYS2 (MSYSTEM is set): make already finds sh.
#  - Windows from PowerShell/cmd: native GNU make (GnuWin32, choco, scoop,
#    winget) falls back to cmd.exe when no sh.exe is on PATH, so we point
#    SHELL at Git for Windows' bash.
#    Git installed elsewhere?  make <target> GIT_BASH=D:/Tools/Git/bin/bash.exe
# ---------------------------------------------------------------------------
ifeq ($(OS),Windows_NT)
    # uv picks the interpreter from .python-version on every OS
    PYTHON ?= uv run python
    ifndef MSYSTEM
        empty :=
        space := $(empty) $(empty)
        # $(wildcard) needs spaces escaped; '?' keeps a found path as one word
        winpath_esc = $(subst $(space),\$(space),$(subst \,/,$(1)))
        find_file = $(subst $(space),?,$(wildcard $(call winpath_esc,$(1))))
        # Git for Windows install locations, checked in this order:
        #   installer / winget Git.Git / choco git: C:\Program Files\Git
        #   installer / winget, per-user scope:     %LOCALAPPDATA%\Programs\Git
        #   scoop, custom root ($SCOOP set):         %SCOOP%\apps\git\current
        #   scoop, default per-user root:            %USERPROFILE%\scoop\apps\git\current
        #   scoop --global (custom / default root):  %SCOOP_GLOBAL% or C:\ProgramData\scoop
        GIT_BASH ?= $(subst ?,$(space),$(firstword \
            $(call find_file,C:/Program Files/Git/bin/bash.exe) \
            $(call find_file,$(LOCALAPPDATA)/Programs/Git/bin/bash.exe) \
            $(if $(SCOOP),$(call find_file,$(SCOOP)/apps/git/current/bin/bash.exe)) \
            $(call find_file,$(USERPROFILE)/scoop/apps/git/current/bin/bash.exe) \
            $(if $(SCOOP_GLOBAL),$(call find_file,$(SCOOP_GLOBAL)/apps/git/current/bin/bash.exe)) \
            $(call find_file,C:/ProgramData/scoop/apps/git/current/bin/bash.exe)))
        ifeq ($(call find_file,$(GIT_BASH)),)
            $(error Git Bash not found. Install Git for Windows, run make from Git Bash or WSL, or pass GIT_BASH=<path to bash.exe>)
        endif
        SHELL := $(GIT_BASH)
        # Simple recipe lines (no shell operators) are run directly by make,
        # without the shell, so the GNU tools (rm, find, timeout...) must also
        # be first on PATH, ahead of Windows' own find.exe and timeout.exe.
        export PATH := $(subst /bin/bash.exe,/usr/bin,$(GIT_BASH));$(PATH)
    endif
else
    PYTHON ?= uv run python
endif

PIP ?= uv pip

.PHONY: help verify measure warmup compute-first simulate validate analyze pipeline samples scenario-coroutine app-distributed app-synchronous run-apps clean clean-all report clean-report clean-report-all install test test-verbose

# Default target
help:
	@echo "BkSys - BkiTevSim Simulation Framework"
	@echo ""
	@echo "Usage: make <target>"
	@echo ""
	@echo "  samples            - Run all sample apps"
	@echo "  scenario-coroutine - Run coroutine network simulation scenario"
	@echo "  app-distributed    - Run distributed sequential dispatcher app"
	@echo "  app-synchronous    - Run simple synchronous app (no asyncio)"
	@echo "  run-apps           - Run a specific app (EXAMPLE=module_name)"
	@echo "  test               - Unit tests (framework fixes, model, analysis, protocol)"
	@echo "  verify             - Phase 2 step 6a: simulation model vs formulas"
	@echo "  measure PHASE=1|2  - Measure the real systems (do not use the PC meanwhile)"
	@echo "  warmup PHASE=..    - Transient check of the measurements (moving average, pe7)"
	@echo "  compute-first ..   - Evidence for the CPU queue order of asyncio and Loom"
	@echo "  simulate PHASE=..  - Calibrate and simulate every measured cell"
	@echo "  validate PHASE=..  - Simulation vs measurements"
	@echo "  analyze PHASE=..   - Tables, effects / ANOVA, figures"
	@echo "  pipeline PHASE=..  - measure + simulate + validate + analyze"
	@echo "  clean              - Clean build artifacts"
	@echo "  report             - Build report/main.pdf with latexmk (aux files in report/build/)"
	@echo "  clean-report       - Remove LaTeX auxiliary files in report/ (keeps main.pdf)"
	@echo "  clean-report-all   - Same, and also remove report/main.pdf"
	@echo "  clean-all          - clean + clean-report-all (remove everything that is built)"

# Run samples
samples: scenario-coroutine app-distributed app-synchronous

# IS_FIXED=1 runs the team's bkitevsim fixes, unset/0 runs the instructor's original code
# (see bkitevsim/fixes.py). Works on every target, e.g. `make scenario-coroutine IS_FIXED=1`.
export IS_FIXED

# Component tests of the bkitevsim fixes (each bug: original shows it, fixed does not)
test:
	$(PYTHON) -m unittest discover -s tests -v

# Phase 2 pipeline (docs/phase2/README.md). PHASE=1 or 2 (default 2).
PHASE ?= 2
verify:              ## step 6a: simulation model vs queueing formulas (~1 min)
	$(PYTHON) -m evaluation.experiments.verify_simulator
measure:             ## step 8: real-system campaign, resumable (phase 1 ~15 min, phase 2 ~1.5 h)
	$(PYTHON) -m evaluation.experiments.run_measurements --phase $(PHASE)
warmup:              ## transient removal check: moving average of replications (pe7)
	$(PYTHON) -m evaluation.experiments.check_warmup --phase $(PHASE)
compute-first:       ## does a waiting compute go before a waiting read? (asyncio, Loom)
	$(PYTHON) -m evaluation.experiments.check_compute_first --phase $(PHASE)
simulate:            ## calibrate on the lowest lambda, simulate every measured cell
	$(PYTHON) -m evaluation.experiments.run_simulations --phase $(PHASE)
validate:            ## step 6b: simulation vs measurements (paired CI, +-10%)
	$(PYTHON) -m evaluation.experiments.validate_model --phase $(PHASE)
analyze:             ## step 9: cells with CI, 2^3 effects / ANOVA, figures
	$(PYTHON) -m evaluation.experiments.analyze_results --phase $(PHASE)
pipeline: measure warmup compute-first simulate validate analyze

# Run coroutine event loop example (network simulation)
scenario-coroutine:
	@echo "Running coroutine network simulation example..."
	timeout 10 $(PYTHON) -m scenarios.coroutine_network_sim || true

# Run distributed sequential dispatcher app
app-distributed:
	@echo "Running distributed sequential dispatcher app..."
	timeout 30 $(PYTHON) -m apps.distributed_sequential_app || true

# Run simple synchronous app (no asyncio)
app-synchronous:
	@echo "Running simple synchronous app..."
	timeout 10 $(PYTHON) -m apps.synchronous_sequential_app || true

# Run a specific example by module name (e.g., make run-apps EXAMPLE=coroutine_network_sim)
run-apps:
	@if [ -z "$(EXAMPLE)" ]; then \
		echo "Usage: make run-apps EXAMPLE=<module_name>"; \
		echo "Available apps: scenarios.coroutine_network_sim, apps.distributed_sequential_app, apps.synchronous_sequential_app"; \
		exit 1; \
	fi
	@echo "Running example: $(EXAMPLE)..."
	$(PYTHON) -m $(EXAMPLE)

# Clean build artifacts
clean:
	rm -rf .pytest_cache/
	rm -rf __pycache__/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true

# Clean the LaTeX report. latexmk only puts auxiliary files in report/build/
# when it is started inside report/ (it reads report/.latexmkrc from the
# directory it starts in). A build started elsewhere, e.g.
# "latexmk -cd report/main.tex" from the repo root, leaves them next to the
# sources, and "latexmk -C" does not remove those, so delete them by name.
REPORT_DIR := report

# Build the report from the repo root. latexmk must start inside report/ to
# read report/.latexmkrc, so cd there first instead of using "latexmk -cd".
report:
	cd $(REPORT_DIR) && latexmk

clean-report:
	rm -rf $(REPORT_DIR)/build
	find $(REPORT_DIR) -type f \( -name '*.aux' -o -name '*.bbl' -o -name '*.bcf' \
		-o -name '*.blg' -o -name '*.fdb_latexmk' -o -name '*.fls' -o -name '*.lof' \
		-o -name '*.log' -o -name '*.lot' -o -name '*.out' -o -name '*.run.xml' \
		-o -name '*.toc' -o -name '*.xdv' -o -name '*.synctex(busy)' \) -delete

clean-report-all: clean-report
	rm -f $(REPORT_DIR)/main.pdf $(REPORT_DIR)/main.synctex.gz

# Everything that is built: Python caches and the whole report output.
# evaluation/results/*.csv are committed experiment data, not build output, so they stay.
clean-all: clean clean-report-all
