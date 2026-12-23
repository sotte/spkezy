# Tasks

## 1. Shared recording interface

- [x] 1.1 Move Parakeet, ONNX and Nemotron into `spkezy/backends/`. Introduce the backend and session protocols and a factory. Verify the existing ONNX sample and Nemotron protocol tests after moving imports.
- [x] 1.2 Use the same session loop for both backends. Test final audio delivery, explicit stop, cancellation, capture failure, shutdown, empty output, and cleanup between turns. Update the documented module layout.
- [x] 1.3 Add model selection and shared spelling corrections. Test default and legacy configuration, explicit model precedence, invalid values and one-pass replacements after cleanup for both backends. Document TOML compatibility.

## 2. Ultra and Nano

- [x] 2.1 Pin transcribe.cpp 0.6.0 and provide reproducible Q8 setup independent of the spike. Document installation and verify the binding and both weight files on NixOS.
- [x] 2.2 Implement one CPU adapter for Ultra and Nano. Test PCM conversion, Ultra-only vocabulary, Nano clean and verbatim, missing files and resource cleanup. Add working configuration examples to the README.

## 3. Idle model switching

- [x] 3.1 Add model list, current and use commands. Verify CLI output, invalid names and styles, current Nano style, and unchanged legacy commands with client and socket tests.
- [x] 3.2 Serialize model changes with recording and release old resources. Test conflicting commands, failed load recovery, double failure, shutdown, and startup selection after restart. Document temporary overrides and rollback.

## 4. Integration checks

- [x] 4.1 Run an isolated daemon with sample English and German audio. Switch between v3, Ultra, both Nano styles and Nemotron. Record observed transcripts, state transitions and cleanup without modifying the live service or clipboard.
- [x] 4.2 Run `make chores`, `make test-all`, `git diff --check` and strict OpenSpec validation. Record the results.
