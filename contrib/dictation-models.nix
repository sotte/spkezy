{ pkgs ? import <nixpkgs> { } }:

let
  weights = name: revision: sha256: pkgs.fetchurl {
    url = "https://huggingface.co/handy-computer/${name}-gguf/resolve/${revision}/${name}-Q8_0.gguf";
    inherit sha256;
  };
in
pkgs.linkFarm "spkezy-dictation-models" {
  "parakeet-ultra.gguf" = weights "parakeet-ultra"
    "a1539be1b849ea7463b88343e5277b373d0c4ea9"
    "007a59761e9258779f189df396b50d12b83bb5b79e66df4b955c230d2f2a0a59";
  "cohere-nano.gguf" = weights "cohere-transcribe-2.0-nano"
    "e964315c3683c5c767418452ccce0819f455ac11"
    "2afb16bce03e75f2c25aefc3dbc0eaba8734a98a6ddb3bba50147d6b6fcbcd89";
}
