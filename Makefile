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
    # On Windows "python3" is usually only the Microsoft Store stub
    PYTHON ?= python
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
    PYTHON ?= python3
endif

PIP ?= $(PYTHON) -m pip

.PHONY: help samples scenario-coroutine app-distributed app-synchronous run-apps clean install test test-verbose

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
	@echo "  clean              - Clean build artifacts"

# Run samples
samples: scenario-coroutine app-distributed app-synchronous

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
