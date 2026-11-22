# LaTeX environment (VS Code + Dev Container)

All TeX tooling lives in the container; the host needs only Docker and VS Code.

## Use
1. `code docs` (the dev container config lives in `docs/.devcontainer/`)
2. Command palette → **Dev Containers: Reopen in Container** (first build takes a while).
3. Open `main.tex` and save → LaTeX Workshop builds with `latexmk` inside the container;
   PDF opens in a tab (Ctrl+Alt+V to open manually, Ctrl+click in PDF for SyncTeX).
   
## Without VS Code
`make pdf` builds `out/main.pdf` using the same image. Output goes to `out/` (git-ignored).