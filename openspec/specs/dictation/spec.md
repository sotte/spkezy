# dictation Specification

## Purpose

Offer low-latency local dictation and custom vocabulary without changing the default Parakeet workflow or pasting partial text.

## Requirements

### Requirement: Optional local streaming dictation
The daemon SHALL keep the existing backend by default. When Nemotron is selected it SHALL recognize audio locally during recording and publish only the final combined transcript after stop.

#### Scenario: Default configuration
- **WHEN** no backend is selected
- **THEN** the existing Parakeet workflow remains unchanged

#### Scenario: Pause during dictation
- **WHEN** the recognizer sends partial text and multiple final segments
- **THEN** the daemon waits for stop and flush, then sends the ordered final segments once through existing output handling

#### Scenario: Recognition fails
- **WHEN** the recognizer disconnects before completion
- **THEN** the daemon reports the failure and returns to idle without publishing incomplete text

### Requirement: Optional vocabulary
The Nemotron backend SHALL accept a local list of phrases without requiring an LLM.

#### Scenario: Configured vocabulary
- **WHEN** a recording starts with phrases configured
- **THEN** the daemon supplies those phrases to the recognizer before audio starts

#### Scenario: Explicit phrase weights
- **WHEN** a phrase has a configured boost in (0, 5]
- **THEN** the recognizer receives that weight instead of the default 1

#### Scenario: Correct known misrecognitions
- **WHEN** the finished transcript contains a configured alias
- **THEN** the daemon replaces whole phrases once, ignoring case, before output and statistics
