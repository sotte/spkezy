# branding Specification

## Purpose
Keep the spkezy name consistent across documentation, commands and IPC while preserving upstream model names.

## Requirements
### Requirement: Project name must be "spkezy"

All user-facing documentation, configuration files, and code comments SHALL refer to the project as "spkezy" (lowercase) rather than "Parakeet Dictation".

#### Scenario: User reads README.md

- **WHEN** a reader opens README.md
- **THEN** the introduction names spkezy, explains the name and identifies the default model

#### Scenario: Developer reads pyproject.toml

- **WHEN** a developer reads `pyproject.toml`
- **THEN** the package name is `spkezy` and the description names the project and its models

### Requirement: Modules must live under the "spkezy" package

All Python runtime modules SHALL live under the `spkezy/` package directory for consistency and clarity.

#### Scenario: User lists Python package files

- **WHEN** a developer lists the Python source files
- **THEN** all runtime modules are in `spkezy/`

#### Scenario: Developer imports stats module in __main__.py

- **WHEN** `__main__.py` imports the stats module
- **THEN** the import uses the `spkezy` namespace

### Requirement: IPC socket must use "spkezy-daemon.sock" naming

The Unix socket for daemon communication SHALL be named `spkezy-daemon.sock` to match project branding.

#### Scenario: Daemon starts and creates socket

- **WHEN** the daemon starts without a socket override
- **THEN** it uses `spkezy-daemon.sock` in the runtime directory or `/tmp`

#### Scenario: Client connects to daemon

- **WHEN** the client connects to the daemon
- **THEN** it uses the shared socket path helper

### Requirement: AI model references must remain "Parakeet TDT"

References to the underlying NVIDIA NeMo model SHALL preserve "Parakeet" naming since that's the official model identifier.

#### Scenario: Documentation mentions the AI model

- **WHEN** documentation names the default model
- **THEN** it uses “Parakeet TDT 0.6B v3”

#### Scenario: Code downloads model from Hugging Face

- **WHEN** the daemon downloads Parakeet from Hugging Face
- **THEN** it requests `nvidia/parakeet-tdt-0.6b-v3`

### Requirement: Makefile commands must reference correct filenames

All Makefile targets SHALL invoke renamed Python modules with correct paths.

#### Scenario: User runs "make daemon"

- **WHEN** someone runs `make daemon`
- **THEN** Make runs `spkezy-daemon`

#### Scenario: User runs "make toggle"

- **WHEN** someone runs `make toggle`
- **THEN** Make runs `spkezy toggle`

#### Scenario: User runs "make stats"

- **WHEN** someone runs `make stats`
- **THEN** Make runs `spkezy stats`

### Requirement: README must explain name origin

The README SHALL clearly state that "spkezy" stands for "Speakeasy" to avoid confusion.

#### Scenario: New user reads README for first time

- **WHEN** a reader opens the README
- **THEN** the introduction explains that spkezy stands for Speakeasy

### Requirement: Example configurations must use realistic paths

Documentation examples SHALL NOT hardcode specific user paths like `/home/stefan/coding/parakeet-dictation`.

#### Scenario: User reads Hyprland integration example

- **WHEN** a reader checks the Hyprland example
- **THEN** it uses a configurable project path, not a personal home directory
