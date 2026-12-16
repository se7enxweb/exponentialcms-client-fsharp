// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
namespace ExponentialCMS.Client.FSharp

open System
open System.Net.Http
open System.Threading
open System.Threading.Tasks

/// The client of ExponentialCMS.Client every operation is sent with. It holds an HttpClient: create one per site and
/// keep it (or give it the HttpClient of an IHttpClientFactory with Client.ofHttpClient).
type ExponentialClient = global.ExponentialCMS.Client.ExponentialClient

/// The site and the credentials of a client.
type ClientConfig =
    {
      /// The address of the site (https://www.example.com) or of its API (.../api/content/v1).
      BaseUrl: Uri
      /// The path of the API below the site; default api/content/v1.
      ApiPath: string option
      /// A personal API key (expk_...); without a key or token the requests run as the anonymous user.
      ApiKey: string option
      /// An OAuth2 access token; it is sent instead of the API key.
      AccessToken: string option
      /// Asked for a token before every request (a token that expires); its answer goes before AccessToken.
      TokenProvider: (CancellationToken -> Task<string>) option
      /// The translation every request reads unless it sets its own (eng-GB).
      Language: string option
      /// The image aliases every request lists unless it sets its own (comma separated).
      ImageAliases: string option
      /// The timeout of a request (default of HttpClient: 100 seconds); only for a client that creates its HttpClient.
      Timeout: TimeSpan option
      /// The User-Agent header; default ExponentialCMS.Client/<version>.
      UserAgent: string option
    }

/// Creates clients.
[<RequireQualifiedAccess>]
module Client =
    /// The configuration of a site without credentials: Client.config "https://www.example.com".
    let config (baseUrl: string) =
        { BaseUrl = Uri(baseUrl, UriKind.Absolute)
          ApiPath = None
          ApiKey = None
          AccessToken = None
          TokenProvider = None
          Language = None
          ImageAliases = None
          Timeout = None
          UserAgent = None }

    /// The options of ExponentialCMS.Client for a configuration.
    let toOptions (config: ClientConfig) =
        let options = global.ExponentialCMS.Client.ExponentialClientOptions()
        options.BaseUrl <- config.BaseUrl
        options.ApiPath <- Option.toObj config.ApiPath
        options.ApiKey <- Option.toObj config.ApiKey
        options.AccessToken <- Option.toObj config.AccessToken
        options.Language <- Option.toObj config.Language
        options.ImageAliases <- Option.toObj config.ImageAliases
        options.Timeout <- Option.toNullable config.Timeout
        options.UserAgent <- Option.toObj config.UserAgent
        match config.TokenProvider with
        | Some provider -> options.TokenProvider <- Func<CancellationToken, Task<string>>(provider)
        | None -> ()
        options

    /// A client with its own HttpClient (dispose the client when done).
    let create (config: ClientConfig) = new ExponentialClient(toOptions config)

    /// A client of a site without credentials.
    let ofUrl (baseUrl: string) = create (config baseUrl)

    /// A client on an HttpClient the caller owns (from IHttpClientFactory, or with its own handler).
    let ofHttpClient (httpClient: HttpClient) (config: ClientConfig) =
        new ExponentialClient(httpClient, toOptions config)

    /// The address every operation is relative to, ending in /api/content/v1/.
    let apiBaseUrl (client: ExponentialClient) = client.ApiBaseUrl
