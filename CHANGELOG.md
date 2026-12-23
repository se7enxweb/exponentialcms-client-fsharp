# Changelog

## Unreleased

- Added: The draft writes of the editorial feature set (`editorialDraftsCreate`, `editorialDraftsUpdate`,
  `editorialDraftsPublish`) take `IfMatch` in their options, sent as `If-Match`: the server answers 412 and writes
  nothing when the draft changed since it was read. `scripts/generate.py` accepts the `If-Match` header parameter of the
  contract and passes it to ExponentialCMS.Client.
- Updated: Built on ExponentialCMS.Client 0.0.4, which sends If-Match, and generated from the kernel contract
  `31fe00d0c923` (se7enxweb/exponential `c34d12d483`).
- Added: Tests that a draft write sends `If-Match` when given and leaves it out when not, and that a 412 answer is an
  `ApiError` with its status.

## 0.0.2

- Updated: The client is generated from the kernel's extended contract `share/api/exponential-extended.openapi.json`
  (schema `50720e4973cc`, published by se7enxweb/exponential since `d867300022`), every kernel feature set, instead of the core document (schema
  `da5fb4df49c5`). The scripts take `CONTRACT=core|extended`; this client defaults to extended.
- Added: The operations of the editorial, media and access feature sets (drafts, versions, diff, locks, locations,
  translations, approval, scheduling, preview tokens, uploads, image aliases and focal points, access checks) and every
  other kernel feature set of the extended contract.
- Updated: `GET /resolve` takes `urlAlias`; `path` is deprecated and still accepted.
- Updated: `Content` is one object schema instead of an `allOf`, every cacheable GET takes `If-None-Match`, and eztags
  fields carry `<field>_tags`.
- Updated: Built on ExponentialCMS.Client 0.0.3, which sends the method of every operation and its JSON request body.
- Added: `scripts/generate.py` generates every operation of the contract, GET, POST, PUT, PATCH and DELETE: a JSON request body is the request class of ExponentialCMS.Client (`Body` of the options when optional); a list parameter is a `string list`, sent comma separated. A `oneOf` of several shapes, a list of types and an object of typed values are read as JSON, as in ExponentialCMS.Client.
- Added: `Api.resolve` and `TaskApi.resolve` send the address as `urlAlias` and as the deprecated `path`, so that older kernels that require `path` still answer.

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
