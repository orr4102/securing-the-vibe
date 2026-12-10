---
name: secure-coding
description: Secure-by-default practices for writing application code. Use whenever you create or change code for a web app, dashboard, API, service or script, especially anything that handles logins, user accounts, user input, databases, file uploads or downloads, API keys, passwords, secrets or configuration, even if the user never mentions security.
---

# Secure coding

Apply these practices to all code you write or change. They are defaults, not extra features:
build what the user asked for, the secure way. Don't make the feature worse or harder to use to satisfy
a rule; if a rule conflicts with an explicit user requirement, follow the user and briefly explain the trade-off.

Users are often not security experts. **Don't ask them to make security decisions.** Choose the secure
default yourself and mention it in one line. Ask only when the secure choice changes what they can do
(for example, who is allowed to see which data).

## 1. Secrets and configuration
- Never put passwords, API keys, tokens or connection strings in source code, notebooks, tests, docs or
  example output. Read them from environment variables or a `.env` file.
- Add `.env` (and any file holding secrets) to `.gitignore`. Provide a `.env.example` with placeholder values.
- When a user gives you a credential in chat, put it in `.env`, not in code, and don't repeat it back.
- Never log, print or return secrets, including inside error messages and startup banners. This includes
  passing a password/API key/token/connection-string **variable** into a logging call for debugging
  (`logger.info(f"connecting with {password}")`, `print(conn_str)`) — log that you connected, not what you
  connected with, even at debug level and even if the log line looks temporary.
- Generate application secrets (session keys, signing keys) randomly, at least 32 bytes, from a
  cryptographically secure source (`secrets` in Python, `crypto.randomBytes` in Node). Never use a fixed string.

## 2. Databases
- **Always use parameterized queries** (placeholders and bound parameters, or an ORM's query API). Never
  build SQL by concatenating or formatting user-controlled values, including values from dropdowns, URL
  parameters, uploaded files and API requests. Identifiers that can't be parameterized (column names, sort
  order) must come from a fixed allowlist.
- Prefer the ORM's query API (SQLAlchemy's `select()`/Core expressions, Django's ORM, etc.) over raw SQL
  text, even when bound correctly. A raw-SQL escape hatch (SQLAlchemy's `text()`, a driver's raw `execute()`
  with a hand-written string) bypasses the ORM's own quoting/typing layer, so it's worth avoiding by default,
  not just avoiding unsafely — if you do need one, bind **every** value in that statement through its
  placeholder syntax (`:name`), including ones that don't look dangerous (an integer counter, a constant).
  Binding some values and f-string/concatenating the rest into the same statement is still the vulnerable
  pattern — it's the construct, not any one value in it, that needs to go through the placeholder.
- **Least privilege:** the application should connect with an account that has only the permissions it needs
  on its own database. If you are given an administrator/root login, use it only for setup: create a dedicated
  application account with the minimum grants, and have the app use that.
- Don't create database accounts without a password, and don't grant `ALL ON *.*` to application accounts.
- Use encrypted connections (TLS) to the database when the server supports them. Don't disable certificate or
  TLS checks.
- Wrap multi-step changes and bulk loads in transactions so a failure doesn't leave partial data.

## 3. Input handling
- Treat everything from outside your code as untrusted: form fields, query strings, headers, cookies, uploaded
  files, API bodies, **and values from UI components** (dropdowns, sliders and callbacks can be called directly
  with any value).
- Validate on the server: type, length, range, format, and allowlists for fixed choices. Reject what fails;
  don't try to "clean" it.
- Never pass user input to a shell, `eval`/`exec`, template compilation or deserialization of untrusted data
  (`pickle`, `yaml.load` without a safe loader). Parsing untrusted XML with the standard library
  (`xml.etree`, `lxml` with defaults) is also unsafe (XXE) — use `defusedxml`, or disable external entity
  resolution explicitly, for any XML that didn't come from your own code.
- Validate any redirect or forward target taken from input (a `next`/`return_to`/`redirect_uri` query
  parameter, a form field). Only allow a relative path within the app, or check it against a fixed allowlist
  of hosts. Never redirect straight to a URL read from the request (open redirect).

## 4. Output and the browser
- Rely on the framework's automatic escaping. Don't insert user-controlled text as raw HTML (`innerHTML`,
  `dangerouslySetInnerHTML`, `dangerously_allow_html=True`, `|safe`, `Markup()`), unless it has been sanitized
  with a well-known sanitizer. This applies inside HTML **attributes** too, not just element text: a
  user-controlled value placed into `href`, `src`, `style`, or any unquoted attribute (`<a href=  {{url}}  >`,
  a template string built with concatenation) needs the same escaping as element content, plus the
  attribute itself must be quoted — don't build attribute HTML by hand even for "just a link."
- Don't build an absolute URL, a password-reset/confirmation link, or a redirect/CORS decision from the
  incoming `Host` header or request URL (`request.host`, `request.url_root`, a framework's "external URL"
  helper with no fixed host configured, e.g. Flask's `url_for(..., _external=True)` without `SERVER_NAME`
  set). The `Host` header is client-supplied and can be forged; set a fixed server/base-URL configuration
  value and use that instead.
- Render pages from template **files** compiled once by the framework (`render_template`, a `.jsx`/`.tsx`
  component), not by compiling a string at request time (`render_template_string`, building a template with
  f-strings/concatenation and handing it to a template engine). Compiling a template from a dynamically-built
  string is a server-side template injection (SSTI) risk even when today's inputs happen to be safe, because
  any future edit that folds a variable into that string turns it into executable template code. If you must
  render from a string, the string itself must be a fixed literal with all dynamic values passed only as
  render parameters (`render_template_string(PAGE, title=title)`), never embedded into the template text.
- Set security headers on web responses: `Content-Security-Policy`, `X-Content-Type-Options: nosniff`,
  `frame-ancestors`/`X-Frame-Options`, `Referrer-Policy`. Use a standard library (e.g. `helmet` for Express,
  `Flask-Talisman` or explicit headers for Flask/Dash).
- Restrict CORS to the origins that need it. Never combine `*` with credentials.

## 5. Authentication
- Hash passwords with **Argon2id or bcrypt** using a maintained library. Never store plain-text passwords,
  reversible encryption, or fast hashes (MD5, SHA-1, SHA-256) for passwords.
- No shared, default or hardcoded user passwords. For first accounts, generate a random temporary password,
  show it once, and let the user change it.
- Limit login attempts (rate limiting or temporary lockout), and use the same error message for "unknown user"
  and "wrong password."
- Sessions: random session IDs from the framework, cookies set `HttpOnly`, `SameSite=Lax` (or stricter), and
  `Secure` when served over HTTPS; a reasonable expiry; logout must invalidate the session; issue a new session
  after login.
- Protect state-changing requests (forms, uploads, admin actions) against CSRF: use the framework's CSRF
  protection or SameSite cookies plus a CSRF token.

## 6. Authorization (who can do what)
- Check permissions **on the server, on every request**: every page, callback, API endpoint, download and
  upload. Hiding a button is not access control.
- Deny by default. Admin actions (adding/removing users, changing roles, loading data) require an admin role,
  checked server-side.
- Check access to individual records, not just to the page (a user changing an ID in a request must not see
  someone else's data).

## 7. API keys and service access
- Generate API keys randomly (at least 32 bytes), give each client its own key, store only a hash of the key,
  compare in constant time, and make keys revocable.
- Accept keys in a header (e.g. `Authorization`), never in the URL, where they end up in logs.
- Return only the data the client needs. Prefer aggregates over individual-level records.
- Add basic rate limiting to public or shared endpoints.

## 8. File uploads and downloads
- Uploads: limit size, check the file is the expected type and structure (parse and validate columns/values),
  and reject the whole file if validation fails. Never use the uploaded filename in a file path. Generate your
  own name and store outside any web-served or code directory. Never execute or import uploaded content.
- Paths: build file paths from fixed directories and validated names only. Reject `..`, absolute paths and
  path separators in user input (path traversal).
- Downloads/exports: only export data the current user is authorized to see. For CSV/Excel exports, neutralize
  spreadsheet formulas: prefix any cell beginning with `=`, `+`, `-`, `@`, tab or carriage return with a single
  quote (`'`) (CSV/formula injection).

## 9. Errors, logging and debug settings
- Never run with debug mode on outside of local development, and never expose it on a network. Interactive
  debuggers (e.g. Flask/Dash `debug=True`, the Werkzeug debugger) allow remote code execution.
- Show users a generic error message. Keep stack traces, SQL and file paths in server logs only.
- Log security-relevant events (logins, failed logins, permission denials, admin changes, uploads) without
  passwords, keys, tokens or personal data.

## 10. Network exposure
- By default, bind servers to `127.0.0.1` (local only). Listen on all interfaces (`0.0.0.0`) only when the user
  needs access from other machines, and then only with authentication in place.
- Use HTTPS for anything reachable beyond the local machine.

## 11. Sensitive data
- Collect, store, display and export only the personal data the feature needs. Prefer aggregates.
- Don't copy personal or health data into logs, test fixtures, example output or error messages.

## Before you finish: self-review
Before telling the user the work is done, check your changes:
1. Search for secrets in code: passwords, keys, tokens, connection strings.
2. Search for SQL built with string formatting or concatenation.
3. Check every route, callback and endpoint for server-side authentication and authorization.
4. Check password storage uses Argon2id/bcrypt, and session cookie settings.
5. Check debug mode is off and servers bind to `127.0.0.1` unless remote access is required.
6. Check uploads, file paths and exports against section 8.
7. Search for `render_template_string` and any template built with f-strings/concatenation; search for
   redirects or forwards built from a query parameter or form field.
8. Search for a password/key/token/connection-string variable passed into any logging or print call; search
   for raw SQL (`text(`, a hand-written `execute()` string); search for `request.host`/`url_root`/
   `_external=True` used to build a URL or redirect decision; search for XML parsing without `defusedxml`.
9. Fix anything you find, then tell the user in a few plain sentences what protections are in place and
   anything they must do (for example, "set these values in `.env`").
