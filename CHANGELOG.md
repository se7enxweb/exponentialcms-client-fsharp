# Changelog

## 0.0.1

- Added: The F# client of the content REST API `/api/content/v1` on top of ExponentialCMS.Client 0.0.1, generated
  from the kernel's core contract (OpenAPI 3.1, schema da5fb4df49c5): an F# record for every schema with `option` and
  `list`, unions for the enum parameters, literals for the values the contract names, and every operation as functions
  of `Api` (Async) and `TaskApi` (Task), each with a `With` variant taking the record of the optional parameters and a
  `Response` variant giving the status and the headers of the answer.
- Added: `Result<'T, ExponentialError>` instead of exceptions: the RFC 9457 problem details of the API with its kind
  and `Retry-After`, 304 for `IfNoneMatch`, and decode, transport and timeout errors.
- Added: `Client.create`, `Client.ofUrl` and `Client.ofHttpClient` with a configuration record (site, API key, access
  token or token provider, language, image aliases, timeout, user agent), and the module `Fields` to read the fields of
  a content as types of the contract.
- Added: The example `ExponentialCMS.FSharp.Example`.
- Added: CI validates the contract, checks that the generated client is current, builds net8.0 and netstandard2.0 on
  Linux and Windows, runs the tests and the example against a mock server and packs the package; the Contract workflow
  regenerates the client from the kernel's current contract and opens a pull request; the Publish workflow turns a tag
  into a GitHub release and, once nuget.org trusts it, pushes the package to nuget.org.
