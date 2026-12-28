# Include from the project Makefile. The ordinary xdist suite should not
# recursively start child test sessions.
MATRIX_PYTHON ?= $(UV_ENV) $(UV_GATE) run -- python
MATRIX_CASES ?= tests/test_combined_matrix.py tests/test_combined_sequences.py \
	tests/test_combined_limits.py tests/test_combined_forests.py tests/test_matrix_review.py tests/test_custody_sequences.py
MATRIX_ROOT ?= tests

.PHONY: verify-matrix-controls verify-matrix
verify-matrix-controls: build
	$(MATRIX_PYTHON) -m pytest -p pytester -n0 -v tests/matrix_process_controls.py

# Publication is the final operation. Keep pending as a second name for the
# same inode. A failed command cannot promote it, and no unlink can fail
# after a successful link. Only receipt.json carries completion semantics.
verify-matrix: build
	@set -eu; \
	test -n "$$MATRIX_OUTPUT"; \
	if test -e "$$MATRIX_OUTPUT" || test -L "$$MATRIX_OUTPUT"; then \
		echo 'the receipt directory must be fresh' >&2; exit 1; \
	fi; \
	test -s "$$MATRIX_SOURCE"; \
	export PYTHONPATH="$$PWD/$(MATRIX_ROOT):$$PWD$${PYTHONPATH:+:$$PYTHONPATH}"; \
	$(MATRIX_PYTHON) -m pytest --rootdir="$(MATRIX_ROOT)" -p matrix_receipt -n0 -q \
		--matrix-receipt="$$MATRIX_OUTPUT" $(MATRIX_CASES); \
	exec ln -T -- "$$MATRIX_OUTPUT/pending" "$$MATRIX_OUTPUT/receipt.json"
