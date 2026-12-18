// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
module ExponentialCMS.Client.FSharp.Tests.Stub

open System
open System.IO
open System.Net
open System.Net.Http
open System.Text
open System.Threading
open System.Threading.Tasks
open ExponentialCMS.Client.FSharp

/// Answers every request with a function of it, and keeps the requests.
type StubHandler(respond: HttpRequestMessage -> HttpResponseMessage) =
    inherit HttpMessageHandler()
    member val Requests = ResizeArray<HttpRequestMessage>()
    /// The body of each request as text ("" without one), read before the client disposes of it.
    member val Bodies = ResizeArray<string>()

    override this.SendAsync(request: HttpRequestMessage, _: CancellationToken) =
        this.Requests.Add request

        this.Bodies.Add(
            if isNull request.Content then
                ""
            else
                request.Content.ReadAsStringAsync().Result
        )

        Task.FromResult(respond request)

let fixture name =
    File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "fixtures", name))

let json (status: HttpStatusCode) (mediaType: string) (body: string) =
    let r = new HttpResponseMessage(status)
    r.Content <- new StringContent(body, Encoding.UTF8, mediaType)
    r

let ok body =
    let r = json HttpStatusCode.OK "application/json" body
    r.Headers.ETag <- Headers.EntityTagHeaderValue("\"v1\"")
    r.Headers.Add("X-Exponential-Schema", Contract.SchemaHash)
    r

/// A client of https://www.example.com whose requests go to the handler.
let client (handler: StubHandler) =
    let http = new HttpClient(handler)
    Client.ofHttpClient http { Client.config "https://www.example.com" with Language = Some "eng-GB" }
