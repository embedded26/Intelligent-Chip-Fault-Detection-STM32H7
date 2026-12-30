# Contributing

1. Create a branch, make the change, and add a test that fails without it.
2. Run the checks below.
3. Update the README, `docs/` and `CHANGELOG.md` if behaviour changes.
4. Open a pull request against `main`. It is merged when all checks pass.

## Checks

- `make test lint` must pass
- `make test-board test-network test-target` must pass, if C code or the network changed

The README describes how to install the tools.

## Rules

- C11, no heap in `src/`, and no pointer or size is used before it is checked.
- The C code and the Python version of the same step in `tests/` change together. They must agree.
- A new network comes with its measured accuracy in `model/README.md`, taken on pictures that the training never saw.
- Never commit pictures that you may not publish. State source and licence of every picture.

## Releases

1. Name the "Unreleased" section of `CHANGELOG.md` after the version, with the date.
2. Write `docs/releases/vX.Y.Z.md`: what is new, how to upgrade, known limits.
3. Start the `Release` workflow on `main` without a version. That is a rehearsal and publishes nothing.
4. Start it again with the version. The workflow builds and checks everything and leaves a draft release.
5. Read the draft and publish it. That creates the tag `vX.Y.Z`.
