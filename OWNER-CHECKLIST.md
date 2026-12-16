# Owner checklist: publishing ExponentialCMS.Client.FSharp to nuget.org

What only the owner can do; the repository and its workflows are ready. The Publish workflow
(`.github/workflows/publish.yml`) turns every tag `v<version>` into a GitHub release with the `.nupkg` and `.snupkg`
attached; its job `nuget.org` pushes through trusted publishing (no API key) and skips itself, with a notice, while the
repository variable `NUGET_TRUSTED_PUBLISHING` is not `true`. The package id `ExponentialCMS.Client.FSharp` was free on
nuget.org on 2026-12-16.

**State (2026-12-16): waiting for the owner.** 0.0.1 is a GitHub release; nuget.org is skipped until the policy exists.

## 1. The trusted publishing policy (nuget.org)

Signed in as the account `ExponentialCMS`: user menu, **Trusted Publishing**, **Create**, with exactly:

| Field | Value |
|---|---|
| Policy name | `Exponential F#` (any name) |
| Package owner | `ExponentialCMS` |
| Repository owner | `se7enxweb` |
| Repository | `exponentialcms-client-fsharp` |
| Workflow file | `publish.yml` |
| Environment | (empty: none) |

- The workflow has `permissions: id-token: write` in the job `nuget.org`, takes a short-lived key with
  `NuGet/login@v1` (`user: ExponentialCMS`) and runs `dotnet nuget push --skip-duplicate`.
- A policy created before the first push is temporary until a package was pushed through it; nuget.org then binds it
  to the repository and owner ids. Check it stays "Active".
- If the workflow file is ever renamed, or a GitHub environment is added, the policy has to be changed to match.

## 2. The repository variable

```sh
gh variable set NUGET_TRUSTED_PUBLISHING -R se7enxweb/exponentialcms-client-fsharp --body true
```

(or GitHub, the repository, **Settings**, **Secrets and variables**, **Actions**, **Variables**, **New repository
variable**.)

## 3. Publish the versions released before

```sh
gh workflow run publish.yml -R se7enxweb/exponentialcms-client-fsharp -f tag=v0.0.1
```

(and every later tag released before step 2). The GitHub job sees the release exists and leaves it unchanged; the
nuget.org job pushes the package: <https://www.nuget.org/packages/ExponentialCMS.Client.FSharp>. Every later tag is
published by itself.

## Afterwards

- The ID prefix `ExponentialCMS.` reserved for the account (see the checklist of exponentialcms-client-dotnet) covers
  this package too, once granted.

## Release

1. Choose the version from what is published, never from memory:
   `git fetch --tags && git tag -l 'v*' --sort=version:refname | tail -5`, `gh release list`, and the versions on
   https://www.nuget.org/packages/ExponentialCMS.Client.FSharp. The last position counts on (0.0.9, 0.0.10).
2. Set `VERSION`, add the `## <version>` section to `CHANGELOG.md`, commit to `main`, wait for green CI.
3. Push the tag `v<version>`.
4. A published version is permanent: never delete or move a tag, never replace a release asset, never unlist to "fix"
   one. A mistake is fixed by the next version.
