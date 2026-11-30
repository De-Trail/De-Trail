FROM debian:trixie-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        texlive-latex-recommended \
        texlive-latex-extra \
        texlive-fonts-recommended \
        texlive-fonts-extra \
        tex-gyre \
        texlive-science \
        texlive-bibtex-extra \
        texlive-lang-polish \
        texlive-lang-european \
        texlive-lang-english \
        texlive-luatex \
        texlive-xetex \
        texlive-extra-utils \
        biber \
        latexmk \
        chktex \
        perl \
        libyaml-tiny-perl \
        libfile-homedir-perl \
        python3-pygments \
        plantuml \
        graphviz \
        librsvg2-bin \
        fonts-dejavu \
        make \
        git \
        ca-certificates \
        locales \
    && rm -rf /var/lib/apt/lists/*

RUN apt-get update && apt-get install -y --no-install-recommends \
        hunspell \
        hunspell-pl \
    && rm -rf /var/lib/apt/lists/*

RUN sed -i -E 's/^# *(pl_PL.UTF-8|en_US.UTF-8)/\1/' /etc/locale.gen && locale-gen
ENV LANG=pl_PL.UTF-8 LC_ALL=pl_PL.UTF-8 LANGUAGE=pl_PL:pl

ARG USERNAME=vscode
ARG UID=1000
ARG GID=1000
RUN groupadd --gid ${GID} ${USERNAME} \
    && useradd --uid ${UID} --gid ${GID} -m -s /bin/bash ${USERNAME}

USER ${USERNAME}
WORKDIR /workspace
