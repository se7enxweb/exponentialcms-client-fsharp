// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
module ExponentialCMS.Client.FSharp.Tests.ClientTests

open System
open System.Net
open System.Net.Http
open System.Threading
open Xunit
open ExponentialCMS.Client.FSharp
open ExponentialCMS.Client.FSharp.Tests.Stub

let run (a: Async<'t>) = Async.RunSynchronously a

[<Fact>]
let ``getContent gives the content as a record`` () =
    let handler = new StubHandler(fun _ -> ok (fixture "content.json"))
    use client = client handler

    match Api.getContent client 57L |> run with
    | Ok content ->
        Assert.Equal(57L, content.Id)
        Assert.Equal("Hello", content.Name)
        Assert.Equal<string list>([ "eng-GB"; "ger-DE" ], content.Languages)
        Assert.Equal(Some 59L, content.MainLocationId)
        Assert.Equal(Some 2L, content.Location |> Option.bind (fun l -> l.ParentId))
        Assert.True(content.Published.IsSome)
    | Error e -> failwithf "unexpected %A" e

    let request = handler.Requests.[0]
    Assert.Equal("https://www.example.com/api/content/v1/content/57?lang=eng-GB", string request.RequestUri)

[<Fact>]
let ``the fields of a content are read as types of the contract`` () =
    use client = client (new StubHandler(fun _ -> ok (fixture "content.json")))
    let content =
        match Api.getContent client 57L |> run with
        | Ok c -> c
        | Error e -> failwithf "unexpected %A" e

    Assert.Equal(Some "Hello", Fields.text "title" content.Fields)
    let image = Fields.image "image" content.Fields |> Option.get
    Assert.Equal(Some 800L, image.Width)
    Assert.Equal(None, image.Alt)
    let intro = Fields.richText "intro" content.Fields |> Option.get
    Assert.Equal(Some "Hi", intro.Text)
    let tag = List.head intro.CustomTags
    Assert.Equal("factbox", tag.Name)
    Assert.Equal(Some "Facts", (List.head tag.Attributes).Value)
    let nested = List.head tag.Children
    Assert.Equal("note", nested.Name)
    Assert.Equal(None, nested.Tag)
    Assert.Equal(Some "Nested", nested.Text)
    let related = Fields.contentReferenceList "related" content.Fields |> Option.get
    Assert.Equal(60L, (List.head related).Id)
    Assert.Equal(None, Fields.raw "empty" content.Fields)
    Assert.Equal(None, Fields.text "missing" content.Fields)

[<Fact>]
let ``listChildren sends the optional parameters and gives the page`` () =
    let handler = new StubHandler(fun _ -> ok (fixture "page.json"))
    use client = client handler

    let options =
        { ListChildrenOptions.Default with
            Limit = Some 10
            Sort = Some SortField.Published
            Order = Some SortOrder.Desc
            Classes = Some "article" }

    match Api.listChildrenWith options client 2L |> run with
    | Ok page ->
        Assert.NotEmpty(page.Items)
        Assert.Equal("Hello", page.Items.Head.Name)
    | Error e -> failwithf "unexpected %A" e

    let query = handler.Requests.[0].RequestUri.Query
    Assert.Contains("limit=10", query)
    Assert.Contains("sort=published", query.ToLowerInvariant())
    Assert.Contains("order=desc", query.ToLowerInvariant())
    Assert.Contains("class=article", query)

[<Fact>]
let ``the Response variant gives the headers`` () =
    use client = client (new StubHandler(fun _ -> ok (fixture "version.json")))

    match Api.getVersionResponse GetVersionOptions.Default client |> run with
    | Ok response ->
        Assert.Equal(200, response.StatusCode)
        Assert.Equal(Some "\"v1\"", response.ETag)
        Assert.Equal(Some Contract.SchemaHash, response.SchemaHash)
        Assert.Equal(1L, response.Value.Value.Api)
    | Error e -> failwithf "unexpected %A" e

[<Fact>]
let ``a 304 is NotModified`` () =
    let handler = new StubHandler(fun _ -> new HttpResponseMessage(HttpStatusCode.NotModified))
    use client = client handler
    let options = { GetContentOptions.Default with IfNoneMatch = Some "\"v1\"" }

    let result = Api.getContentWith options client 57L |> run
    Assert.True(Result.isError result)
    Assert.True(ExponentialError.isNotModified (match result with Error e -> e | Ok _ -> failwith "ok"))
    Assert.Equal("\"v1\"", handler.Requests.[0].Headers.GetValues("If-None-Match") |> Seq.head)

[<Fact>]
let ``a problem answer is an ApiError`` () =
    let body =
        """{"type":"about:blank","title":"Not found","status":404,"code":"not_found","detail":"No content 9","requestId":"r-1"}"""

    use client = client (new StubHandler(fun _ -> json HttpStatusCode.NotFound "application/problem+json" body))

    match TaskApi.getContent client 9L CancellationToken.None |> Async.AwaitTask |> run with
    | Error(ApiError e as error) ->
        Assert.Equal(ProblemKind.NotFound, e.Kind)
        Assert.Equal(404, e.Status)
        Assert.Equal(Some "No content 9", e.Problem |> Option.bind (fun p -> p.Detail))
        Assert.True(ExponentialError.isNotFound error)
        Assert.Equal(Some "r-1", ExponentialError.requestId error)
    | other -> failwithf "unexpected %A" other

[<Fact>]
let ``a 429 carries Retry-After`` () =
    let respond _ =
        let r = json (enum 429) "application/problem+json" """{"type":"about:blank","title":"Slow down","status":429,"code":"rate_limited"}"""
        r.Headers.RetryAfter <- Headers.RetryConditionHeaderValue(TimeSpan.FromSeconds 30.)
        r

    use client = client (new StubHandler(respond))

    match Api.search client "fitness" |> run with
    | Error(ApiError e) ->
        Assert.Equal(ProblemKind.RateLimited, e.Kind)
        Assert.Equal(Some(TimeSpan.FromSeconds 30.), e.RetryAfter)
    | other -> failwithf "unexpected %A" other

[<Fact>]
let ``an answer that is not the JSON of the contract is Decode`` () =
    use client = client (new StubHandler(fun _ -> ok """{"id": "not a number"}"""))

    match Api.getContent client 57L |> run with
    | Error(Decode _) -> ()
    | other -> failwithf "unexpected %A" other

[<Fact>]
let ``a failed connection is Transport`` () =
    use client = client (new StubHandler(fun _ -> raise (HttpRequestException "connection refused")))

    match Api.getVersion client |> run with
    | Error(Transport e) -> Assert.Equal("connection refused", e.Message)
    | other -> failwithf "unexpected %A" other

[<Fact>]
let ``a cancellation the caller asked for is raised`` () =
    use cts = new CancellationTokenSource()
    cts.Cancel()
    use client = client (new StubHandler(fun _ -> ok (fixture "version.json")))

    Assert.ThrowsAny<OperationCanceledException>(fun () ->
        TaskApi.getVersion client cts.Token |> fun t -> t.GetAwaiter().GetResult() |> ignore)
    |> ignore

[<Fact>]
let ``the client sends the API key as a bearer token`` () =
    let handler = new StubHandler(fun _ -> ok (fixture "version.json"))
    let http = new HttpClient(handler)
    use client = Client.ofHttpClient http { Client.config "https://www.example.com/" with ApiKey = Some "expk_test" }

    Api.getVersion client |> run |> ignore
    let auth = handler.Requests.[0].Headers.Authorization
    Assert.Equal("Bearer", auth.Scheme)
    Assert.Equal("expk_test", auth.Parameter)

[<Fact>]
let ``the schema hash is the one of the contract`` () =
    Assert.Equal(ExponentialCMS.Client.ExponentialClient.ContractSchemaHash, Contract.SchemaHash)

[<Fact>]
let ``resolve sends the alias as urlAlias and as path`` () =
    let handler = new StubHandler(fun _ -> ok (fixture "content.json"))
    use client = client handler

    match Api.resolve client "/About us" |> run with
    | Ok content -> Assert.Equal(57L, content.Id)
    | Error e -> failwithf "unexpected %A" e

    let query = Uri.UnescapeDataString handler.Requests.[0].RequestUri.Query
    Assert.Contains("urlAlias=/About us", query)
    Assert.Contains("path=/About us", query)

[<Fact>]
let ``a write sends its method and a JSON body`` () =
    let handler =
        new StubHandler(fun _ -> ok """{"status":"DONE","contentId":57,"nodeId":59,"version":null}""")

    use client = client handler
    let body = ExponentialCMS.Client.EditorialLocationMoveRequest(NewParentNodeId = 2L)

    match Api.editorialLocationMove client 59L body |> run with
    | Ok moved -> Assert.Equal(Some 59L, moved.NodeId)
    | Error e -> failwithf "unexpected %A" e

    let request = handler.Requests.[0]
    Assert.Equal(HttpMethod.Post, request.Method)
    Assert.Equal("https://www.example.com/api/content/v1/editorial/locations/59/move", string request.RequestUri)
    Assert.Contains("\"newParentNodeId\":2", handler.Bodies.[0])

[<Fact>]
let ``a refused write is an ApiError`` () =
    let problem =
        """{"type":"about:blank","title":"Forbidden","status":403,"code":"forbidden","detail":"No","requestId":"r-2"}"""

    use client = client (new StubHandler(fun _ -> json HttpStatusCode.Forbidden "application/problem+json" problem))
    let body = ExponentialCMS.Client.EditorialLocationMoveRequest(NewParentNodeId = 2L)

    match Api.editorialLocationMove client 59L body |> run with
    | Error(ApiError e) ->
        Assert.Equal(ProblemKind.Forbidden, e.Kind)
        Assert.Equal(403, e.Status)
    | other -> failwithf "unexpected %A" other

[<Fact>]
let ``a list parameter is sent comma separated`` () =
    let handler = new StubHandler(fun _ -> ok """{"items":[]}""")
    use client = client handler

    Api.accessCheck client [ "content/read"; "content/edit" ] |> run |> ignore
    Assert.Contains("functions=content/read,content/edit", Uri.UnescapeDataString handler.Requests.[0].RequestUri.Query)

[<Fact>]
let ``a draft write sends If-Match when given and leaves it out when not`` () =
    let draft =
        """{"objectId":101,"version":3,"status":"draft","creatorId":14,"mine":true,"created":"2026-12-23T10:00:00+00:00","modified":"2026-12-23T10:05:00+00:00","initialLanguage":"eng-GB","languages":["eng-GB"]}"""

    let handler = new StubHandler(fun _ -> ok draft)
    use client = client handler
    let body = global.ExponentialCMS.Client.EditorialDraftsUpdateRequest()
    body.Fields.Add(global.ExponentialCMS.Client.EditorialField(Identifier = "title", Value = "Hello"))
    let options = { EditorialDraftsUpdateOptions.Default with IfMatch = Some "\"d3\"" }

    match Api.editorialDraftsUpdateWith options client 101L 3 body |> run with
    | Ok version -> Assert.Equal(3L, version.Version)
    | Error e -> failwithf "unexpected %A" e

    let request = handler.Requests.[0]
    Assert.Equal(HttpMethod("PATCH"), request.Method)
    Assert.Equal("/api/content/v1/editorial/objects/101/versions/3", request.RequestUri.AbsolutePath)
    Assert.Equal("\"d3\"", request.Headers.GetValues("If-Match") |> Seq.head)
    Assert.Contains("\"identifier\":\"title\"", handler.Bodies.[0])

    Api.editorialDraftsUpdate client 101L 3 body |> run |> ignore
    Assert.False(handler.Requests.[1].Headers.Contains("If-Match"))

[<Fact>]
let ``a stale If-Match is a 412 ApiError`` () =
    let body = """{"type":"about:blank","title":"Conflict","status":412,"code":"conflict"}"""
    let handler = new StubHandler(fun _ -> json (enum 412) "application/problem+json" body)
    use client = client handler
    let options = { EditorialDraftsPublishOptions.Default with IfMatch = Some "\"d3\"" }

    match Api.editorialDraftsPublishWith options client 101L 3 |> run with
    | Error(ApiError e) -> Assert.Equal(412, e.Status)
    | other -> failwithf "unexpected %A" other

    Assert.Equal("\"d3\"", handler.Requests.[0].Headers.GetValues("If-Match") |> Seq.head)
