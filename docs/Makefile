IMAGE ?= detrail-latex
MAIN  ?= main.tex
DIR   ?= .
FLAGS ?=

.PHONY: image pdf clean spell

image:
	docker build -t $(IMAGE) .devcontainer

pdf: image
	docker run --rm -u $$(id -u):$$(id -g) -v "$$PWD":/workspace -w /workspace/$(DIR) \
		$(IMAGE) latexmk -pdf -interaction=nonstopmode -file-line-error -outdir=out $(FLAGS) $(MAIN)

clean:
	rm -rf $(DIR)/out

SPELL_FILES ?= $(patsubst $(DIR)/%,%,$(wildcard $(DIR)/content/*/*.tex))

spell: image
	docker run --rm -u $$(id -u):$$(id -g) -v "$$PWD":/workspace -w /workspace/$(DIR) \
		$(IMAGE) hunspell -d pl_PL -t -l $(SPELL_FILES)
