# Run the real mount cases in hosted CI

This ExecPlan (execution plan) is a living document. Keep `Progress`,
`Surprises & discoveries`, `Decision log` and `Outcomes & retrospective` up to
date as work proceeds.

Status: PAUSED (parked on 2 January 2027; resume on request)

## Purpose

`tests/test_mount_namespace.py` proves that deletion stops at a mount. It is
opt-in through `RUST_CLEANUP_MOUNT_ACCEPTANCE=1` and needs an unprivileged user
namespace, so it runs only when somebody asks. It was last run by hand at
`0359e44f` (24 December 2026, 2 passed); the mount table reader, removal and
vanished-directory handling have changed since (#87, #109, #163). CI must run
it without anyone asking, against the version being deployed.

## Requirements

1. Run the module in the existing `mount-witness` workflow, on a hosted runner,
   through a Makefile target, with a `required` mode in which a skip is a
   failure, as `RUST_CLEANUP_MOUNT_WITNESS` does. Check that both cases ran by
   count, not only by exit status.
2. Deal with hosted Ubuntu's AppArmor restriction on unprivileged user
   namespaces in the workflow, on the disposable runner only, with the narrowest
   change that works, and say in a comment what it does and why.
3. Extend the workflow's `paths` to everything deletion depends on.
4. Show that the job can fail when the mount check is removed, on a scratch
   branch or through a workflow contract test. Never leave the fault on the
   pull request branch.
5. Add a workflow contract test, a developers' guide paragraph, and an entry in
   the verification inventory if it lists the witness.
6. Gates: the short ones and the workflow and contract tests, one local review,
   then the full suite. Write a pull request body with Summary, Review
   walkthrough, Validation and Notes. There is no issue to close.

## Constraints

Do not run `unshare`, or work around its refusal, on a development host that
refuses user namespaces. The real case runs only on a hosted runner.

## Progress

- [x] Contract test drafted in `tests/test_mount_acceptance_workflow.py`. It
      has not been run: it fails until the job below exists.
- [x] Developers' guide paragraph drafted. It describes the intended job.
- [ ] Red run of the contract test.
- [ ] `test_mount_namespace.py`: `required` mode.
- [ ] `make mount-acceptance`.
- [ ] Workflow job and path filter.
- [ ] Planted-fault branch, gates, review, body.

## Surprises & discoveries

- The cases load 89 of the 130 modules in `rust_cleanup/`, so a hand-written
  path list would drift. Recent `mount-witness` runs took 1.5 to 3 minutes.
- The verification inventory lists generated properties only, not witnesses, so
  it needs no entry.
- Not verified on a runner: Ubuntu 24.04 sets
  `kernel.apparmor_restrict_unprivileged_userns`, which denies capabilities in a
  user namespace to programs with no AppArmor profile, and so should refuse
  `unshare --user --map-root-user --mount` on `ubuntu-latest`.

## Decision log

- Use a separate `mount-acceptance` job in the workflow, so the AppArmor change
  stays on its own runner.
- Filter on `rust_cleanup/**` in place of the single modules, plus
  `tests/test_mount_namespace.py`, `mount_namespace_harness.py`,
  `mount_support.py`, `sweep_support.py`, `lease_support.py` and `conftest.py`.
  This also widens when the access-time witness job runs.

## Implementation

In `test_mount_namespace.py`, treat `1` and `required` as asked for; in
`required`, replace each later skip with a failure that carries the probe's
standard error.

The Make target sets the variable (default `1`) and runs
`pytest -v tests/test_mount_namespace.py --junitxml=build/mount-acceptance.xml`.

The job checks out, sets up Python 3.14 and uv, then loads this profile, which
allows user namespaces to `unshare` alone; `mount` and Python inherit it:

```yaml
- name: Allow unshare to make a user namespace
  run: |
    sudo tee /etc/apparmor.d/mount-acceptance-unshare >/dev/null <<'PROFILE'
    abi <abi/4.0>,
    include <tunables/global>
    profile mount-acceptance-unshare /usr/bin/unshare flags=(unconfined) {
      userns,
    }
    PROFILE
    sudo apparmor_parser --replace /etc/apparmor.d/mount-acceptance-unshare
```

It then runs `make mount-acceptance` with the variable `required`, and an inline
`python3 -I` check (a `<<'PYTHON'` heredoc, which the contract test runs) that
the report holds 2 tests, 0 skipped, 0 failures and 0 errors.

To show a red run, make `mount_reason` in `rust_cleanup/mount_probe.py` return
`None` on a scratch branch, and dispatch the workflow on that branch.

## Next step

Run the drafted contract test and see it fail, then make the four changes above.

## Outcomes & retrospective

None yet.
