# Dictation changes

## ADDED Requirements

### Requirement: Select a local model
The daemon SHALL accept `dictation.model` values `parakeet`, `nemotron`, `parakeet-ultra` and `cohere-nano`. It SHALL default to Parakeet v3 and honor the existing `dictation.backend` when `model` is absent.

#### Scenario: Existing configuration
- **WHEN** only `backend = "nemotron"` and existing vocabulary settings are present
- **THEN** the daemon uses Nemotron streaming with those settings

#### Scenario: Explicit selection
- **WHEN** both keys are present
- **THEN** the daemon uses `model`

#### Scenario: Invalid startup selection
- **WHEN** a model or style is unknown or required local Ultra or Nano files are missing
- **THEN** startup fails with an actionable error instead of silently choosing another model

### Requirement: Local batch dictation
Ultra and Nano SHALL recognize English and German locally without a language hint. They SHALL publish only the final text after an explicit stop.

#### Scenario: Normal recording
- **WHEN** the hotkey stops a recording with speech
- **THEN** the daemon sends one final transcript through the configured output and statistics workflow

#### Scenario: No usable result
- **WHEN** capture fails, the daemon shuts down during recording, recognition fails or the result is blank
- **THEN** no text or statistics are published and no audio carries over to another turn

#### Scenario: Nano transcript style
- **WHEN** Nano is selected
- **THEN** it uses `dictation.cohere-nano.style`, defaulting to `clean` to remove fillers, repetitions and false starts, or `verbatim` to retain them without a separate LLM

### Requirement: Inspect and switch the running model
The CLI SHALL list supported models, report the active model and Nano style, and allow changes only while idle. The daemon SHALL keep one model loaded between recordings. Switching SHALL NOT edit the configuration file.

#### Scenario: Discover options
- **WHEN** someone runs `spkezy model list`
- **THEN** the CLI lists all four model names and the two Nano styles without loading weights

#### Scenario: Switch and inspect
- **WHEN** the idle daemon accepts `spkezy model use cohere-nano verbatim`
- **THEN** the command reports success only once ready, `spkezy model current` reports Nano verbatim, and the next recording uses that style

#### Scenario: Switch without a style
- **WHEN** someone runs `spkezy model use <model>` while idle
- **THEN** the daemon selects that model with its configured options, and a restart restores the configured startup selection

#### Scenario: Busy daemon
- **WHEN** a switch is requested during recording, transcription or another switch, or a recording is requested during a switch
- **THEN** the daemon rejects the request without queuing it or interrupting the active operation

#### Scenario: Failed switch
- **WHEN** a requested selection is invalid or cannot load
- **THEN** the CLI reports failure and the previous selection remains usable or is restored before accepting recordings

## MODIFIED Requirements

### Requirement: Optional vocabulary
The Nemotron backend SHALL accept a local list of phrases without requiring an LLM. Ultra SHALL accept unweighted phrase hints. All models SHALL support optional spelling replacements.

#### Scenario: Configured vocabulary
- **WHEN** a Nemotron recording starts with phrases configured
- **THEN** the daemon supplies those phrases to the recognizer before audio starts

#### Scenario: Explicit phrase weights
- **WHEN** a Nemotron phrase has a configured boost in (0, 5]
- **THEN** the recognizer receives that weight instead of the default 1

#### Scenario: Ultra hints
- **WHEN** `dictation.parakeet-ultra.vocabulary` contains phrases
- **THEN** Ultra uses them as hints during recognition, without forcing a replacement or passing the hints to Nano

#### Scenario: Correct known misrecognitions
- **WHEN** the finished transcript after optional LLM cleanup contains an alias from `dictation.replacements`
- **THEN** the daemon replaces whole phrases once, ignoring case, before output and statistics
