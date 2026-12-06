# LaTeX environment (VS Code + Dev Container)

All TeX tooling lives in the container; the host needs only Docker and VS Code.

## Use
1. Update VS Code to the latest version
2. Install docker
3. Install the [Dev Containers Extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
4. Open this folder in VS Code
5. F1 > Dev Containers: Reopen in Container

Docs should be auto compiled on save, press the green play icon to compile manually. Preview icon on the right opens the PDF preview which auto updates on save.
   
## Without VS Code
`make pdf` builds `out/main.pdf` using the same image. Output goes to `out/` (git-ignored).