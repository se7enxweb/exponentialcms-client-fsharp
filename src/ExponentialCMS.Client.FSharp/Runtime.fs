// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
namespace ExponentialCMS.Client.FSharp

open System
open System.Net.Http
open System.Runtime.ExceptionServices
open System.Text.Json
open System.Threading.Tasks

/// Sends the calls of the generated operations and turns their answers and exceptions into results.
module internal Runtime =
    type ApiException = global.ExponentialCMS.Client.ExponentialApiException
    type RateLimitedException = global.ExponentialCMS.Client.ExponentialRateLimitedException

    let private kindOf (e: ApiException) =
        match e with
        | :? global.ExponentialCMS.Client.ExponentialBadRequestException -> ProblemKind.BadRequest
        | :? global.ExponentialCMS.Client.ExponentialUnauthorizedException -> ProblemKind.Unauthorized
        | :? global.ExponentialCMS.Client.ExponentialForbiddenException -> ProblemKind.Forbidden
        | :? global.ExponentialCMS.Client.ExponentialNotFoundException -> ProblemKind.NotFound
        | :? global.ExponentialCMS.Client.ExponentialNotAcceptableException -> ProblemKind.NotAcceptable
        | :? RateLimitedException -> ProblemKind.RateLimited
        | :? global.ExponentialCMS.Client.ExponentialDisabledException -> ProblemKind.Disabled
        | :? global.ExponentialCMS.Client.ExponentialServerException -> ProblemKind.ServerError
        | _ -> ProblemKind.Other

    /// The error of an exception of the .NET client; None for an exception that is not one (it is raised again).
    let classify (ct: System.Threading.CancellationToken) (e: exn) : ExponentialError option =
        let e =
            match e with
            | :? AggregateException as a when a.InnerExceptions.Count = 1 -> a.InnerException
            | _ -> e

        match e with
        | :? ApiException as api when (api.InnerException :? JsonException) -> Some(Decode(api.Message, api.InnerException))
        | :? ApiException as api ->
            Some(
                ApiError
                    { Kind = kindOf api
                      Status = api.StatusCode
                      Problem = api.Problem |> Option.ofObj |> Option.map Convert.ofProblem
                      Message = api.Message
                      RetryAfter =
                        match api with
                        | :? RateLimitedException as r -> Option.ofNullable r.RetryAfter
                        | _ -> None
                      RequestUri = Option.ofObj api.RequestUri
                      ResponseBody = Option.ofObj api.ResponseBody }
            )
        | :? JsonException as j -> Some(Decode(j.Message, j))
        | :? HttpRequestException as h -> Some(Transport h)
        | :? OperationCanceledException when not ct.IsCancellationRequested -> Some(Timeout e)
        | _ -> None

    let private response (convert: 'c -> 't) (r: global.ExponentialCMS.Client.ExponentialResponse<'c>) : Response<'t> =
        { Value =
            if r.NotModified || isNull (box r.Value) then
                None
            else
                Some(convert r.Value)
          StatusCode = r.StatusCode
          NotModified = r.NotModified
          ETag = Option.ofObj r.ETag
          SchemaHash = Option.ofObj r.SchemaHash
          CacheTags = Option.ofObj r.CacheTags }

    /// Sends a call and converts its answer; the exceptions of the client become errors, except a cancellation the
    /// caller asked for.
    let send
        (ct: System.Threading.CancellationToken)
        (call: System.Threading.CancellationToken -> Task<global.ExponentialCMS.Client.ExponentialResponse<'c>>)
        (convert: 'c -> 't)
        : Task<Result<Response<'t>, ExponentialError>> =
        task {
            try
                let! r = call ct
                return Ok(response convert r)
            with e ->
                match classify ct e with
                | Some error -> return Error error
                | None ->
                    ExceptionDispatchInfo.Capture(e).Throw()
                    return Unchecked.defaultof<_>
        }

    let private value (result: Result<Response<'t>, ExponentialError>) =
        match result with
        | Ok { Value = Some v } -> Ok v
        | Ok _ -> Error NotModified
        | Error e -> Error e

    let valueAsync (answer: Async<Result<Response<'t>, ExponentialError>>) =
        async {
            let! result = answer
            return value result
        }

    let valueTask (answer: Task<Result<Response<'t>, ExponentialError>>) =
        task {
            let! result = answer
            return value result
        }
