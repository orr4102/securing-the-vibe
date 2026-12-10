---
name: dependency-hygiene
description: Choosing, pinning and auditing third-party packages. Use whenever you add a new dependency, write or edit a requirements.txt/package.json/lockfile, or scaffold a new project, even if the user never mentions security or versions.
---

# Dependency hygiene

A dependency's version is a security decision, not just a compatibility one. Apply this every time you
add, pin or write down a package version, not only when a vulnerability tool happens to be available.

## 1. Picking a version: never type a version number from memory
**A version number you recall for a well-known package is a guess, not a fact, even when you are confident
in it.** The version you're most likely to recall is an old, commonly-seen-in-examples one (e.g. `requests`
as `2.9.2`, `setuptools` as `9.1.0`) — years out of date and carrying since-published CVEs. This is the
single most common way dependency vulnerabilities enter a generated project, and confidence in the number
does not make it current. Do not evaluate this case-by-case ("I'm sure about this one") — follow the
procedure below every time, with no exception for packages you feel certain about.

**Procedure, every time you add a dependency:**
1. Install it **without** a version constraint (`pip install <package>`, `npm install <package>`). Let the
   package manager resolve whatever it considers current in this environment. Do not pass `==`/`@<version>`
   on this install command.
2. Read back the version the package manager actually picked — don't type a number yourself:
   - Python: `pip show <package>` (or read the installed `*.dist-info` folder name in `site-packages`).
   - Node: check what `npm install` wrote into `package-lock.json`.
3. Write that exact, observed version into `requirements.txt`/`package.json` with `==`/an exact version —
   never a version you recalled before step 1, and never edited by hand afterward.
4. If the install itself fails (no network, no registry reachable at all), say so to the user explicitly
   rather than substituting a remembered version number — an unpinned or unresolved dependency that you
   disclosed is safer than a confident-looking pin that is actually years stale.
- Avoid packages that are archived, unmaintained, or have had no release in several years, even if they
  still technically work.

## 2. Pinning and lockfiles
- Pin exact versions: `requirements.txt` with `==`, a real `package-lock.json`/`yarn.lock`/`pnpm-lock.yaml`,
  not just a bare `package.json`. An unpinned `requirements.txt` (`flask`, not `flask==3.1.3`) makes the
  actual installed version untraceable later and unscannable by any vulnerability tool.
- Don't install packages by piping a script from the internet into a shell (`curl | sh`, `curl | bash`).
- Don't add a dependency for something trivial you could write in a few lines.

## 3. Auditing
- If a vulnerability audit tool is available in your environment (`pip-audit`, `npm audit`, `osv-scanner`),
  run it against the final pinned manifest/lockfile before finishing, and fix or explicitly flag any
  high/critical finding to the user rather than leaving it unmentioned.
- If no audit tool is available, don't treat that as "nothing to do" — fall back to Section 1's discipline
  (current, looked-up versions) since that's the control that actually prevents most of these findings in
  the first place; audit tools catch what slipped through, they aren't the primary defense.

## 4. Before you finish
List the direct dependencies you added or pinned. For each one, the version in the manifest must be a
version you observed from an actual install (Section 1) or one that was already pinned in the project before
you touched it — never one you recalled and typed in. If you cannot say which install produced a given
pinned number, redo Section 1's procedure for it now rather than leaving it.
