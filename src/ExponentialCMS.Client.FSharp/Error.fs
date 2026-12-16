// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
namespace ExponentialCMS.Client.FSharp

open System
open System.Net.Http

/// The kind of an error answer, from the problem code (or the status when there is no problem).
[<RequireQualifiedAccess>]
type ProblemKind =
    /// 400: a parameter is not valid.
    | BadRequest
    /// 401: the token or API key is missing, expired or not valid.
    | Unauthorized
    /// 403: the user may not read this.
    | Forbidden
    /// 404: not there, or not readable for the user.
    | NotFound
    /// 406: the API cannot answer in a type the request accepts.
    | NotAcceptable
    /// 429: too many requests; wait RetryAfter.
    | RateLimited
    /// The API is switched off on the site.
    | Disabled
    /// 5xx: the server failed.
    | ServerError
    /// Another status.
    | Other

/// An error answer of the API, with its RFC 9457 problem details.
type ApiError =
    {
      /// The kind of the error.
      Kind: ProblemKind
      /// The HTTP status of the answer.
      Status: int
      /// The problem the server sent (application/problem+json); None when the body was not one.
      Problem: Problem option
      /// The message: the title and detail of the problem, or the status.
      Message: string
      /// How long to wait before the next request (429), from Retry-After.
      RetryAfter: TimeSpan option
      /// The address the request was sent to.
      RequestUri: Uri option
      /// The start of the body of the answer (at most 2000 characters).
      ResponseBody: string option
    }

/// Why an operation gave no value.
type ExponentialError =
    /// The server answered with an error.
    | ApiError of ApiError
    /// The ETag given as IfNoneMatch is still current: the caller's copy is up to date (304).
    | NotModified
    /// The answer is not the JSON the contract describes.
    | Decode of message: string * exn
    /// The request did not reach the server, or the answer did not arrive.
    | Transport of HttpRequestException
    /// The request took longer than the timeout of the client.
    | Timeout of exn

/// The questions usually asked of an ExponentialError.
[<RequireQualifiedAccess>]
module ExponentialError =
    /// The kind of an API error; None for the other errors.
    let kind error =
        match error with
        | ApiError e -> Some e.Kind
        | _ -> None

    /// 404: the content is not there, or not readable for the user.
    let isNotFound error = kind error = Some ProblemKind.NotFound

    /// 429: too many requests.
    let isRateLimited error = kind error = Some ProblemKind.RateLimited

    /// 304: the copy of the caller is current.
    let isNotModified error =
        match error with
        | NotModified -> true
        | _ -> false

    /// The problem details of an API error.
    let problem error =
        match error with
        | ApiError e -> e.Problem
        | _ -> None

    /// The request id of the server, to find the request in its log.
    let requestId error =
        problem error |> Option.bind (fun p -> p.RequestId)

    /// A message for a log or a person.
    let message error =
        match error with
        | ApiError e -> e.Message
        | NotModified -> "Not modified (304): the copy given as If-None-Match is current."
        | Decode(m, _) -> m
        | Transport e -> e.Message
        | Timeout e -> "The request timed out: " + e.Message

    /// The error as an exception, to raise it.
    let toException error : exn =
        match error with
        | Transport e -> upcast e
        | Timeout e -> e
        | Decode(m, e) -> InvalidOperationException(m, e) :> exn
        | _ -> InvalidOperationException(message error) :> exn

/// An answer with its status and the headers the contract names.
type Response<'T> =
    {
      /// The value; None when NotModified.
      Value: 'T option
      /// The HTTP status (200, or 304 when NotModified).
      StatusCode: int
      /// True when the ETag given as IfNoneMatch is still current.
      NotModified: bool
      /// The ETag of the answer, for the next IfNoneMatch.
      ETag: string option
      /// The schema hash of the contract the server follows (X-Exponential-Schema); compare it with Contract.SchemaHash.
      SchemaHash: string option
      /// The cache tags of the answer (X-Exponential-Cache-Tags), for purging.
      CacheTags: string option
    }
