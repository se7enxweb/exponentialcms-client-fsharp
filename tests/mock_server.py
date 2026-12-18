#!/usr/bin/env python3
"""A stand-in for an Exponential installation in CI: python3 tests/mock_server.py [port]

Answers the operations of the core contract under /api/content/v1 from a small fixed content tree (the home page,
location 2, with three articles below it), with the headers the contract names (ETag, X-Exponential-Schema,
X-Exponential-Cache-Tags), 304 for a current If-None-Match, cursor paging, and RFC 9457 problems for errors.
A request with an Authorization header other than "Bearer expk_test" is answered 401, as a site answers a bad key.
"""
import http.server
import json
import pathlib
import sys
import urllib.parse

HERE = pathlib.Path(__file__).parent
VERSION = json.loads((HERE / "fixtures" / "version.json").read_text())
CONTRACT = HERE.parent / "schema" / "exponential-core.openapi.json"
PREFIX = "/api/content/v1"
GOOD_KEY = "Bearer expk_test"


def rich_text(text):
    return {"html": f"<p>{text}</p>", "text": text, "xml": f"<section><paragraph>{text}</paragraph></section>", "links": []}


def location(location_id, content_id, parent_id, alias, depth):
    return {"id": location_id, "remoteId": f"loc-{location_id}", "parentId": parent_id, "contentId": content_id,
            "depth": depth, "pathString": f"/1/2/{location_id}/" if location_id != 2 else "/1/2/", "priority": 0,
            "hidden": False, "invisible": False, "urlAlias": alias, "href": f"{PREFIX}/locations/{location_id}",
            "childrenHref": f"{PREFIX}/locations/{location_id}/children"}


def content(content_id, location_id, parent_id, class_identifier, name, alias, fields, depth):
    return {"id": content_id, "remoteId": f"remote-{content_id}", "classIdentifier": class_identifier,
            "className": class_identifier.title(), "name": name, "language": "eng-GB", "languages": ["eng-GB"],
            "mainLanguage": "eng-GB", "published": "2026-12-01T10:00:00+00:00", "modified": "2026-12-02T11:30:00+00:00",
            "ownerId": 14, "sectionId": 1, "mainLocationId": location_id, "url": alias,
            "location": location(location_id, content_id, parent_id, alias, depth), "href": f"{PREFIX}/content/{content_id}",
            "fields": fields}


ITEMS = [
    content(1, 2, 1, "folder", "Home", "/", {"name": "Home", "description": rich_text("Welcome to the demo site.")}, 1),
    content(101, 201, 2, "article", "Fitness basics", "/fitness-basics", {
        "title": "Fitness basics", "body": rich_text("How to start with fitness."), "rating": 4,
        "image": {"alt": "A runner", "url": "/var/site/storage/images/runner.jpg", "width": 1200, "height": 800,
                  "mimeType": "image/jpeg", "focalPoint": {"x": 50, "y": 40},
                  "variations": [{"alias": "small", "url": "/var/site/storage/images/runner_small.jpg", "width": 300,
                                  "height": 200, "mimeType": "image/jpeg"}]},
        "tags": ["fitness", "start"]}, 2),
    content(102, 202, 2, "article", "Healthy breakfast", "/healthy-breakfast",
            {"title": "Healthy breakfast", "body": rich_text("Oats, fruit and fitness."), "image": None}, 2),
    content(103, 203, 2, "folder", "Running in winter", "/running-in-winter",
            {"name": "Running in winter", "description": rich_text("Cold weather training.")}, 2),
]
BY_CONTENT = {c["id"]: c for c in ITEMS}
BY_LOCATION = {c["mainLocationId"]: c for c in ITEMS}
CLASSES = [{"identifier": i, "name": i.title(), "description": None, "schema": i.title(), "graphqlType": i.title(),
            "container": i == "folder", "itemsHref": f"{PREFIX}/search?q=*&class={i}",
            "fields": [{"identifier": "title", "name": "Title", "description": None, "datatype": "ezstring",
                        "required": True, "translatable": True, "searchable": True}]} for i in ("article", "folder")]


def page(items, query, base):
    limit = int(query.get("limit", ["25"])[0])
    offset = int(query.get("cursor", query.get("offset", ["0"]))[0])
    chunk = items[offset:offset + limit]
    more = offset + limit < len(items)
    return {"items": chunk, "total": len(items), "limit": limit, "offset": offset,
            "nextCursor": str(offset + limit) if more else None,
            "links": {"self": base, "next": f"{base}&cursor={offset + limit}" if more else None, "prev": None}}


def filter_classes(items, query):
    if "class" not in query:
        return items
    wanted = set(query["class"][0].split(","))
    return [c for c in items if c["classIdentifier"] in wanted]


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def problem(self, status, code, title, detail=None):
        self.send(status, {"type": "about:blank", "title": title, "status": status, "detail": detail, "code": code,
                           "requestId": "mock-1"}, "application/problem+json")

    def send(self, status, document, content_type="application/json", etag=None):
        body = json.dumps(document).encode()
        if etag and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Exponential-Schema", VERSION["schemaHash"])
        if status == 429:
            self.send_header("Retry-After", "7")
        if etag:
            self.send_header("ETag", etag)
            self.send_header("X-Exponential-Cache-Tags", "c" + etag.strip('"'))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query)
        path = url.path
        auth = self.headers.get("Authorization")
        if auth is not None and auth != GOOD_KEY:
            return self.problem(401, "unauthorized", "Unauthorized", "The key is not valid.")
        if not path.startswith(PREFIX + "/"):
            return self.problem(404, "not_found", "Not found")
        route = path[len(PREFIX):].strip("/").split("/")
        route = [urllib.parse.unquote(r) for r in route]

        if route == ["version"]:
            return self.send(200, VERSION, etag='"version"')
        if route == ["openapi.json"]:
            return self.send(200, json.loads(CONTRACT.read_text()))
        if route == ["whoami"]:  # not in the contract: lets tests see what the client sent
            return self.send(200, {"authorization": auth, "userAgent": self.headers.get("User-Agent"),
                                   "query": {k: v[0] for k, v in query.items()}})
        if route == ["ratelimited"]:  # not in the contract: a 429 problem with Retry-After
            return self.problem(429, "rate_limited", "Too many requests")
        if route == ["classes"]:
            return self.send(200, {"items": CLASSES, "schemaHash": VERSION["schemaHash"]})
        if len(route) == 2 and route[0] == "classes":
            for c in CLASSES:
                if c["identifier"] == route[1]:
                    return self.send(200, c)
            return self.problem(404, "not_found", "Not found", f"No class {route[1]}.")
        if len(route) == 2 and route[0] == "content" and route[1].isdigit():
            item = BY_CONTENT.get(int(route[1]))
            return self.send(200, item, etag=f'"c{item["id"]}"') if item else self.problem(404, "not_found", "Not found")
        if len(route) == 3 and route[:2] == ["content", "remote"]:
            for item in ITEMS:
                if item["remoteId"] == route[2]:
                    return self.send(200, item, etag=f'"c{item["id"]}"')
            return self.problem(404, "not_found", "Not found")
        if len(route) >= 2 and route[0] == "locations" and route[1].isdigit():
            location_id = int(route[1])
            item = BY_LOCATION.get(location_id)
            if item is None:
                return self.problem(404, "not_found", "Not found", f"No location {location_id}.")
            if len(route) == 2:
                return self.send(200, item, etag=f'"c{item["id"]}"')
            if route[2:] == ["children"]:
                children = [c for c in ITEMS if c["location"]["parentId"] == location_id and c is not item]
                return self.send(200, page(filter_classes(children, query), query, self.path))
        if route == ["resolve"]:
            wanted = "/" + (query.get("urlAlias") or query.get("path") or [""])[0].strip("/")
            for item in ITEMS:
                if item["url"] == wanted:
                    return self.send(200, item, etag=f'"c{item["id"]}"')
            return self.problem(404, "not_found", "Not found", f"Nothing at {wanted}.")
        if route == ["search"]:
            if "q" not in query:
                return self.problem(400, "bad_request", "Bad request", "q is required.")
            words = query["q"][0].lower()
            hits = [c for c in ITEMS if words in json.dumps(c).lower()]
            return self.send(200, page(filter_classes(hits, query), query, self.path))
        return self.problem(404, "not_found", "Not found")

    def log_message(self, *args):
        pass


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
