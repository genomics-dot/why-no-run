# Why No Run?

Find out why a GitHub Actions workflow missed a pull request. Give the CLI a PR URL and a workflow filename. It reads the workflow at the PR revision, compares its filters with the actual changed files and target branch, and links to the exact source. It makes read-only API requests through your existing GitHub CLI login. No checkout of the target repository is needed.

## Two real cases

| Pull request | What the diagnostic found | Independent confirmation |
| --- | --- | --- |
| [JabRef #9769](https://github.com/JabRef/jabref/pull/9769) | The only changed file was `src/test/java/org/jabref/logic/database/DuplicateCheckTest.java`. The deployment workflow ignored `src/test/**`. | [Maintainer removed the trigger filter](https://github.com/JabRef/jabref/pull/10319) |
| [iplib3 #105](https://github.com/Diapolo10/iplib3/pull/105) | The tests listened only for `push`. The contributor pushed to a fork, so the upstream push trigger did not apply. | [Follow-up added pull_request](https://github.com/Diapolo10/iplib3/pull/107/files) |

## Try it

Requires Python 3.8+, PyYAML 6.x and an authenticated [GitHub CLI](https://cli.github.com/). Within a Python environment:

```sh
python3 -m pip install 'PyYAML>=6,<7'
gh repo clone genomics-dot/why-no-run
cd why-no-run
python3 why_no_run.py https://github.com/JabRef/jabref/pull/9769 deployment.yml
```

Omit the filename to list workflow files at that PR revision. For the second worked example, use:

```sh
python3 why_no_run.py https://github.com/Diapolo10/iplib3/pull/105 unit_tests.yml
```

## What the result means

The report evaluates the `pull_request` event declaration, target branch and changed paths. It handles exact patterns, single-component wildcards, trailing recursive directory patterns and ordered inclusion/exclusion. The tool reads the workflow at both the PR head and base SHAs and declines to infer the active version if they differ. It also declines unsupported globs and ambiguous or incomplete file lists. An inconclusive inspection exits with a nonzero status.

For historical PRs, the report describes the snapshots GitHub currently exposes. The output does not establish which checks were required, what actually ran at a past instant, or whether merge is safe. Activity types, job-level expressions, merge queues, external CI and Actions policy are beyond this first version. If none of the supported filters excludes the PR, the tool says so. GitHub documents how skipped workflows can leave required checks pending in its [troubleshooting guide](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks).
