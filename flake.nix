{
  description = "Save web pages and PDFs as self-contained archive folders";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-26.05";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs =
    {
      self,
      nixpkgs,
      flake-utils,
    }:
    flake-utils.lib.eachDefaultSystem (
      system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        # Binaries the pipeline shells out to; wrapped onto PATH so an
        # installed capture works outside the devShell. yt-dlp is not
        # among them: YouTube breaks extraction faster than a pin here
        # would be bumped, so capture calls the host's `yt-dlp`, the
        # nightly with its proof-of-origin token plugin that dotfiles
        # hosts/common/yt-dlp-nightly.nix keeps current. The wrapper
        # prefixes PATH, so the host's PATH still follows.
        runtime = with pkgs; [
          chromium
          single-file-cli
          pandoc
          dprint
          ffmpeg
          git
          poppler-utils
          curl
          fish
        ];
      in
      {
        packages.default = pkgs.python312Packages.buildPythonApplication {
          pname = "capture";
          version = "0.1.0";
          src = self;
          pyproject = true;
          build-system = [ pkgs.python312Packages.hatchling ];
          # A caller's LD_LIBRARY_PATH outranks Chromium's own rpath; libraries
          # from a newer nixpkgs (claude-code's wrapper exports alsa-lib) then
          # demand a glibc Chromium doesn't have. NixOS/nixpkgs#569098.
          makeWrapperArgs = [
            "--prefix PATH : ${pkgs.lib.makeBinPath runtime}"
            "--unset LD_LIBRARY_PATH"
          ];
          # The fish helper stays package data, invoked by path from
          # pipeline.single_file: `capture` is the one installed command.
        };

        apps.default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/capture";
        };

        devShells.default = pkgs.mkShell {
          # PyPI wheels (torch, numpy for marker-pdf) link against
          # libstdc++ and zlib, which NixOS doesn't expose by default.
          LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
            pkgs.stdenv.cc.cc.lib
            pkgs.zlib
          ];
          # The host's yt-dlp (a python app) can leak its dependency
          # closure into PYTHONPATH, which poisons the project's
          # python3.12 venv; its own wrapper re-adds what it needs.
          shellHook = ''
            unset PYTHONPATH
          '';
          packages = with pkgs; [
            just
            python312
            uv
            ruff
            pyright
            dprint
            fd
            ripgrep
            nixfmt
            single-file-cli
            chromium
            pandoc
            ffmpeg
            git
            poppler-utils
          ];
        };
      }
    );
}
