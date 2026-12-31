# Keep spelling checks working with a cold cache

## Purpose and scope

A hosted run of pull request #117 reported ten spelling errors in unchanged
files. This independent repair starts at commit
`8710b3cbe01fd5a80e1670035f5e49f7d6d63e45` on main. It changes no cleanup
behaviour or continuous integration policy.

## Evidence and decision

The live dictionary passed on a fresh checkout. The pinned builder v0.1.3
reproduced all ten failures with its bundled dictionary. The hosted log did not
identify the cause of the refresh failure. Version 0.1.4 bundles the same
dictionary. Follow the spelling guidance in the developers' guide and keep the
four missing expressions in `typos.local.toml` until the pinned builder ships
them. Keep the two shared title patterns identical so the builder deduplicates
them. Limit the identifier patterns to the GitHub Actions input `artifact-name`
and the quoted Cargo flag `"--color"`.

## Steps and acceptance

1. In a fresh checkout with no dictionary cache, run the following gate
   before and after the overlay change. Expect ten failures then a pass.

   ```sh
   uv tool run --python 3.14 \
     --from git+https://github.com/leynos/typos-config-builder.git@v0.1.3 \
     typos-config-builder gate --repository . --scope all --offline
   ```

2. Run `make spelling` online to regenerate `typos.toml`. Repeat the check
   and require identical generated content. Under both configurations check a
   separate prose fixture containing `artifact color Center Flavored` with
   `typos --config typos.toml`. Require four diagnostics.
3. Run `make markdownlint` and `make nixie`. Verify the hosted gate on the
   integrated stack. Revert the independent repair if it masks prose.

## Progress

The cold gate failed at the ten hosted locations and passed after the change.
Both sets of prose controls produced all four diagnostics. Online regeneration
added the two identifier expressions and deduplicated the titles. Hosted lint,
tests and Act validation passed on this repair at `555e8226` and on the
integrated property checks in #117 at `90d71d2b`. Both receipts cover the same
spelling rules. See the pull requests for checks on later revisions.
