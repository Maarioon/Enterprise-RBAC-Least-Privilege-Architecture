.PHONY: test lint tf-validate

test:
	pytest -q

lint:
	terraform -chdir=terraform fmt -check -recursive

tf-validate:
	terraform -chdir=terraform init -backend=false -input=false
	terraform -chdir=terraform validate
