// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
// Lists the content below a location, page by page, then searches:
//   dotnet run --project examples/ExponentialCMS.FSharp.Example -- https://www.example.com 2 fitness
open System
open ExponentialCMS.Client.FSharp

let rec children client locationId cursor =
    async {
        let options = { ListChildrenOptions.Default with Limit = Some 25; Cursor = cursor; Sort = Some SortField.Published }

        match! Api.listChildrenWith options client locationId with
        | Ok page ->
            for item in page.Items do
                let image =
                    Fields.image "image" item.Fields
                    |> Option.bind (fun i -> i.Url)
                    |> Option.map (sprintf " image %s")
                    |> Option.defaultValue ""

                printfn "%d %s (%s)%s" item.Id item.Name item.ClassIdentifier image

            match page.NextCursor with
            | Some next -> return! children client locationId (Some next)
            | None -> return Ok()
        | Error e -> return Error e
    }

[<EntryPoint>]
let main argv =
    let site = if argv.Length > 0 then argv.[0] else "https://www.example.com"
    let location = if argv.Length > 1 then int64 argv.[1] else 2L
    let words = if argv.Length > 2 then argv.[2] else "news"
    let key = Environment.GetEnvironmentVariable "EXPONENTIAL_API_KEY"
    use client = Client.create { Client.config site with ApiKey = Option.ofObj key }

    let run =
        async {
            match! children client location None with
            | Error e -> return Error e
            | Ok() ->
                match! Api.search client words with
                | Ok page ->
                    printfn "Search \"%s\": %d hits" words page.Total
                    return Ok()
                | Error e -> return Error e
        }

    match Async.RunSynchronously run with
    | Ok() -> 0
    | Error e ->
        eprintfn "%s" (ExponentialError.message e)
        1
