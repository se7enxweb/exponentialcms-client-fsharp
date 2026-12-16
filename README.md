# ExponentialCMS.Client.FSharp

The F# client of the [Exponential](https://github.com/se7enxweb/exponential) content REST API (`/api/content/v1`),
generated from the kernel's headless contract: the OpenAPI 3.1 document every installation serves at
`/api/openapi.json` and the kernel keeps as `share/api/exponential-core.openapi.json` (copied to `schema/`, with its
source commit and schema hash in `schema/SOURCE.json`).

An idiomatic F# layer on top of the .NET client [ExponentialCMS.Client](https://www.nuget.org/packages/ExponentialCMS.Client)
(HttpClient, System.Text.Json source generation): an F# record for every schema, with `option` for what may be null
or missing and `list` for arrays; every operation as a function of `Api` (Async) and `TaskApi` (Task);
`Result<'T, ExponentialError>` instead of exceptions, with the RFC 9457 problem details of the API; ETags for
conditional requests; and typed readers for the fields of a content.

Nothing in `src/ExponentialCMS.Client.FSharp/Generated/` is written by hand: `scripts/generate.sh` generates it from
the contract, and CI fails when the committed code differs from what the contract generates. The Contract workflow
takes the kernel's current contract every day, validates it as OpenAPI 3.1, regenerates the client and opens a pull
request.

## Install

```sh
dotnet add package ExponentialCMS.Client.FSharp
```

net8.0 and netstandard2.0 (.NET Framework 4.6.2 and later, Mono, Unity); FSharp.Core 6.0.7 or later (F# 6). CI builds
and tests on Linux and Windows.

## Use

```fsharp
open ExponentialCMS.Client.FSharp

use client =
    Client.create
        { Client.config "https://www.example.com" with
            Language = Some "eng-GB"
            ApiKey = System.Environment.GetEnvironmentVariable "EXPONENTIAL_API_KEY" |> Option.ofObj }

async {
    match! Api.listChildrenWith { ListChildrenOptions.Default with Limit = Some 10; Sort = Some SortField.Published } client 2L with
    | Ok page ->
        for item in page.Items do
            printfn "%d %s (%s)" item.Id item.Name item.ClassIdentifier

            Fields.image "image" item.Fields
            |> Option.bind (fun image -> image.Url)
            |> Option.iter (printfn "  image %s")
    | Error e -> eprintfn "%s" (ExponentialError.message e)

    match! Api.getContent client 57L with
    | Ok content -> printfn "%s" content.Name
    | Error e when ExponentialError.isNotFound e -> printfn "not there, or not readable"
    | Error e -> failwith (ExponentialError.message e)
}
|> Async.RunSynchronously
```

- Every operation of the contract comes three times in `Api`: `getContent client 57L` with the required parameters,
  `getContentWith options client 57L` with the record of the optional ones (`GetContentOptions.Default with ...`:
  `Lang`, `ImageAliases`, `Limit`, `Offset`, `Cursor`, `Sort`, `Order`, `Classes`, `Depth`, `IfNoneMatch` ...), and
  `getContentResponse options client 57L`, which gives a `Response<'T>` with the status, `ETag`, `SchemaHash`
  (`X-Exponential-Schema`) and `CacheTags`. `TaskApi` has the same functions as `Task`, with the cancellation token
  last; the `Async` functions take the cancellation token of the async.
- An error is an `ExponentialError`: `ApiError` with the `Kind` (`NotFound`, `RateLimited`, `Unauthorized` ...), the
  status, the `Problem` (`Code`, `Title`, `Detail`, `RequestId`) and `RetryAfter`; `NotModified` (304 for
  `IfNoneMatch`); `Decode` (an answer that is not the JSON of the contract); `Transport` (no connection); or `Timeout`.
  A cancellation the caller asked for is raised as usual. The module `ExponentialError` answers the usual questions:
  `isNotFound`, `isRateLimited`, `isNotModified`, `requestId`, `message`.
- The client is the `ExponentialClient` of ExponentialCMS.Client: `Client.create config`, `Client.ofUrl url`, or
  `Client.ofHttpClient httpClient config` with an `HttpClient` of an `IHttpClientFactory`. The configuration holds the
  site, the API key (`expk_...`) or an OAuth2 access token or a `TokenProvider` (without them the requests run as the
  anonymous user), the language and image aliases every request reads unless it sets its own, the timeout and the
  user agent.
- The fields of a content are its JSON values keyed by the attribute identifier (`Map<string, JsonElement>`); the
  module `Fields` reads one as a type of the contract: `Fields.image`, `Fields.richText`, `Fields.contentReferenceList`,
  `Fields.text`, `Fields.int64` ... `None` when the field is missing, null or of another type.
- Enum parameters are unions (`SortField.Published`, `SortOrder.Desc`); the string values the contract names for a
  property are literals (`ProblemCodes.NotFound`, `EnhancedLinkTypes.Internal`).

### ETags

```fsharp
async {
    match! Api.getContentResponse GetContentOptions.Default client 57L with
    | Ok first ->
        match! Api.getContentWith { GetContentOptions.Default with IfNoneMatch = first.ETag } client 57L with
        | Ok fresh -> printfn "changed: %s" fresh.Name
        | Error NotModified -> printfn "unchanged"
        | Error e -> eprintfn "%s" (ExponentialError.message e)
    | Error e -> eprintfn "%s" (ExponentialError.message e)
}
```

### Tests of your own

Give the client an `HttpClient` with a handler of your own and no server is needed:

```fsharp
let client = Client.ofHttpClient (new HttpClient(myStubHandler)) (Client.config "https://www.example.com")
```

The example lists the content below a location, page by page, and searches:

```sh
dotnet run --project examples/ExponentialCMS.FSharp.Example -- https://www.example.com 2 news
```

Every answer carries the server's schema hash; compare `Response.SchemaHash` with `Contract.SchemaHash`, the hash this
client was generated from, to know when the client should be regenerated.

## Your own classes

This client covers the kernel's core contract: the operations and value types every installation has. A class's
content comes as a `Content` record with its fields as JSON values. The records call the classes of
ExponentialCMS.Client by the names that package generates from the same contract, so a contract with types of your
site's own classes needs both: generate ExponentialCMS.Client from it first, then `scripts/generate.sh` here with
`schema/exponential-core.openapi.json` replaced by `https://www.example.com/api/openapi.json`.

## Other clients

The same contract, generated for other platforms. The contract itself is described in the
[headless guides](https://github.com/se7enxweb/exponential/tree/main/doc/eng-us/headless) and on
[eZpedia](https://ezpedia.exponential.earth/en/exp/headless).

- .NET (C#): [ExponentialCMS.Client](https://www.nuget.org/packages/ExponentialCMS.Client) on NuGet, which this client builds on
- PowerShell: [ExponentialCMS](https://github.com/se7enxweb/exponentialcms-powershell), a module built on the .NET client
- Go: [github.com/se7enxweb/exponentialcms-client-go](https://pkg.go.dev/github.com/se7enxweb/exponentialcms-client-go)
- TypeScript: [@exponentialcms/client-typescript](https://www.npmjs.com/package/@exponentialcms/client-typescript) on npm
- Python: [exponentialcms-client](https://pypi.org/project/exponentialcms-client/) on PyPI
- Rust: [exponentialcms-client](https://crates.io/crates/exponentialcms-client) on crates.io
- Kotlin and Java: [earth.exponential:exponentialcms-client](https://central.sonatype.com/artifact/earth.exponential/exponentialcms-client) on Maven Central
- Ruby: [exponentialcms-client](https://rubygems.org/gems/exponentialcms-client) on RubyGems
- Elixir and Erlang: [exponentialcms_client](https://hex.pm/packages/exponentialcms_client) on Hex
- Lua: [exponentialcms-client-lua](https://github.com/se7enxweb/exponentialcms-client-lua), for OpenResty, plain Lua and Neovim
- Dart and Flutter: [exponentialcms_client](https://pub.dev/packages/exponentialcms_client) on pub.dev
- PHP: [se7enxweb/exponentialcms-client-php](https://packagist.org/packages/se7enxweb/exponentialcms-client-php) on Packagist
- Swift and Objective-C: [exponentialcms-client-swift](https://swiftpackageindex.com/se7enxweb/exponentialcms-client-swift) for Swift Package Manager
- C++/Qt (KDE): [exponentialcms-client-qt](https://github.com/se7enxweb/exponentialcms-client-qt)
- Vala/GObject (GNOME): [exponentialcms-client-vala](https://github.com/se7enxweb/exponentialcms-client-vala)
- Haiku: [exponentialcms-client-haiku](https://github.com/se7enxweb/exponentialcms-client-haiku), native C++ on the Network Kit
- Amiga: [exponentialcms-client-amiga](https://github.com/se7enxweb/exponentialcms-client-amiga), AmigaOS 3.x, 4.x and MorphOS

## Versions

The first version is 0.0.1 (`VERSION`). A version is a tag `v<version>` on `main`; a published version is never
changed or replaced. It names the version of ExponentialCMS.Client it builds on in its package dependencies.

## Licensing

MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later, at your choice. See
[LICENSING.md](https://github.com/se7enxweb/exponentialcms-client-fsharp/blob/main/LICENSING.md).
