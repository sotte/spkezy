{ pkgs ? import <nixpkgs> { } }:

pkgs.stdenvNoCC.mkDerivation rec {
  pname = "nemo-speech";
  version = "0.3.1";
  src = pkgs.fetchurl {
    url = "https://github.com/NVIDIA/NeMo-Speech.cpp/releases/download/v${version}/nemo-speech-${version}-linux-x86_64-cpu.tar.gz";
    sha256 = "0s1ff5fnhinr5wc37ps1jfiy4gy5440vgzdadw5pd2pd6qjf64rn";
  };
  # The v0.3.1 model index predates the tokenizer required for word boosting.
  model = pkgs.fetchurl {
    url = "https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b/resolve/ea30d66debe3740a08b573244286791d423d6b3e/nemotron-3.5-asr-streaming-0.6b.q8_0.gguf";
    sha256 = "1cbhl19yjisinbaddzmaawhazp9chccpa2h325y2gmyspb9r3j9z";
  };
  nativeBuildInputs = [ pkgs.patchelf ];
  dontStrip = true;
  dontPatchELF = true;
  installPhase = ''
    mkdir -p $out/bin
    cp -r lib share $out/
    ln -s "$model" $out/model.gguf
    cp bin/nemo-speech $out/bin/
    patchelf --set-interpreter ${pkgs.stdenv.cc.bintools.dynamicLinker} $out/bin/nemo-speech
  '';
  doInstallCheck = true;
  installCheckPhase = "$out/bin/nemo-speech --version";
  meta.platforms = [ "x86_64-linux" ];
}
