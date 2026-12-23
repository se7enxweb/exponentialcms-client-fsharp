#!/usr/bin/env python3
"""Generates the F# part of the client from the contract: scripts/generate.py [contract.json] [output directory]

Writes src/ExponentialCMS.Client.FSharp/Generated/:

- Types.g.fs  an F# record for every schema of the contract (option for what may be null or missing, list for arrays,
              Map for objects of free keys), modules of the string values the contract names, and the internal
              conversions from the classes of the .NET client ExponentialCMS.Client;
- Api.g.fs    the enumerations of the parameters as unions, an options record per operation, and every operation (GET,
              POST, PUT, PATCH, DELETE; a JSON request body is the request class of ExponentialCMS.Client) as
              functions of the modules Api (Async) and TaskApi (Task), each giving Result<_, ExponentialError>, and
              resolve, which sends a URL alias as urlAlias and path;
- Fields.g.fs a reader per value type for the fields of a content (Fields.image "image" content).

The F# layer calls ExponentialCMS.Client, which is generated from the same contract by the same naming rules
(TYPE_NAMES, pascal(), the inline classes named owner + property): the names here must stay those of that package.
The output only depends on the contract, so CI regenerates it and fails when the committed files differ. A construct
of the contract this generator does not know is an error, never a guess. Never edit the generated files: change this
script (or the contract) and run it again. Python 3.9+, standard library only.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# CONTRACT=core|extended picks the kernel document, as in scripts/sync-contract.sh (default extended)
CONTRACT_NAME = os.environ.get("CONTRACT", "extended")
if CONTRACT_NAME not in ("core", "extended"):
    sys.exit(f"FAIL CONTRACT={CONTRACT_NAME}: use core or extended")
CONTRACT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "schema", f"exponential-{CONTRACT_NAME}.openapi.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "src", "ExponentialCMS.Client.FSharp", "Generated")
NAMESPACE = "ExponentialCMS.Client.FSharp"
CS = "global.ExponentialCMS.Client."

# The names ExponentialCMS.Client gives (schema names that would collide with System types).
TYPE_NAMES = {"Version": "ContractVersion", "Range": "RangeOption"}
# Names of the F# records that differ from the C# class, because the C# name shadows an F# core type or module.
FS_NAMES = {"Option": "OptionChoice"}
# Enumerations of shared parameters, by the name of the parameter in components/parameters.
PARAMETER_ENUM_NAMES = {"Sort": "SortField", "Order": "SortOrder"}
# Parameter names that are keywords or read badly as one.
PARAMETER_NAMES = {"class": "classes"}
SCHEMA_KEYS = {"type", "properties", "required", "items", "enum", "allOf", "oneOf", "anyOf", "$ref", "description",
               "format", "minimum", "maximum", "deprecated", "example", "examples", "title", "default",
               "additionalProperties", "nullable", "const", "minItems", "maxItems", "pattern", "minLength", "maxLength",
               "uniqueItems", "exclusiveMinimum", "exclusiveMaximum", "readOnly", "writeOnly"}
KEYWORDS = {"abstract", "and", "as", "assert", "base", "begin", "class", "default", "delegate", "do", "done", "downcast",
            "downto", "elif", "else", "end", "exception", "extern", "false", "finally", "fixed", "for", "fun", "function",
            "global", "if", "in", "inherit", "inline", "interface", "internal", "lazy", "let", "match", "member", "module",
            "mutable", "namespace", "new", "not", "null", "of", "open", "or", "override", "private", "public", "rec",
            "return", "select", "sig", "static", "struct", "then", "to", "true", "try", "type", "upcast", "use", "val",
            "void", "when", "while", "with", "yield", "const", "include", "process", "params", "parallel",
            # reserved for future use, or reserved because of OCaml
            "atomic", "break", "checked", "component", "constraint", "constructor", "continue", "eager", "event",
            "functor", "method", "mixin", "object", "protected", "pure", "sealed", "tailcall", "trait", "virtual",
            "volatile", "asr", "land", "lor", "lsl", "lsr", "lxor", "mod", "sig"}

doc = json.load(open(CONTRACT, encoding="utf-8"))
schemas = doc.get("components", {}).get("schemas", {})
schema_hash = doc["info"].get("x-exponential-schema-hash", "")


def fail(message):
    print(f"FAIL {message}", file=sys.stderr)
    sys.exit(1)


def pascal(name):
    parts = re.split(r"[^A-Za-z0-9]+", name)
    out = ""
    for part in parts:
        if not part:
            continue
        if part.isupper() and len(part) > 1:
            part = part.lower()
        out += part[0].upper() + part[1:]
    if out and out[0].isdigit():
        out = "_" + out
    return out


def camel(name):
    p = pascal(name)
    return p[0].lower() + p[1:] if p else p


def ident(name):
    return f"``{name}``" if name in KEYWORDS else name


def cs_name(schema_name):
    return TYPE_NAMES.get(schema_name, pascal(schema_name))


def fs_name(cs):
    return FS_NAMES.get(cs, cs)


def ref_name(ref):
    if not ref.startswith("#/components/schemas/"):
        fail(f"the generator does not know the reference {ref}")
    name = ref.split("/")[-1]
    if name not in schemas:
        fail(f"the reference {ref} names no schema")
    return cs_name(name)


def check(schema, where):
    unknown = {k for k in schema if k not in SCHEMA_KEYS and not k.startswith("x-")}
    if unknown:
        fail(f"{where}: the generator does not know {sorted(unknown)}")


def xml(text):
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def doc_lines(text, indent):
    lines = xml(text).strip().splitlines() or [""]
    return "\n".join(f"{indent}/// {line.strip()}".rstrip() for line in lines)


def split_nullable(schema, where):
    """The schema without its null alternative, and whether null is allowed (the rules of ExponentialCMS.Client)."""
    if "oneOf" in schema or "anyOf" in schema:
        options = schema.get("oneOf") or schema.get("anyOf")
        rest = [o for o in options if o.get("type") != "null"]
        if len(rest) != 1:
            return {}, len(rest) != len(options)  # several shapes: a JsonElement, as in ExponentialCMS.Client
        merged = dict(rest[0])
        if "description" in schema:
            merged.setdefault("description", schema["description"])
        return merged, len(rest) != len(options)
    t = schema.get("type")
    if isinstance(t, list):
        rest = [x for x in t if x != "null"]
        s = dict(schema)
        s["type"] = rest[0] if len(rest) == 1 else None  # several types: a JsonElement
        return s, "null" in t
    return schema, False


classes = {}  # C# class name -> dict(description, base, props)
constants = {}  # module name -> (description, [values])


def ir_of(schema, owner, prop, where):
    """(ir, nullable): ir is ("str",) ("long",) ("double",) ("bool",) ("date",) ("json",) ("dict",) ("ref", C# name)
    or ("list", item ir, item nullable)."""
    check(schema, where)
    schema, nullable = split_nullable(schema, where)
    check(schema, where)
    if "$ref" in schema:
        return ("ref", ref_name(schema["$ref"])), nullable
    t = schema.get("type")
    if t == "string":
        return (("date",) if schema.get("format") == "date-time" else ("str",)), nullable
    if t == "integer":
        return ("long",), nullable
    if t == "number":
        return ("double",), nullable
    if t == "boolean":
        return ("bool",), nullable
    if t == "array":
        if "items" not in schema:
            fail(f"{where}: an array without items")
        item_schema, item_nullable = split_nullable(schema["items"], where + "[]")
        item, _ = ir_of(schema["items"], owner, prop + "Item", where + "[]")
        if "$ref" in item_schema:
            item_nullable = False
        return ("list", item, item_nullable), nullable
    if t == "object" or "properties" in schema or "allOf" in schema:
        if schema.get("properties") or schema.get("allOf"):
            name = owner + pascal(prop)
            add_class(name, schema, where)
            return ("ref", name), nullable
        return ("dict",), nullable
    if t is None and not schema.get("properties"):
        return ("json",), nullable
    fail(f"{where}: the type {t!r}")


def add_class(name, schema, where):
    if name in classes:
        return
    check(schema, where)
    entry = {"description": schema.get("description", ""), "base": None, "props": []}
    classes[name] = entry
    own = [schema] if "properties" in schema else []
    for part in schema.get("allOf", []):
        if "$ref" in part and entry["base"] is None:
            entry["base"] = ref_name(part["$ref"])
        else:
            own.append(part)
    for part in own:
        required = set(part.get("required", []))
        for prop, prop_schema in part.get("properties", {}).items():
            at = f"{where}.{prop}"
            ir, nullable = ir_of(prop_schema, name, prop, at)
            base_schema, _ = split_nullable(prop_schema, at)
            if prop not in required:
                nullable = True
            member = pascal(prop)
            if member == name:
                member += "Value"
            values = base_schema.get("enum") or prop_schema.get("enum")
            if values and ir == ("str",):
                constants[name + pascal(prop) + "s"] = (
                    f"The values of {name}.{member} the contract names.", [v for v in values if v is not None])
            entry["props"].append({"json": prop, "name": member, "ir": ir, "nullable": nullable,
                                   "description": prop_schema.get("description") or base_schema.get("description") or ""})


for schema_name, schema in schemas.items():
    add_class(cs_name(schema_name), schema, schema_name)


def all_props(name):
    c = classes[name]
    return (all_props(c["base"]) if c["base"] else []) + c["props"]


def fs_type(ir, nullable):
    kind = ir[0]
    if kind == "list":
        inner = fs_type(ir[1], ir[2])
        t = f"{inner} list"
    else:
        t = {"str": "string", "long": "int64", "double": "float", "bool": "bool", "date": "DateTimeOffset",
             "json": "JsonElement", "dict": "Map<string, JsonElement>"}.get(kind) or (fs_name(ir[1]) if kind == "ref" else None)
        if t is None:
            fail(f"the type {ir}")
    if nullable:
        return f"({t}) option" if " " in t else f"{t} option"
    return t


VALUE = {"long", "double", "bool", "date", "json"}


def conv_fun(ir, nullable):
    """An F# function from the C# value to the F# value."""
    kind = ir[0]
    if kind == "str":
        base = "Option.ofObj" if nullable else "str"
        return base
    if kind in VALUE:
        return "Option.ofNullable" if nullable else "id"
    if kind == "dict":
        base = "ofDict"
    elif kind == "ref":
        base = "of" + ir[1]
    elif kind == "list":
        base = f"listOf ({conv_fun(ir[1], ir[2])})"
    else:
        fail(f"the type {ir}")
    return f"Option.ofObj >> Option.map ({base})" if nullable else base


def conv_expr(ir, nullable, expr):
    f = conv_fun(ir, nullable)
    if f == "id":
        return expr
    if " " in f or ">>" in f:
        return f"({f}) {expr}"
    return f"{f} {expr}"


HEADER = f"""// <auto-generated>
// Generated by scripts/generate.py from the Exponential {CONTRACT_NAME} contract (schema {schema_hash}). Do not edit.
// SPDX-License-Identifier: MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later
// </auto-generated>
"""

# Types.g.fs
out = [HEADER, f"namespace {NAMESPACE}\n", "open System", "open System.Collections.Generic", "open System.Text.Json\n"]
first = True
for name, c in classes.items():
    fs = fs_name(name)
    summary = c["description"] or f"The {name} value of the contract."
    keyword = "type" if first else "and"
    first = False
    out.append(f"{doc_lines(summary, '')}\n{keyword} {fs} =\n    {{")
    for p in all_props(name):
        summary = p["description"] or f"The {p['json']} value of the answer."
        out.append(f"{doc_lines(summary, '      ')}\n"
                   f"      {ident(p['name'])}: {fs_type(p['ir'], p['nullable'])}")
    out.append("    }\n")
for name, (description, values) in constants.items():
    out.append(f"/// {xml(description)}\n[<RequireQualifiedAccess>]\nmodule {name} =")
    seen = set()
    for v in values:
        member = pascal(v)
        if member in seen:
            fail(f"{name}: two values are named {member}")
        seen.add(member)
        out.append(f"    /// <c>{xml(v)}</c>\n    [<Literal>]\n    let {ident(member)} = \"{v}\"\n")
out.append("/// The conversions from the classes of ExponentialCMS.Client.\nmodule internal Convert =")
out.append("    let str (value: string) = if isNull value then \"\" else value\n")
out.append("    let listOf (f: 'a -> 'b) (items: List<'a>) =\n        if isNull items then [] else items |> Seq.map f |> List.ofSeq\n")
out.append("    let ofDict (values: Dictionary<string, JsonElement>) =\n"
           "        if isNull values then Map.empty else values |> Seq.map (fun kv -> kv.Key, kv.Value) |> Map.ofSeq\n")
first = True
for name in classes:
    fs = fs_name(name)
    keyword = "let rec" if first else "and"
    first = False
    props = all_props(name)
    lines = [f"    {keyword} of{name} (value: {CS}{name}) : {fs} ="]
    for i, p in enumerate(props):
        lead = f"{{ {fs}." if i == 0 else "  "
        lines.append(f"        {lead}{ident(p['name'])} = {conv_expr(p['ir'], p['nullable'], 'value.' + p['name'])}")
    if not props:
        fail(f"{name}: a schema without properties")
    lines[-1] += " }"
    out.append("\n".join(lines) + "\n")
types_fs = "\n".join(out)


# Operations.
def resolve(obj):
    while "$ref" in obj:
        node = doc
        for key in obj["$ref"].lstrip("#/").split("/"):
            node = node[key]
        obj = node
    return obj


enums = {}  # F# union name -> (description, [values])
operations = []
for path, item in doc.get("paths", {}).items():
    for method, op in item.items():
        if method == "parameters":
            continue
        if method not in ("get", "post", "put", "patch", "delete"):
            fail(f"{method.upper()} {path}: the generator does not know the method")
        params = []
        if_match = False
        for raw in item.get("parameters", []) + op.get("parameters", []):
            ref = raw.get("$ref", "")
            p = resolve(raw)
            if p["in"] == "header":
                # If-None-Match makes a read conditional (304, from the responses below), If-Match a write (412 when
                # what it changes has changed since it was read); ExponentialCMS.Client sends both
                if p["name"] == "If-Match":
                    if_match = True
                elif p["name"] != "If-None-Match":
                    fail(f"{op['operationId']}: the header parameter {p['name']}")
                continue
            if p["in"] not in ("path", "query"):
                fail(f"{op['operationId']}: a parameter in {p['in']}")
            schema = p.get("schema", {})
            check(schema, f"{op['operationId']}.{p['name']}")
            name = PARAMETER_NAMES.get(p["name"], camel(p["name"]))
            if schema.get("enum"):
                component = ref.split("/")[-1] if ref else None
                enum = (PARAMETER_ENUM_NAMES.get(component) if component else None) or pascal(op["operationId"]) + pascal(p["name"])
                enums[enum] = (p.get("description", ""), schema["enum"])
                kind = ("enum", enum)
            elif schema.get("type") == "integer":
                kind = ("long",) if p["name"].endswith("Id") else ("int",)
            elif schema.get("type") == "boolean":
                kind = ("bool",)
            elif schema.get("type") == "array":
                kind = ("list",)  # a string of ExponentialCMS.Client, comma separated
            else:
                kind = ("str",)  # a string, as in ExponentialCMS.Client
            params.append({"wire": p["name"], "in": p["in"], "name": name, "kind": kind,
                           "required": bool(p.get("required")) or p["in"] == "path", "description": p.get("description", "")})
        body = None
        if op.get("requestBody"):
            # the request class of ExponentialCMS.Client: the schema's class, or <Operation>Request
            body_schema = op["requestBody"].get("content", {}).get("application/json", {}).get("schema")
            if body_schema is None:
                fail(f"{op['operationId']}: only application/json request bodies are known")
            body = {"type": ref_name(body_schema["$ref"]) if "$ref" in body_schema else pascal(op["operationId"]) + "Request",
                    "required": bool(op["requestBody"].get("required")),
                    "description": op["requestBody"].get("description", "")}
        ok = op.get("responses", {}).get("200", {})
        schema = ok.get("content", {}).get("application/json", {}).get("schema", {})
        result = ref_name(schema["$ref"]) if "$ref" in schema else None
        operations.append({"id": op["operationId"], "path": path, "method": method.upper(), "body": body,
                           "params": sorted(params, key=lambda p: not p["required"]),
                           "summary": op.get("summary", "") or op["operationId"], "description": op.get("description", ""),
                           "result": result, "notModified": "304" in op.get("responses", {}), "ifMatch": if_match})

PARAM_TYPES = {"long": "int64", "int": "int", "bool": "bool", "str": "string", "list": "string list"}


def param_type(p):
    return p["kind"][1] if p["kind"][0] == "enum" else PARAM_TYPES[p["kind"][0]]


out = [HEADER, f"namespace {NAMESPACE}\n", "open System.Text.Json", "open System.Threading", "open System.Threading.Tasks\n"]
for name, (description, values) in enums.items():
    out.append(f"{doc_lines(description, '')}\n[<RequireQualifiedAccess>]\ntype {name} =")
    out += [f"    /// <c>{xml(v)}</c>\n    | {pascal(v)}" for v in values]
    out.append("")
for op in operations:
    name = pascal(op["id"]) + "Options"
    optional = [p for p in op["params"] if not p["required"]]
    out.append(f"/// The optional parameters of {op['id']} ({op['method']} {op['path']}); start from {name}.Default.\ntype {name} =\n    {{")
    for p in optional:
        out.append(f"{doc_lines(p['description'], '      ')}\n      {ident(pascal(p['name']))}: {param_type(p)} option")
    body = op["body"]
    if body and not body["required"]:
        out.append(f"      /// The JSON request body.\n      Body: {CS}{body['type']} option")
    if op["ifMatch"]:
        out.append("      /// The ETag of what the change is about, as the caller read it: when it changed since, the server answers\n"
                   "      /// 412 and nothing is written. Without it the change is not checked.\n"
                   "      IfMatch: string option")
    if op["notModified"]:
        out.append("      /// The ETag of an answer the caller has: when it is still current, the answer is NotModified.\n"
                   "      IfNoneMatch: string option")
    optional_body = bool(body and not body["required"])
    if not optional and not op["notModified"] and not op["ifMatch"] and not optional_body:
        out.append("      /// Nothing to set.\n      Unused: unit")
    out.append("    }")
    defaults = [f"{ident(pascal(p['name']))} = None" for p in optional] + (["Body = None"] if optional_body else []) + (
        ["IfMatch = None"] if op["ifMatch"] else []) + (["IfNoneMatch = None"] if op["notModified"] else [])
    defaults = defaults or ["Unused = ()"]
    out.append(f"    /// No optional parameter set.\n    static member Default: {name} = {{ " + "; ".join(defaults) + " }\n")

out.append("module internal Parameters =")
for name, (description, values) in enums.items():
    out.append(f"    let {camel(name)} (value: {name}) =\n        match value with")
    out += [f"        | {name}.{pascal(v)} -> global.ExponentialCMS.Client.{name}.{pascal(v)}" for v in values]
    out.append("")


def call(op, client="client"):
    args = []
    body = op["body"]
    required_count = len([p for p in op["params"] if p["required"]])
    for i, p in enumerate(op["params"] + [None]):
        if body and i == required_count:
            # the request body follows the required parameters, as in ExponentialCMS.Client
            args.append("body" if body["required"] else "body = Option.toObj options.Body")
        if p is None:
            break
        n = ident(p["name"])
        if p["required"]:
            if p["kind"][0] == "enum":
                args.append(f"Parameters.{camel(p['kind'][1])} {n}")
            elif p["kind"][0] == "list":
                args.append(f"System.String.Join(\",\", {n})")
            else:
                args.append(n)
            continue
        field = f"options.{ident(pascal(p['name']))}"
        if p["kind"][0] == "list":
            value = f"(match {field} with Some items -> System.String.Join(\",\", items) | None -> null)"
        elif p["kind"][0] == "enum":
            value = f"(Option.toNullable (Option.map Parameters.{camel(p['kind'][1])} {field}))"
        elif p["kind"][0] == "str":
            value = f"(Option.toObj {field})"
        else:
            value = f"(Option.toNullable {field})"
        args.append(f"{ident(p['name'])} = {value}")
    if op["ifMatch"]:
        args.append("ifMatch = (Option.toObj options.IfMatch)")
    if op["notModified"]:
        args.append("ifNoneMatch = (Option.toObj options.IfNoneMatch)")
    args.append("cancellationToken = ct")
    return f"{client}.{pascal(op['id'])}WithResponseAsync({', '.join(args)})"


def signature(op):
    parts = [f"({ident(p['name'])}: {param_type(p)})" for p in op["params"] if p["required"]]
    if op["body"] and op["body"]["required"]:
        parts.append(f"(body: {CS}{op['body']['type']})")
    return " ".join(parts)


def args_of(op):
    parts = [ident(p["name"]) for p in op["params"] if p["required"]]
    if op["body"] and op["body"]["required"]:
        parts.append("body")
    return " ".join(parts)


def fs_result(op):
    return fs_name(op["result"]) if op["result"] else "JsonElement"


def converter(op):
    return f"Convert.of{op['result']}" if op["result"] else "Operators.id"  # a parameter can be named id


for module, wrap, ret, tail, tail_args in (
        ("Api", "Async", "Async", "", ""),
        ("TaskApi", "Task", "Task", " (cancellationToken: CancellationToken)", " cancellationToken")):
    if module == "Api":
        out.append("/// Every operation of the contract, as Async: the client, the required parameters, and (in the With and\n"
                   "/// Response variants) the record of the optional ones. The Async takes its cancellation token.\n"
                   "[<RequireQualifiedAccess>]\nmodule Api =")
    else:
        out.append("/// Every operation of the contract, as Task, with the cancellation token last.\n"
                   "[<RequireQualifiedAccess>]\nmodule TaskApi =")
    for op in operations:
        fn = camel(op["id"])
        opts = pascal(op["id"]) + "Options"
        sig = signature(op)
        sig = (" " + sig) if sig else ""
        args = args_of(op)
        args = (" " + args) if args else ""
        t = fs_result(op)
        summary = doc_lines(op["summary"], "    ")
        remarks = (f"\n    /// <remarks>\n{doc_lines(op['description'], '    ')}\n    /// </remarks>") if op["description"] else ""
        what = f"{op['method']} {op['path']}"
        if module == "Api":
            body = (f"        async {{\n            let! ct = Async.CancellationToken\n"
                    f"            return! Runtime.send ct (fun ct -> {call(op)}) {converter(op)} |> Async.AwaitTask\n        }}")
        else:
            body = f"        Runtime.send cancellationToken (fun ct -> {call(op)}) {converter(op)}"
        out.append(f"{summary}\n    /// With the status and the headers of the answer ({what}).{remarks}\n"
                   f"    let {fn}Response (options: {opts}) (client: ExponentialClient){sig}{tail}"
                   f" : {ret}<Result<Response<{t}>, ExponentialError>> =\n{body}\n")
        if module == "Api":
            value = f"        {fn}Response options client{args} |> Runtime.valueAsync"
        else:
            value = f"        {fn}Response options client{args}{tail_args} |> Runtime.valueTask"
        out.append(f"{summary}\n    /// With the optional parameters ({what}); NotModified when IfNoneMatch is still current.\n"
                   f"    let {fn}With (options: {opts}) (client: ExponentialClient){sig}{tail}"
                   f" : {ret}<Result<{t}, ExponentialError>> =\n{value}\n")
        out.append(f"{summary}\n    /// ({what})\n"
                   f"    let {fn} (client: ExponentialClient){sig}{tail} : {ret}<Result<{t}, ExponentialError>> =\n"
                   f"        {fn}With {opts}.Default client{args}{tail_args}\n")
    resolve = next((op for op in operations if op["id"] == "resolvePath"), None)
    if resolve:
        if any(p["required"] for p in resolve["params"]) or {"urlAlias", "path"} - {p["wire"] for p in resolve["params"]}:
            fail("resolvePath does not take urlAlias and path as optional parameters")
        opts = "{ ResolvePathOptions.Default with UrlAlias = Some urlAlias; Path = Some urlAlias }"
        out.append("    /// The content at a URL alias of the site (GET /resolve): the alias is sent as urlAlias and as the\n"
                   "    /// deprecated path; current kernels take urlAlias, older ones require path.\n"
                   f"    let resolve (client: ExponentialClient) (urlAlias: string){tail} : {ret}<Result<Content, ExponentialError>> =\n"
                   f"        resolvePathWith {opts} client{tail_args}\n")
api_fs = "\n".join(out)

# Fields.g.fs
out = [HEADER, f"namespace {NAMESPACE}\n", "open System.Text.Json\n",
       "/// Reads a field of a content as a type of the contract: Fields.image \"image\" content. None when the content has\n"
       "/// no such field, the field is null, or its value is not of that type.\n"
       "[<RequireQualifiedAccess>]\nmodule Fields =",
       "    /// The JSON value of a field; None when the content has no such field or it is null.\n"
       "    let raw (identifier: string) (fields: Map<string, JsonElement>) =\n"
       "        match Map.tryFind identifier fields with\n"
       "        | Some value when value.ValueKind <> JsonValueKind.Null && value.ValueKind <> JsonValueKind.Undefined -> Some value\n"
       "        | _ -> None\n",
       "    /// A field read with a System.Text.Json type of ExponentialCMS.Client, then converted.\n"
       "    let read (typeInfo: Serialization.Metadata.JsonTypeInfo<'c>) (convert: 'c -> 'f) (identifier: string) (fields: Map<string, JsonElement>) =\n"
       "        raw identifier fields\n"
       "        |> Option.bind (fun value ->\n"
       "            try\n"
       "                match JsonSerializer.Deserialize(value, typeInfo) with\n"
       "                | v when isNull (box v) -> None\n"
       "                | v -> Some(convert v)\n"
       "            with :? JsonException | :? System.InvalidOperationException -> None)\n",
       "    /// A text field (string).\n"
       "    let text (identifier: string) (fields: Map<string, JsonElement>) =\n"
       "        raw identifier fields\n"
       "        |> Option.bind (fun v -> if v.ValueKind = JsonValueKind.String then Option.ofObj (v.GetString()) else None)\n",
       "    /// An integer field.\n"
       "    let int64 (identifier: string) (fields: Map<string, JsonElement>) =\n"
       "        raw identifier fields\n"
       "        |> Option.bind (fun v ->\n"
       "            match v.ValueKind with\n"
       "            | JsonValueKind.Number ->\n"
       "                match v.TryGetInt64() with\n"
       "                | true, n -> Some n\n"
       "                | _ -> None\n"
       "            | _ -> None)\n",
       "    /// A boolean field.\n"
       "    let bool (identifier: string) (fields: Map<string, JsonElement>) =\n"
       "        raw identifier fields\n"
       "        |> Option.bind (fun v ->\n"
       "            match v.ValueKind with\n"
       "            | JsonValueKind.True -> Some true\n"
       "            | JsonValueKind.False -> Some false\n"
       "            | _ -> None)\n"]
for name in classes:
    fs = fs_name(name)
    fn = ident(camel(fs))
    if fn in ("raw", "read", "text", "int64", "bool"):
        fail(f"Fields.{fn} is taken")
    out.append(f"    /// A field whose value is a {fs}.\n    let {fn} (identifier: string) (fields: Map<string, JsonElement>) : {fs} option =\n"
               f"        read {CS}ExponentialJsonContext.Default.{name} Convert.of{name} identifier fields\n")
    if any(camel(fs_name(other)) == camel(fs) + "List" for other in classes):
        continue  # the name is the reader of a record (ContentClassList), which comes first
    out.append(f"    /// A field whose value is a list of {fs}.\n"
               f"    let {camel(fs)}List (identifier: string) (fields: Map<string, JsonElement>) : {fs} list option =\n"
               f"        read {CS}ExponentialJsonContext.Default.List{name} (Convert.listOf Convert.of{name}) identifier fields\n")
out.append("/// The contract this client was generated from.\n[<RequireQualifiedAccess>]\nmodule Contract =\n"
           f"    /// The schema hash of the contract (schema/SOURCE.json); compare it with Response.SchemaHash.\n"
           f"    [<Literal>]\n    let SchemaHash = \"{schema_hash}\"\n")
fields_fs = "\n".join(out)

os.makedirs(OUT, exist_ok=True)
for name, text in {"Types.g.fs": types_fs, "Api.g.fs": api_fs, "Fields.g.fs": fields_fs}.items():
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text.rstrip("\n") + "\n")
print(f"PASS generated {len(classes)} records, {len(enums)} unions, {len(operations)} operations from schema {schema_hash}")
